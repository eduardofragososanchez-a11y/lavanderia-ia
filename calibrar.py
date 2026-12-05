from rag import buscar

CON_PRECIO = [
    "¿Cuánto cuesta lavar un edredón matrimonial?",
    "¿Y un cobertor individual?",
    "¿Cuánto cuesta secar una carga de ropa?",
    "precio de lavar una cobija",
    "¿Cuánto cobran por las cortinas?",
    "¿Lavan chamarras?",
]
SIN_PRECIO = [
    "¿A qué hora abren?",
    "¿Tienen servicio a domicilio?",
    "¿Dónde están ubicados?",
    "¿Planchan camisas?",
]
DIFICIL = [
    "¿Cuánto cuesta lavar unos tenis?",
]


def mejor(pregunta):
    filas = buscar(pregunta, k=1)
    return filas[0] if filas else None


for titulo, lista in (("CON PRECIO", CON_PRECIO), ("SIN PRECIO", SIN_PRECIO),
                      ("DIFÍCIL", DIFICIL)):
    print(titulo)
    valores = []
    for p in lista:
        f = mejor(p)
        valores.append(f["similitud"])
        print(f"  {f['similitud']:.2f}  {p}  ->  {f['prenda']} / {f['servicio']}")
    print(f"  mínimo: {min(valores):.2f}   máximo: {max(valores):.2f}\n")