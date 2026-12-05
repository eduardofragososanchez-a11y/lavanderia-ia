import os
import psycopg
from dotenv import load_dotenv

load_dotenv()
with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10) as c:
    print(c.execute("select current_user, now()").fetchone())