"""Widen file_profiles.architectural_role (VARCHAR(100) -> TEXT) and
generation_method (VARCHAR(30) -> VARCHAR(120)): LLM-generated roles/method
strings exceeded the old limits on Postgres (SQLite ignores VARCHAR lengths)."""
from alembic import op
import sqlalchemy as sa

revision = "003"; down_revision = "002"; branch_labels = None; depends_on = None

def upgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column("file_profiles", "architectural_role", type_=sa.Text(), existing_type=sa.String(100))
        op.alter_column("file_profiles", "generation_method", type_=sa.String(120), existing_type=sa.String(30))

def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column("file_profiles", "generation_method", type_=sa.String(30), existing_type=sa.String(120))
        op.alter_column("file_profiles", "architectural_role", type_=sa.String(100), existing_type=sa.Text())
