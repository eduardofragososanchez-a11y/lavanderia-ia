import os

from dotenv import load_dotenv
from google import genai

load_dotenv()
cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

for m in cliente.models.list():
    if "flash" in m.name:
        print(m.name.replace("models/", ""))