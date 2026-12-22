import os
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/studio_vital",
)


def get_db():
    kwargs = {}
    if "render.com" in DATABASE_URL or "neon.tech" in DATABASE_URL or os.environ.get("PGSSL") == "1":
        kwargs["sslmode"] = "require"
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor, **kwargs)


def init_db():
    base_dir = os.path.dirname(__file__)
    schema_path = os.path.join(base_dir, "schema.sql")
    seed_path = os.path.join(base_dir, "seed.sql")

    conn = get_db()
    try:
        with conn.cursor() as cur:
            with open(schema_path, "r", encoding="utf-8") as f:
                cur.execute(f.read())
            with open(seed_path, "r", encoding="utf-8") as f:
                cur.execute(f.read())
        conn.commit()
    finally:
        conn.close()
