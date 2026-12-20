import os, uuid
from sqlalchemy import create_engine, String, JSON, LargeBinary, TypeDecorator
from sqlalchemy.orm import declarative_base, sessionmaker
from .core import Settings

connect_args = {"check_same_thread": False, "timeout": 30} if Settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(Settings.DATABASE_URL, connect_args=connect_args, future=True)

if Settings.DATABASE_URL.startswith("sqlite"):
    from sqlalchemy import event
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")  # readers don't block behind analysis writes
        cur.execute("PRAGMA busy_timeout=30000")
        cur.close()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class VectorType(TypeDecorator):
    """pgvector VECTOR on PostgreSQL; JSON fallback elsewhere (portable local/dev)."""
    impl = JSON
    cache_ok = True
    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            try:
                from pgvector.sqlalchemy import Vector
                return dialect.type_descriptor(Vector(768))
            except Exception:
                return dialect.type_descriptor(JSON())
        return dialect.type_descriptor(JSON())

def ensure_runtime_columns():
    """SQLite dev convenience: add newer columns to pre-existing tables.
    Production schema changes belong in Alembic migrations (see alembic/versions/002)."""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    if "repositories" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("repositories")}
        adds = {"llm_enabled": "BOOLEAN DEFAULT 1 NOT NULL", "llm_calls_total": "INTEGER DEFAULT 0 NOT NULL",
                "llm_tokens_total": "INTEGER DEFAULT 0 NOT NULL"}
        with engine.begin() as conn:
            for name, ddl in adds.items():
                if name not in cols:
                    conn.execute(text(f"ALTER TABLE repositories ADD COLUMN {name} {ddl}"))

def ensure_pgvector_extension():
    """Postgres needs CREATE EXTENSION vector before VECTOR columns can exist."""
    if Settings.DATABASE_URL.startswith("postgresql"):
        from sqlalchemy import text
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

Base = declarative_base()
def new_id(): return str(uuid.uuid4())
def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()
