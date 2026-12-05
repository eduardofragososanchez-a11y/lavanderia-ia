"""Herramienta propia: calcular_cotizacion.

Calcula el total de forma DETERMINISTA (sin IA) con los precios vigentes de la
tabla precios_ropa (la misma que se carga desde precios.csv con ingest.py).
- Ropa de diario: se cobra por carga (hasta KG_POR_CARGA kg por carga).
- Piezas sueltas (edredón, cobija...): se cobra por pieza.
Si una prenda no tiene precio, NO se inventa: se avisa en "avisos".
"""
import math
import os
import re
import unicodedata

KG_POR_CARGA = 8      # "Ropa de uso diario hasta 8 kg" (precios.csv)
MAX_KILOS = 200


def _norm(texto):
    t = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _precios_activos():
    import httpx
    from dotenv import load_dotenv
    load_dotenv()
    url = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SECRET_KEY"]
    r = httpx.get(f"{url}/rest/v1/precios_ropa", headers={"apikey": key},
                  params={"select": "prenda,servicio,precio,unidad", "activo": "eq.true"},
                  timeout=20)
    r.raise_for_status()
    return r.json()


def _linea(concepto, cantidad, unitario):
    return {"concepto": concepto, "cantidad": cantidad,
            "precio_unitario": unitario, "subtotal": round(cantidad * unitario, 2)}


def calcular_cotizacion(kilos="", piezas="", secado="no", **_):
    kilos, piezas = str(kilos or "").strip(), str(piezas or "").strip()
    if not kilos and not piezas:
        return {"ok": False, "error": "indica los kilos de ropa y/o las prendas con su cantidad"}
    filas = _precios_activos()
    lineas, avisos = [], []

    if kilos:
        try:
            k = float(kilos.replace(",", "."))
        except ValueError:
            return {"ok": False, "error": "kilos debe ser un número"}
        if not 0 < k <= MAX_KILOS:
            return {"ok": False, "error": f"kilos debe estar entre 0 y {MAX_KILOS}"}
        cargas = math.ceil(k / KG_POR_CARGA)
        lav = next((f for f in filas if f["unidad"] == "carga" and f["servicio"] == "lavado"), None)
        if not lav:
            return {"ok": False, "error": "no hay precio de lavado por carga"}
        lineas.append(_linea(f"Lavado de ropa de diario: {cargas} carga(s) para {k:g} kg",
                             cargas, float(lav["precio"])))
        if _norm(secado) in ("si", "true", "1"):
            sec = next((f for f in filas if f["unidad"] == "carga" and f["servicio"] == "secado"), None)
            if sec:
                lineas.append(_linea(f"Secado de ropa de diario: {cargas} carga(s)",
                                     cargas, float(sec["precio"])))
            else:
                avisos.append("No hay precio de secado registrado.")

    if piezas:
        candidatas = [f for f in filas if f["unidad"] == "pieza" and f["servicio"] == "lavado"]
        for parte in re.split(r"[,;]", piezas):
            if not parte.strip():
                continue
            m = re.match(r"^\s*(.+?)\s*[=:]\s*(\d+)\s*$", parte)
            nombre, cant = (m.group(1), int(m.group(2))) if m else (parte.strip(), 1)
            if cant < 1 or cant > 50:
                return {"ok": False, "error": f"cantidad no válida para {nombre}"}
            n = _norm(nombre)
            hallada = [c for c in candidatas if _norm(c["prenda"]) == n]
            if not hallada:
                hallada = [c for c in candidatas
                           if n in _norm(c["prenda"]) or _norm(c["prenda"]) in n]
            if len(hallada) > 1:
                return {"ok": False, "error": f"'{nombre}' puede ser varias prendas; "
                        "pregunta cuál: " + ", ".join(c["prenda"] for c in hallada)}
            if not hallada:
                avisos.append(f"No tengo precio de '{nombre}'; no se incluyó en el total.")
                continue
            p = hallada[0]
            lineas.append(_linea(f"Lavado de {p['prenda']}", cant, float(p["precio"])))

    if not lineas:
        return {"ok": False, "error": "no se pudo cotizar nada", "avisos": avisos}
    total = round(sum(x["subtotal"] for x in lineas), 2)
    return {"ok": True, "desglose": lineas, "total": total, "avisos": avisos}


DECL_COTIZACION = {
    "name": "calcular_cotizacion",
    "description": ("Calcula el total a pagar. Úsala SIEMPRE que el cliente pida un total, "
                    "cotización o el costo de varias cosas; nunca sumes tú mismo."),
    "parameters": {"type": "OBJECT", "properties": {
        "kilos": {"type": "STRING",
                  "description": "Kilos de ropa de diario (opcional). Una carga admite hasta 8 kg."},
        "piezas": {"type": "STRING",
                   "description": "Prendas especiales con cantidad, p. ej. 'cobija=2, edredon individual=1' (opcional)."},
        "secado": {"type": "STRING",
                   "description": "'si' para incluir secado de la ropa de diario; 'no' en otro caso."},
    }},
}
