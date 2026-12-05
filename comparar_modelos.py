import time

from google.genai import errors, types

import rag

pregunta = "¿Cuánto cuesta lavar un edredón matrimonial?"
contenido = ("<precios>\n- Prenda: Edredón matrimonial | descripción: Edredón o cobertor "
             "matrimonial | servicio: lavado | precio: $150 por pieza\n</precios>\n\n"
             "Pregunta: " + pregunta)

EXCLUIR = ("image", "tts", "audio", "live", "embedding", "native")
candidatos = sorted({
    m.name.replace("models/", "")
    for m in rag.cliente.models.list()
    if "flash" in m.name and not any(x in m.name for x in EXCLUIR)
})


def respuesta(modelo, con_razonamiento):
    config = dict(system_instruction=rag.INSTRUCCIONES, max_output_tokens=800)
    if con_razonamiento:
        config["thinking_config"] = types.ThinkingConfig(thinking_level="minimal")
    t = time.time()
    r = rag.cliente.models.generate_content(
        model=modelo, contents=contenido, config=types.GenerateContentConfig(**config))
    return time.time() - t, (r.text or "").strip()


for modelo in candidatos:
    try:
        seg, texto = respuesta(modelo, True)
        print(f"{modelo}: {seg:.1f} s -> {texto[:70]}")
    except errors.APIError as e:
        if getattr(e, "code", None) == 400:
            try:
                seg, texto = respuesta(modelo, False)
                print(f"{modelo}: {seg:.1f} s (sin ajuste de razonamiento) -> {texto[:70]}")
            except errors.APIError as e2:
                print(f"{modelo}: ERROR {getattr(e2, 'code', '?')}")
        else:
            print(f"{modelo}: ERROR {getattr(e, 'code', '?')}")