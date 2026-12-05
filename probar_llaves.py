import os
import time

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv()
cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def probar(nombre, funcion):
    try:
        print(f"{nombre}: {funcion()}")
    except errors.APIError as e:
        print(f"{nombre}: ERROR {e.code} {e.status}")
    except Exception as e:
        print(f"{nombre}: ERROR {type(e).__name__}: {e}")


def embeddings():
    emb = cliente.models.embed_content(
        model=os.getenv("MODELO_EMBEDDING", "gemini-embedding-001"),
        contents=["prueba"],
        config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY",
                                        output_dimensionality=1024),
    )
    return f"ok, dimensiones {len(emb.embeddings[0].values)}"


def generar():
    for intento in range(4):
        try:
            r = cliente.models.generate_content(
                model=os.getenv("MODELO", "gemini-3.5-flash"),
                contents="Di hola en una palabra",
                config=types.GenerateContentConfig(max_output_tokens=300),
            )
            return f"ok, respuesta: {r.text}"
        except errors.ServerError:
            if intento == 3:
                raise
            time.sleep(2 ** (intento + 1))


def supabase():
    s = httpx.get(
        f"{os.environ['SUPABASE_URL']}/rest/v1/precios_ropa?select=id&limit=1",
        headers={"apikey": os.environ["SUPABASE_SECRET_KEY"]},
        timeout=20,
    )
    return s.status_code


probar("Embeddings", embeddings)
probar("Generación", generar)
probar("Supabase", supabase)