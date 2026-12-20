"""Initial schema matching app.models (generated via models metadata for accuracy)."""
from alembic import op
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__),"..",".."))
from app.db import Base
import app.models  # noqa
revision="001"; down_revision=None; branch_labels=None; depends_on=None
def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind)
def downgrade():
    Base.metadata.drop_all(op.get_bind())
