import os

import psycopg2
from psycopg2.extras import RealDictCursor

DEFAULT_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/studio_vital"
_INIT_LOCK_ID = 7240011  # trava para vários workers do gunicorn não criarem o schema ao mesmo tempo


def database_url() -> str:
    # Lido a cada conexão (e não na importação) para respeitar o .env carregado pelo app.
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def get_db():
    url = database_url()
    kwargs = {}
    if "render.com" in url or "neon.tech" in url or os.environ.get("PGSSL") == "1":
        kwargs["sslmode"] = "require"
    return psycopg2.connect(url, cursor_factory=RealDictCursor, connect_timeout=10, **kwargs)


def init_db():
    base_dir = os.path.dirname(__file__)
    schema_path = os.path.join(base_dir, "schema.sql")
    seed_path = os.path.join(base_dir, "seed.sql")

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", (_INIT_LOCK_ID,))
            with open(schema_path, "r", encoding="utf-8") as f:
                cur.execute(f.read())
            with open(seed_path, "r", encoding="utf-8") as f:
                cur.execute(f.read())
        conn.commit()
    finally:
        conn.close()
