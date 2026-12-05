"""Servidor MCP de la lavandería (SOLO LECTURA y sin datos personales).

Expone por el protocolo MCP consultas públicas del negocio: precios (RAG),
horarios libres y cotización. NO crea ni cancela reservas, y NO expone nombres
de clientes ni solicitudes: eso solo ocurre por el bot de Telegram.

Dos formas de usarlo:
- En local (stdio):   python servidor_mcp.py
- En línea (HTTP):    se monta en la API con mcp_http.montar(app) -> /mcp
Las llaves (Supabase, Gemini) nunca están aquí: salen de variables de entorno.
"""
import time
from collections import deque

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer as Servidor
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as Servidor

import herramientas as h
from cotizacion import calcular_cotizacion as _cotizar

servidor = Servidor("lavanderia")

REGLAS = """Reglas de la lavandería
- 5 lavadoras y 5 secadoras. Bloques de 35 minutos, de 9:00 a 19:30 (última hora de inicio).
- Solo se reserva para mañana o pasado mañana; hoy no.
- "Lavado y secado" ocupa dos bloques seguidos: lavadora y luego secadora.
- Cada cliente puede tener como máximo 4 reservas activas.
- Toda reserva queda pendiente hasta que el coordinador la aprueba o rechaza.
- La ropa de diario se cobra por carga (hasta 8 kg); edredones, cobijas y similares, por pieza.
"""

# consultar_precios gasta cuota gratuita de Gemini: tope global aparte del límite por IP
_PRECIOS_POR_MIN = 10
_marcas: deque = deque()


def _precios_disponibles() -> bool:
    ahora = time.monotonic()
    while _marcas and ahora - _marcas[0] > 60:
        _marcas.popleft()
    if len(_marcas) >= _PRECIOS_POR_MIN:
        return False
    _marcas.append(ahora)
    return True


@servidor.resource("lavanderia://reglas")
def reglas() -> str:
    """Reglas de negocio de la lavandería."""
    return REGLAS


@servidor.tool()
def consultar_precios(pregunta: str) -> str:
    """Responde sobre precios de prendas y servicios (edredón, cobija, carga de ropa...)."""
    pregunta = (pregunta or "").strip()[:500]
    if not pregunta:
        return "Escribe una pregunta sobre precios."
    if not _precios_disponibles():
        return "Hay muchas consultas de precios en este momento. Intenta de nuevo en un minuto."
    return str(h.consultar_precios(pregunta))


@servidor.tool()
def horarios_disponibles(servicio: str, dia: str) -> dict:
    """Horas libres para un servicio.

    servicio: 'lavado' o 'lavado_secado'.
    dia: 'manana' o 'pasado' (hoy no se puede reservar).
    """
    if servicio not in ("lavado", "lavado_secado"):
        return {"error": "servicio debe ser 'lavado' o 'lavado_secado'"}
    return h.ver_horarios(servicio, dia)


@servidor.tool()
def calcular_cotizacion(kilos: str = "", piezas: str = "", secado: str = "no") -> dict:
    """Calcula el total a pagar.

    kilos: kilos de ropa de diario (opcional; una carga admite hasta 8 kg).
    piezas: prendas especiales con cantidad, p. ej. 'cobija=2, edredon individual=1' (opcional).
    secado: 'si' para incluir el secado de la ropa de diario.
    """
    return _cotizar(kilos=kilos, piezas=piezas, secado=secado)


@servidor.prompt()
def atender_cliente(consulta: str) -> str:
    """Plantilla para que un modelo atienda la consulta de un cliente."""
    return (
        "Eres el asistente de una lavandería. Usa las herramientas disponibles "
        "para responder con datos reales y no inventes precios ni horarios. "
        "No puedes crear reservas: si el cliente quiere reservar, indícale que "
        "lo haga por el bot de Telegram.\n\n"
        f"Consulta del cliente: {consulta}"
    )


if __name__ == "__main__":
    servidor.run()
