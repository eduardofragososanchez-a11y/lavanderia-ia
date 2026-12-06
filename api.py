import os
import secrets
import time
from collections import deque
from agente import responder_completo


from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from rag import responder

load_dotenv()
API_KEY = os.environ["API_KEY"]

# En producción se apagan las páginas de documentación automática
PRODUCCION = bool(os.getenv("PRODUCCION"))
app = FastAPI(
    docs_url=None if PRODUCCION else "/docs",
    redoc_url=None,
    openapi_url=None if PRODUCCION else "/openapi.json",
)

# Freno general: máximo de consultas por minuto, para cuidar tu cuota de Gemini
MAX_POR_MINUTO = 30
llamadas = deque()


def limpiar(texto):
    # Quita símbolos que Telegram interpreta como formato
    return "".join(" " if c in "_*`[]" else c for c in texto)


class Consulta(BaseModel):
    pregunta: str = Field(min_length=1, max_length=300)


@app.get("/salud")
def salud():
    return {"ok": True}


@app.post("/precios/preguntar")
def preguntar(c: Consulta, x_api_key: str = Header(default="")):
    if not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=403, detail="no autorizado")

    ahora = time.time()
    while llamadas and ahora - llamadas[0] > 60:
        llamadas.popleft()
    if len(llamadas) >= MAX_POR_MINUTO:
        raise HTTPException(status_code=429, detail="demasiadas consultas")
    llamadas.append(ahora)

    texto, filas = responder(c.pregunta.strip())
    return {
        "respuesta": limpiar(texto),
        "fuentes": [f"{f['prenda']} ({f['servicio']})" for f in filas],
    }


class MensajeAgente(BaseModel):
    chat_id: int
    texto: str = Field(min_length=1, max_length=500)
    sesion: int = 1


llamadas_agente = deque()


@app.post("/agente/mensaje")
def agente_mensaje(datos: MensajeAgente, x_api_key: str = Header(default="")):
    if not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=403, detail="no autorizado")

    ahora = time.time()
    while llamadas_agente and ahora - llamadas_agente[0] > 60:
        llamadas_agente.popleft()
    if len(llamadas_agente) >= MAX_POR_MINUTO:
        raise HTTPException(status_code=429, detail="demasiadas consultas")
    llamadas_agente.append(ahora)

    try:
        return responder_completo(datos.chat_id, datos.texto, datos.sesion)
    except Exception:
        return {"respuesta": "Tuve un problema técnico. Intenta de nuevo en un momento.",
                "reserva": None}

from calendario_api import router as calendario_router
app.include_router(calendario_router)

import mcp_http
mcp_http.montar(app)