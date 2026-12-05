"""Herramientas del agente: hablan con Supabase y con el RAG de precios."""
import os
import httpx
from dotenv import load_dotenv
from datetime import datetime, timezone, timedelta
from cotizacion import calcular_cotizacion, DECL_COTIZACION

# México no usa horario de verano desde 2022, así que el desfase es fijo (UTC-6)
MX = timezone(timedelta(hours=-6))

load_dotenv()
URL = os.environ["SUPABASE_URL"].rstrip("/")
KEY = os.environ["SUPABASE_SECRET_KEY"]
HEAD = {"apikey": KEY, "Content-Type": "application/json"}


def rpc(nombre, datos=None):
    r = httpx.post(f"{URL}/rest/v1/rpc/{nombre}", headers=HEAD,
                   json=datos or {}, timeout=20)
    r.raise_for_status()
    return r.json()


def _fecha(yyyymmdd):
    return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:]}"


def dias():
    d = rpc("dias_reserva")[0]
    return {"manana": {"fecha": _fecha(d["dia1"]), "corta": d["corta1"]},
            "pasado": {"fecha": _fecha(d["dia2"]), "corta": d["corta2"]}}


# ---------- herramientas de LECTURA ----------
def consultar_precios(pregunta, **_):
    from rag import responder
    r = responder(pregunta)
    return r[0] if isinstance(r, tuple) else r


def ver_horarios(servicio, dia, **_):
    if dia not in ("manana", "pasado"):
        return {"error": "dia debe ser 'manana' o 'pasado'"}
    fecha = dias()[dia]["fecha"]
    filas = rpc("horarios_disponibles", {"p_servicio": servicio, "p_fecha": fecha})
    return {"dia": dia, "horas_libres": [f["hora"] for f in filas]}


def ver_mis_reservas(chat_id, **_):
    filas = rpc("reservas_cliente", {"p_chat_id": chat_id})
    salida = []
    for f in filas:
        ini = datetime.fromisoformat(f["hora_inicio"]).astimezone(MX)
        salida.append({"fecha": ini.strftime("%d/%m"), "hora": ini.strftime("%H:%M"),
                       "estado": f["estado"], "servicio": f["servicio"]})
    return {"reservas": salida}


# ---------- "proponer": NO crea nada, solo valida ----------
def proponer_reserva(chat_id, servicio, dia, hora, **_):
    if not rpc("cliente_vinculado", {"p_chat_id": chat_id})[0]["vinculado"]:
        return {"ok": False, "error": "cliente no vinculado"}
    if dia not in ("manana", "pasado"):
        return {"ok": False, "error": "dia debe ser 'manana' o 'pasado'"}
    if len(rpc("reservas_cliente", {"p_chat_id": chat_id})) >= 4:
        return {"ok": False, "error": "El cliente ya tiene 4 reservas activas, que es el máximo."}
    fecha = dias()[dia]["fecha"]
    filas = rpc("horarios_disponibles", {"p_servicio": servicio, "p_fecha": fecha})
    for f in filas:
        if f["hora"] == hora:
            return {"ok": True, "propuesta": {
                "servicio": servicio, "dia": dia, "hora": hora,
                "inicio": f["inicio"], "corta": dias()[dia]["corta"]}}
    return {"ok": False, "error": "esa hora no esta libre",
            "horas_libres": [f["hora"] for f in filas]}


# ---------- CREAR (solo la llama el grafo tras el "sí" del cliente) ----------
MENSAJES = {
    "no_vinculado": "Primero hay que vincular tu Telegram. Pídele un código de 6 dígitos al coordinador y escríbelo aquí.",
    "limite_alcanzado": "Ya tienes 4 reservas activas, que es el máximo.",
    "sin_disponibilidad": "Ese horario se acaba de ocupar. ¿Vemos otro?",
    "dia_no_permitido": "Solo se puede reservar para mañana o pasado mañana.",
}


def crear_reserva(chat_id, propuesta):
    f = rpc("crear_reserva_telegram", {
        "p_chat_id": chat_id, "p_servicio": propuesta["servicio"],
        "p_inicio": propuesta["inicio"]})[0]
    return f["motivo"], f, MENSAJES.get(f["motivo"], f"No se pudo reservar ({f['motivo']}).")


# ---------- declaraciones para Gemini ----------
def _p(**props):
    return {"type": "OBJECT",
            "properties": {k: {"type": "STRING", "description": v} for k, v in props.items()},
            "required": list(props)}

DECL = [
    {"name": "consultar_precios",
     "description": "Precio de un servicio o prenda (edredón, cobija, carga de ropa...).",
     "parameters": _p(pregunta="La pregunta del cliente sobre precios")},
    {"name": "ver_horarios",
     "description": "Horas libres para un servicio en un día.",
     "parameters": _p(servicio="lavado o lavado_secado",
                      dia="manana o pasado")},
    {"name": "ver_mis_reservas",
     "description": "Reservas activas del cliente.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "proponer_reserva",
     "description": "Propone una reserva al cliente. NO la crea: el cliente debe confirmar.",
     "parameters": _p(servicio="lavado o lavado_secado",
                      dia="manana o pasado", hora="HH:MM, de las horas libres")},
]

DECL.append(DECL_COTIZACION)


FUNCIONES = {"consultar_precios": consultar_precios, "ver_horarios": ver_horarios,
             "ver_mis_reservas": ver_mis_reservas, "proponer_reserva": proponer_reserva}
FUNCIONES["calcular_cotizacion"] = calcular_cotizacion