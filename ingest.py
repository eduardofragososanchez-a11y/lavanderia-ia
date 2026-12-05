import csv
import os

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()
URL = os.environ["SUPABASE_URL"]
LLAVE = os.environ["SUPABASE_SECRET_KEY"]
MODELO_EMB = os.getenv("MODELO_EMBEDDING", "gemini-embedding-001")

cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def embeddings(textos, tipo):
    r = cliente.models.embed_content(
        model=MODELO_EMB,
        contents=textos,
        config=types.EmbedContentConfig(task_type=tipo, output_dimensionality=1024),
    )
    return [e.values for e in r.embeddings]


def texto_para_embedding(f):
    partes = [f["prenda"], f["descripcion"], f"Servicio: {f['servicio']}", f["notas"]]
    return ". ".join(p for p in partes if p)


with open("precios.csv", newline="", encoding="utf-8") as archivo:
    filas = list(csv.DictReader(archivo))

textos = [texto_para_embedding(f) for f in filas]
vectores = []
for i in range(0, len(textos), 100):
    vectores += embeddings(textos[i:i + 100], "RETRIEVAL_DOCUMENT")

registros = []
for f, v in zip(filas, vectores):
    registros.append({
        "prenda": f["prenda"].strip(),
        "servicio": f["servicio"].strip(),
        "precio": float(f["precio"]),
        "unidad": f["unidad"].strip() or "pieza",
        "descripcion": f["descripcion"].strip() or None,
        "notas": f["notas"].strip() or None,
        "embedding": "[" + ",".join(str(x) for x in v) + "]",
        "activo": True,
    })

r = httpx.post(
    f"{URL}/rest/v1/precios_ropa?on_conflict=prenda,servicio",
    headers={
        "apikey": LLAVE,
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    },
    json=registros,
    timeout=30,
)
r.raise_for_status()
print(f"{len(registros)} precios cargados")