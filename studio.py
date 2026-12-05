"""Entrada del grafo para LangGraph Studio (comando: langgraph dev).

Studio pone su propia persistencia, por eso aquí el grafo se compila SIN
checkpointer ni store. MODO_STUDIO evita que agente.py abra la memoria Postgres
al importarse. El grafo es exactamente el mismo que usa el bot (definir_grafo).
"""
import os

os.environ["MODO_STUDIO"] = "1"

from agente import definir_grafo  # noqa: E402

grafo = definir_grafo().compile()
