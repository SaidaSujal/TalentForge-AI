"""migrate_policy_chunks_to_2048_dimensions

Revision ID: 0008
Revises: 0007
Create Date: 2026-10-13 14:00:00.000000+00:00
"""

from __future__ import annotations

import re
from typing import Sequence, Union

from pgvector.sqlalchemy import Vector
import sqlalchemy as sa

import alembic.op as op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Drop existing vector indexes on policy_chunks
    op.execute("DROP INDEX IF EXISTS ix_policy_chunks_embedding_hnsw;")
    op.execute("DROP INDEX IF EXISTS ix_policy_chunks_embedding_ivfflat;")

    # 2. Reset existing 1024-dimension embeddings to NULL to avoid invalid vector space cast.
    # Note: Policy chunks must be re-embedded using PolicyReembeddingService.
    op.execute("UPDATE policy_chunks SET embedding = NULL WHERE embedding IS NOT NULL;")

    # 3. Alter column embedding to Vector(2048) and allow NULL during re-embedding transition
    op.alter_column(
        "policy_chunks",
        "embedding",
        type_=Vector(2048),
        existing_type=Vector(1024),
        nullable=True,
        existing_nullable=False,
    )

    # 4. Create vector similarity index if supported by pgvector
    conn = op.get_bind()
    res = conn.execute(
        sa.text("SELECT extversion FROM pg_extension WHERE extname = 'vector';")
    )
    row = res.fetchone()
    if row:
        version_str = row[0]
        version_digits = [int(x) for x in re.findall(r"\d+", version_str)]
        # pgvector >= 0.7.0 supports halfvec for indexing dimensions > 2000 (up to 4000)
        if version_digits >= [0, 7, 0]:
            conn.execute(
                sa.text(
                    "CREATE INDEX ix_policy_chunks_embedding_hnsw ON policy_chunks "
                    "USING hnsw ((embedding::halfvec(2048)) halfvec_cosine_ops);"
                )
            )


def downgrade() -> None:
    # 1. Drop 2048-dimension index
    op.execute("DROP INDEX IF EXISTS ix_policy_chunks_embedding_hnsw;")

    # 2. Reset embeddings to NULL before casting back to 1024-dimension vector space
    op.execute("UPDATE policy_chunks SET embedding = NULL WHERE embedding IS NOT NULL;")

    # 3. Alter column embedding back to Vector(1024)
    op.alter_column(
        "policy_chunks",
        "embedding",
        type_=Vector(1024),
        existing_type=Vector(2048),
        nullable=False,
        existing_nullable=True,
    )

    # 4. Recreate 1024-dimension HNSW index
    conn = op.get_bind()
    res = conn.execute(
        sa.text("SELECT extversion FROM pg_extension WHERE extname = 'vector';")
    )
    row = res.fetchone()
    if row:
        version_str = row[0]
        version_digits = [int(x) for x in re.findall(r"\d+", version_str)]
        if version_digits >= [0, 5, 0]:
            conn.execute(
                sa.text(
                    "CREATE INDEX ix_policy_chunks_embedding_hnsw ON policy_chunks "
                    "USING hnsw (embedding vector_cosine_ops);"
                )
            )
