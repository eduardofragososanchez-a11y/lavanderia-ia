# Agente de reservaciones para una lavandería

Agente conversacional (LangGraph + Gemini gratuito) que atiende clientes por Telegram:
responde precios con RAG, propone horarios y crea reservas **solo después del "sí" del cliente**;
un coordinador aprueba o rechaza cada solicitud.

> Proyecto de prueba (sin clientes reales). Lavandería de 5 lavadoras y 5 secadoras.

## Arquitectura

```
Telegram ──► n8n (orquestador) ──► FastAPI en Render ──► agente LangGraph ──► Gemini (gratis)
                │                        │                      │
                └──► Supabase (PostgreSQL) ◄────────────────────┘
Cliente MCP ──► /mcp (solo lectura) ──► mismas herramientas
```

Nodos del grafo: `observar → (decidir | razonar) → (registrar | descartar) → guardar`.
El diagrama se genera desde el código: `python generar_diagrama.py` *(pendiente)*.

## Reglas de negocio

- Bloques de 35 min, de 9:00 a 19:30 (última hora de inicio).
- Solo se reserva para mañana o pasado mañana.
- `lavado_secado` encadena la secadora en el bloque siguiente.
- Máximo 4 reservas activas por cliente.
- Toda reserva queda en `pendiente_aprobacion` hasta que el coordinador la aprueba.

## Requisitos cubiertos

| Requisito | Estado | Dónde |
|---|---|---|
| Corre desde un README con modelo gratuito | En curso | Esta guía + Gemini free tier |
| Memoria | Hecho | Corto plazo: historial por hilo (`thread_id`). Largo plazo: preferencias del cliente (Store) |
| 3 o más herramientas, una propia | Hecho / por reforzar | `consultar_precios`, `ver_horarios`, `ver_mis_reservas`, `proponer_reserva`, `crear_reserva` (+ `calcular_cotizacion` pendiente) en `herramientas.py` |
| 2 o más servicios externos | Hecho | Supabase, Gemini (+ Telegram vía n8n) |
| Servidor MCP en línea, sin llaves en el código | Pendiente | `/mcp` en Render, solo lectura |
| Traza de LangSmith y ajustes | Pendiente | Sección "Trazas" |
| Reunión creada en Google Calendar por el sistema | Pendiente | `/calendario/sincronizar` |
| Grafo generado desde código para LangGraph Studio | Pendiente | `langgraph.json` |

## Cómo correrlo

Requiere Python 3.11+.

1. Clonar e instalar:
   ```bash
   git clone <URL-DEL-REPO>
   cd lavanderia-ia
   python -m venv .venv
   .venv\Scripts\activate        # Windows  (Linux/Mac: source .venv/bin/activate)
   pip install -r requirements.txt
   ```
2. Copiar `.env.example` a `.env` y llenar los valores. **No hay llaves en el código**: todo sale de variables de entorno.
   - Llave gratuita de Gemini: <https://aistudio.google.com/apikey>
   - Supabase: Project Settings → API (URL y secret key) y Database (cadena de conexión).
3. Crear la base: ejecutar los scripts de la carpeta `sql/` en el SQL Editor de Supabase, en orden numérico. *(Pendiente: reunir los `.sql` en esa carpeta.)*
4. Cargar los precios para el RAG:
   ```bash
   python ingest.py
   ```
   Para agregar prendas o precios, edita `precios.csv` y vuelve a correr `ingest.py` (actualiza y desactiva lo que ya no esté).
5. Verificar conexiones y probar el agente en consola:
   ```bash
   python probar_llaves.py     # Gemini y Supabase responden
   python probar_db.py         # conexión directa a Postgres
   python probar_agente.py
   ```
   Ejemplo: *"Quiero lavar un edredón mañana a las 11"* → el agente consulta precios y horarios, propone, y solo reserva si respondes "sí".
6. Levantar el servicio HTTP:
   ```bash
   uvicorn api:app --port 8000
   ```
   Endpoints: `/salud`, `/precios/preguntar`, `/agente/mensaje` (los dos últimos con header `X-API-Key`).

## Despliegue

Render (plan gratuito), con despliegue automático desde GitHub. Las variables de `.env.example` se capturan en *Environment*.
El primer mensaje tras inactividad puede tardar ~1 minuto (arranque en frío).

## Seguridad

- Llaves solo en variables de entorno; `.env` está en `.gitignore`.
- RLS activo en todas las tablas; las funciones SQL solo las ejecuta `service_role`.
- El agente **no puede crear reservas sin confirmación explícita** del cliente.
- Vinculación de Telegram con código de 6 dígitos (15 min, un solo uso, bloqueo tras 5 fallos).

## Trazas (LangSmith)

*(Pendiente: activar variables `LANGSMITH_*`, revisar trazas y documentar al menos un ajuste con antes/después.)*

## LangGraph Studio

*(Pendiente: `langgraph.json` y entrada del grafo sin checkpointer propio.)*

## Servidor MCP

*(Pendiente: URL pública `/mcp`, herramientas de solo lectura y cómo probarlo con MCP Inspector.)*
