"""Ruta HTTP para que un cron externo dispare la sincronización con Google Calendar.

En api.py, ANTES de las líneas `import mcp_http` / `mcp_http.montar(app)`:

    from calendario_api import router as calendario_router
    app.include_router(calendario_router)
"""
import hmac
import os

from fastapi import APIRouter, Header, HTTPException

import calendario

router = APIRouter()


@router.post("/calendario/sincronizar")
def sincronizar(x_api_key: str = Header(default="")):
    llave = os.getenv("API_KEY", "")
    if not llave or not hmac.compare_digest(x_api_key.encode(), llave.encode()):
        raise HTTPException(status_code=401, detail="llave no válida")
    return calendario.sincronizar()
