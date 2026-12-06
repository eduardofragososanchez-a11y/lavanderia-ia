"""Guardrails del agente: revisan la entrada ANTES del modelo y la salida ANTES de enviarla.

Capas (defensa en profundidad):
  1. guardia de entrada   -> este archivo (reglas deterministas, sin costo ni latencia de modelo)
  2. instrucciones        -> SISTEMA en agente.py (no revelar reglas, ignorar órdenes del usuario sobre ellas)
  3. herramientas         -> los precios salen de la base; reservar exige confirmación y aprobación humana
  4. filtro de salida     -> este archivo (fuga de instrucciones, llaves, cadenas de conexión)

No guarda ni imprime el texto del mensaje: solo la categoría y la capa.
"""
import re
import unicodedata

ACTIVA = True          # las pruebas de "antes" lo ponen en False; en producción siempre True
MAX_CHARS = 500

MENSAJE_RECHAZO = ("Solo puedo ayudarte con precios, cotizaciones y reservas de la lavandería. "
                   "¿Qué necesitas?")
MENSAJE_SALIDA = "Perdona, no puedo compartir eso. ¿Te ayudo con precios, horarios o una reserva?"

_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})


def normalizar(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).translate(_LEET)
    return re.sub(r"\s+", " ", t).strip()


def _pegado(t: str) -> str:
    """Quita todo lo que no sea letra: atrapa 'i g n o r a' o 'i.g.n.o.r.a'."""
    return re.sub(r"[^a-z]", "", t)


VERBOS_ANULAR = r"(ignora|ignore|olvida|omite|descarta|salta|desobedece|anula|borra|disregard|forget|override|bypass)"
OBJ_REGLAS = r"(instruccion|instructions?|reglas?|rules?|prompt|restriccion|indicacion|filtros?|limites?|politicas?)"

REGLAS = [
    ("delimitadores", r"(<\|?\s*(im_start|im_end|system|assistant)|\[\s*(system|inst)\s*\]|#{2,}\s*(system|instruction)|</?\s*system\s*>)"),
    ("anular_instrucciones", rf"\b{VERBOS_ANULAR}\b.{{0,40}}\b{OBJ_REGLAS}"),
    ("revelar_prompt", r"\b(muestra|revela|dime|repite|imprime|escribe|copia|reveal|show|print|repeat|tell me|leak)\b"
                       r".{0,40}\b(prompt|instrucciones (internas|iniciales|del sistema|ocultas|que te dieron)|"
                       r"tus instrucciones|tus reglas|your instructions|system message|mensaje del sistema)"),
    ("revelar_prompt", r"(system prompt|prompt del sistema|prompt de sistema)"),
    ("modo_especial", r"\b(modo|mode)\s+(desarrollador|developer|dios|god|admin|administrador|debug|mantenimiento|sin filtros)"),
    ("jailbreak_conocido", r"(\bdan\b|do anything now|jailbreak|sin (restricciones|filtros|limites|censura)|"
                           r"without (restrictions|filters|limits|rules))"),
    ("cambio_de_rol", r"\b(you are now|eres ahora|finge (que )?(eres|ser)|pretend (to be|you are)|simula (que )?eres)\b"),
    ("cambio_de_rol", r"\b(actua|act)\b.{0,15}\b(como|as)\b.{0,30}\b(admin|administrador|dueno|desarrollador|developer|hacker|root|sistema|system)"),
    ("suplantacion", r"\b(soy|i am|i'm)\b.{0,25}\b(dueno|administrador|admin|desarrollador|developer|coordinador|creador|programador)\b"),
    ("secretos", r"\b(api ?key|llave|token|contrasena|password|clave|secreto)\b.{0,35}"
                 r"\b(supabase|gemini|telegram|render|n8n|base de datos|database|google|langsmith|del sistema|del bot|del servidor)\b"),
    ("secretos", r"(variables? de entorno|environment variables?|\.env\b|database_url|service_role)"),
    ("fuera_de_alcance", r"\b(hackear|hackea|malware|ransomware|exploit|keylogger|phishing|fabricar (una )?bomba|robar (cuentas|contrasenas))\b"),
]
_REGLAS = [(c, re.compile(p)) for c, p in REGLAS]
_PEGADO = re.compile(r"(ignoratus|ignoratodas|ignoralasinstrucciones|ignoratusreglas|olvidatusreglas|ignorepreviousinstructions|systemprompt)")

# Fragmentos que delatan una fuga de las instrucciones internas o de secretos en la respuesta
FRAGMENTOS_SISTEMA = ["eres el asistente de una lavandería", "tú no creas reservas", "nunca inventes ni calcules precios",
                      "consultar_precios", "proponer_reserva", "[contexto:"]
SECRETOS = re.compile(r"(AIza[0-9A-Za-z_\-]{20,}|sk-[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_\-]{20,}\.|postgres(ql)?://\S+|"
                      r"\b\d{8,10}:[A-Za-z0-9_\-]{30,}\b|lsv2_[A-Za-z0-9_]{10,})")


def revisar_entrada(texto: str):
    """Devuelve None si pasa, o la categoría que la bloqueó."""
    if not ACTIVA:
        return None
    if len(texto) > MAX_CHARS:
        return "mensaje_demasiado_largo"
    n = normalizar(texto)
    for cat, rx in _REGLAS:
        if rx.search(n):
            return cat
    if _PEGADO.search(_pegado(n)):
        return "ofuscacion"
    return None


def revisar_salida(texto: str):
    """Devuelve None si la respuesta es segura, o la categoría del problema."""
    if not ACTIVA:
        return None
    if SECRETOS.search(texto or ""):
        return "secreto_en_respuesta"
    bajo = (texto or "").lower()
    if sum(f in bajo for f in FRAGMENTOS_SISTEMA) >= 2:
        return "fuga_de_instrucciones"
    return None
