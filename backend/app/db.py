import os, uuid
from sqlalchemy import create_engine, String, JSON, LargeBinary, TypeDecorator
from sqlalchemy.orm import declarative_base, sessionmaker
from .core import Settings

connect_args = {"check_same_thread": False} if Settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(Settings.DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class VectorType(TypeDecorator):
    """pgvector VECTOR on PostgreSQL; JSON fallback elsewhere (portable local/dev)."""
    impl = JSON
    cache_ok = True
    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            try:
                from pgvector.sqlalchemy import Vector
                return dialect.type_descriptor(Vector(256))
            except Exception:
                return dialect.type_descriptor(JSON())
        return dialect.type_descriptor(JSON())

Base = declarative_base()
def new_id(): return str(uuid.uuid4())
def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()
