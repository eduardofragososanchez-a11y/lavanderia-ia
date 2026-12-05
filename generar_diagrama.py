"""Genera el diagrama del grafo DESDE EL CÓDIGO (no dibujado a mano).

    python generar_diagrama.py

Crea docs/grafo.mmd (texto Mermaid, sin internet) y, si hay conexión,
docs/grafo.png.
"""
import os
import pathlib

os.environ["MODO_STUDIO"] = "1"  # no abrir la memoria Postgres

from agente import definir_grafo  # noqa: E402

DOCS = pathlib.Path("docs")
DOCS.mkdir(exist_ok=True)

g = definir_grafo().compile().get_graph()

(DOCS / "grafo.mmd").write_text(g.draw_mermaid(), encoding="utf-8")
print("Escrito docs/grafo.mmd")

try:
    (DOCS / "grafo.png").write_bytes(g.draw_mermaid_png())
    print("Escrito docs/grafo.png")
except Exception as e:  # el PNG usa un servicio web (mermaid.ink)
    print(f"No se pudo generar el PNG ({type(e).__name__}); usa el .mmd.")
    