"""Servidor MCP en línea (Streamable HTTP), montado dentro de la API FastAPI.

Uso, al FINAL de api.py (después de definir todas las rutas):

    import mcp_http
    mcp_http.montar(app)

Queda disponible en  https://<tu-servicio>.onrender.com/mcp

Sin llaves en el código. Variables de entorno opcionales:
- MCP_API_KEY            Si existe, el cliente debe enviarla en el header
                         X-API-Key o Authorization: Bearer <llave>. Si no
                         existe, el servidor es público (solo lectura).
- MCP_LIMITE_POR_MINUTO  Peticiones por IP y minuto (60 por defecto).
- MCP_HOSTS_PERMITIDOS   Otros nombres de host válidos, separados por comas.
- RENDER_EXTERNAL_HOSTNAME  Lo define Render solo; se acepta automáticamente.
"""
import hmac
import json
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from mcp.server.transport_security import TransportSecuritySettings

from servidor_mcp import servidor

MAX_IPS = 5000  # tope de IPs recordadas, para no crecer sin límite


def _seguridad() -> TransportSecuritySettings:
    hosts = ["localhost:*", "127.0.0.1:*"]
    origenes = ["http://localhost:*", "http://127.0.0.1:*"]
    externo = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    extra = [x.strip() for x in os.getenv("MCP_HOSTS_PERMITIDOS", "").split(",") if x.strip()]
    for nombre in ([externo] if externo else []) + extra:
        hosts.append(nombre)
        origenes.append(f"https://{nombre}")
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=hosts, allowed_origins=origenes)


class Proteccion:
    """Middleware ASGI: llave opcional (desde variable de entorno) y límite por IP."""

    def __init__(self, app, llave: str = "", por_minuto: int = 60):
        self.app, self.llave, self.por_minuto = app, llave, por_minuto
        self.visitas: dict[str, deque] = defaultdict(deque)

    @staticmethod
    async def _responder(send, estado: int, mensaje: str, extra=()):
        cuerpo = json.dumps({"error": mensaje}).encode()
        await send({"type": "http.response.start", "status": estado, "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(cuerpo)).encode()), *extra]})
        await send({"type": "http.response.body", "body": cuerpo})

    def _permitir(self, ip: str) -> bool:
        ahora = time.monotonic()
        marcas = self.visitas[ip]
        while marcas and ahora - marcas[0] > 60:
            marcas.popleft()
        if len(marcas) >= self.por_minuto:
            return False
        marcas.append(ahora)
        if len(self.visitas) > MAX_IPS:  # limpieza simple
            for k in [k for k, v in self.visitas.items() if not v or ahora - v[-1] > 60]:
                self.visitas.pop(k, None)
        return True

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        cab = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        if self.llave:
            enviada = cab.get("x-api-key", "")
            auth = cab.get("authorization", "")
            if not enviada and auth.lower().startswith("bearer "):
                enviada = auth[7:].strip()
            if not hmac.compare_digest(enviada.encode(), self.llave.encode()):
                return await self._responder(send, 401, "llave de acceso no válida")
        ip = (cab.get("x-forwarded-for", "").split(",")[0].strip()
              or (scope.get("client") or ("?",))[0])
        if not self._permitir(ip):
            return await self._responder(send, 429, "demasiadas peticiones, intenta en un minuto",
                                         [(b"retry-after", b"60")])
        await self.app(scope, receive, send)


def crear_app_asgi():
    # stateless: no guarda sesiones en memoria, así un reinicio de Render no rompe a los clientes
    app = servidor.streamable_http_app(
        stateless_http=True, json_response=True, transport_security=_seguridad())
    return Proteccion(app, llave=os.getenv("MCP_API_KEY", ""),
                      por_minuto=int(os.getenv("MCP_LIMITE_POR_MINUTO", "60")))


def montar(app):
    """Agrega /mcp a una app FastAPI/Starlette. Llamar al final de api.py."""
    asgi = crear_app_asgi()
    previo = app.router.lifespan_context

    @asynccontextmanager
    async def combinado(a):
        async with servidor.session_manager.run():  # sin esto /mcp falla
            async with previo(a) as estado:
                yield estado

    app.router.lifespan_context = combinado
    app.mount("/", asgi)
