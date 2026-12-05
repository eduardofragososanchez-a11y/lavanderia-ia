import sys
from agente import responder

chat_id = int(sys.argv[1]) if len(sys.argv) > 1 else 9020748894  # Moisés
sesion = 1
print("Agente listo. /nuevo = conversación nueva, /salir = terminar")
while True:
    t = input("Tú: ").strip()
    if t == "/salir":
        break
    if t == "/nuevo":
        sesion += 1
        print("(conversación nueva)")
        continue
    print("Agente:", responder(chat_id, t, sesion), "\n")
