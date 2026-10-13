
"""add endpoint agent uuid

Revision ID: f832b9dbf091
Revises: 6a5674986c6f
Create Date: 2026-10-13 16:41:14.524740
"""

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# Alembic revision identifiers
revision: str = "f832b9dbf091"
down_revision: Union[str, Sequence[str], None] = "6a5674986c6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add unique agent identities without losing existing data."""

    # Step 1: Add the column, initially allowing NULL values.
    op.add_column(
        "endpoints",
        sa.Column("agent_uuid", sa.Uuid(), nullable=True),
    )

    # Step 2: Assign a different UUID to each existing endpoint.
    connection = op.get_bind()

    endpoint_ids = connection.execute(
        sa.text("SELECT id FROM endpoints")
    ).scalars().all()

    for endpoint_id in endpoint_ids:
        connection.execute(
            sa.text(
                "UPDATE endpoints "
                "SET agent_uuid = :agent_uuid "
                "WHERE id = :endpoint_id"
            ),
            {
                "agent_uuid": uuid.uuid4(),
                "endpoint_id": endpoint_id,
            },
        )

    # Step 3: Make UUID mandatory for every endpoint.
    op.alter_column(
        "endpoints",
        "agent_uuid",
        existing_type=sa.Uuid(),
        nullable=False,
    )

    # Step 4: Prevent duplicate UUIDs.
    op.create_unique_constraint(
        "uq_endpoints_agent_uuid",
        "endpoints",
        ["agent_uuid"],
    )


def downgrade() -> None:
    """Remove the agent UUID column."""

    op.drop_constraint(
        "uq_endpoints_agent_uuid",
        "endpoints",
        type_="unique",
    )

    op.drop_column("endpoints", "agent_uuid")
