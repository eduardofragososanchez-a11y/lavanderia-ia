import time

from google.genai import types

import rag


def medir(nombre, funcion):
    t = time.time()
    try:
        funcion()
        print(f"{nombre}: {time.time() - t:.1f} s")
    except Exception as e:
        print(f"{nombre}: ERROR {type(e).__name__} tras {time.time() - t:.1f} s")


pregunta = "¿Cuánto cuesta lavar un edredón matrimonial?"
contenido = ("<precios>\n- Edredón matrimonial | servicio: lavado | precio: $150 por pieza"
             "\n</precios>\n\nPregunta: " + pregunta)

medir("1. Embedding de la pregunta", lambda: rag.cliente.models.embed_content(
    model=rag.MODELO_EMB, contents=[pregunta],
    config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY",
                                    output_dimensionality=1024)))

medir("2. Embedding + búsqueda en Supabase", lambda: rag.buscar(pregunta))

medir("3. Respuesta con razonamiento por defecto", lambda: rag.cliente.models.generate_content(
    model=rag.MODELO, contents=contenido,
    config=types.GenerateContentConfig(system_instruction=rag.INSTRUCCIONES,
                                       max_output_tokens=800)))

medir("4. Respuesta con razonamiento mínimo", lambda: rag.cliente.models.generate_content(
    model=rag.MODELO, contents=contenido,
    config=types.GenerateContentConfig(
        system_instruction=rag.INSTRUCCIONES, max_output_tokens=800,
        thinking_config=types.ThinkingConfig(thinking_level="minimal"))))