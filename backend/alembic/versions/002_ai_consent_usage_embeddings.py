"""Per-repo LLM consent + usage counters; widen pgvector dim 256 -> 768 (Gemini embeddings)."""
from alembic import op
import sqlalchemy as sa

revision = "002"; down_revision = "001"; branch_labels = None; depends_on = None

def upgrade():
    # Idempotent: migration 001 builds tables from current SQLAlchemy metadata,
    # which may already include these columns on a fresh database.
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("repositories")}
    if "llm_enabled" not in cols:
        op.add_column("repositories", sa.Column("llm_enabled", sa.Boolean(), server_default=sa.true(), nullable=False))
    if "llm_calls_total" not in cols:
        op.add_column("repositories", sa.Column("llm_calls_total", sa.Integer(), server_default="0", nullable=False))
    if "llm_tokens_total" not in cols:
        op.add_column("repositories", sa.Column("llm_tokens_total", sa.Integer(), server_default="0", nullable=False))
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE code_chunks ALTER COLUMN embedding TYPE vector(768)")

def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE code_chunks ALTER COLUMN embedding TYPE vector(256)")
    op.drop_column("repositories", "llm_tokens_total")
    op.drop_column("repositories", "llm_calls_total")
    op.drop_column("repositories", "llm_enabled")
