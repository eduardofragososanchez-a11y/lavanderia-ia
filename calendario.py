"""Sincroniza las reservas aprobadas con Google Calendar (cuenta de servicio).

Sin llaves en el código. Variables de entorno:
- GOOGLE_SA_JSON_B64   JSON de la cuenta de servicio codificado en base64 (en Render)
- GOOGLE_SA_FILE       alternativa en local: ruta al JSON (fuera del proyecto)
- GOOGLE_CALENDAR_ID   ID del calendario "Lavandería" (compartido con la cuenta de servicio)
- GOOGLE_TZ            zona horaria de los eventos (America/Mexico_City por defecto)
- SUPABASE_URL, SUPABASE_SECRET_KEY

Idempotente: el ID del evento sale del grupo de la reserva, así que repetir la
sincronización nunca duplica eventos.
"""
import base64
import json
import os

import requests

try:  # en local lee .env; en Render las variables ya vienen del entorno
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

API = "https://www.googleapis.com/calendar/v3/calendars"
ALCANCE = ["https://www.googleapis.com/auth/calendar"]


def _sesion_google():
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    b64 = os.getenv("GOOGLE_SA_JSON_B64", "").strip()
    if b64:
        info = json.loads(base64.b64decode(b64))
        cred = service_account.Credentials.from_service_account_info(info, scopes=ALCANCE)
    else:
        cred = service_account.Credentials.from_service_account_file(
            os.environ["GOOGLE_SA_FILE"], scopes=ALCANCE)
    return AuthorizedSession(cred)


def _rpc(nombre: str, args: dict | None = None):
    url, llave = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_SECRET_KEY"]
    r = requests.post(f"{url}/rest/v1/rpc/{nombre}", json=args or {}, timeout=20,
                      headers={"apikey": llave, "Authorization": f"Bearer {llave}"})
    r.raise_for_status()
    return r.json() if r.content else None


def _id_evento(grupo: str) -> str:
    return grupo.replace("-", "").lower()  # 32 caracteres hex: válido para Google


def _cuerpo(p: dict, zona: str) -> dict:
    partes = []
    if p.get("lavadora"):
        partes.append(f"Lavadora {p['lavadora']}")
    if p.get("secadora"):
        partes.append(f"Secadora {p['secadora']}")
    return {
        "id": _id_evento(p["grupo"]),
        "summary": f"Lavandería: {p.get('cliente') or 'cliente'}",
        "description": " + ".join(partes) or "Reserva",
        "start": {"dateTime": p["inicio"], "timeZone": zona},
        "end": {"dateTime": p["fin"], "timeZone": zona},
    }


def sincronizar(sesion=None, rpc=None) -> dict:
    """Crea eventos de reservas aprobadas y borra los de reservas canceladas."""
    sesion = sesion or _sesion_google()
    rpc = rpc or _rpc
    cal = os.environ["GOOGLE_CALENDAR_ID"]
    zona = os.getenv("GOOGLE_TZ", "America/Mexico_City")
    base = f"{API}/{requests.utils.quote(cal, safe='')}/events"
    res = {"creados": 0, "eliminados": 0, "errores": []}

    for p in rpc("calendario_pendiente") or []:
        try:
            if p["accion"] == "crear":
                r = sesion.post(base, json=_cuerpo(p, zona), timeout=20)
                if r.status_code == 409:  # ya existía (reintento): se da por creado
                    r = None
                elif r.status_code >= 400:
                    raise RuntimeError(f"Google {r.status_code}: {r.text[:200]}")
                rpc("guardar_evento_calendario",
                    {"p_grupo": p["grupo"], "p_event_id": _id_evento(p["grupo"])})
                res["creados"] += 1
            elif p["accion"] == "eliminar":
                r = sesion.delete(f"{base}/{p['google_event_id']}", timeout=20)
                if r.status_code not in (200, 204, 404, 410):
                    raise RuntimeError(f"Google {r.status_code}: {r.text[:200]}")
                rpc("marcar_evento_borrado", {"p_grupo": p["grupo"]})
                res["eliminados"] += 1
        except Exception as e:  # una falla no frena a las demás
            res["errores"].append(f"{p.get('grupo')}: {e}")
    return res


if __name__ == "__main__":
    print(sincronizar())
