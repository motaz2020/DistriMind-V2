"""Initial DistriMind schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04

The initial revision materialises the canonical SQLAlchemy metadata. Using the
metadata directly guarantees the bootstrap schema matches the ORM models exactly
(including PostgreSQL enum types and JSONB columns). Later revisions are normal
Alembic autogenerate diffs on top of this baseline.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from app.db.base import Base
from app.db import models  # noqa: F401  (register all models)

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
