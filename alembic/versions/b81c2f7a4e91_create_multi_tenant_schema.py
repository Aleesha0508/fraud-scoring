
"""Create multi-tenant schema and migrate historical fraud decisions.

Revision ID: b81c2f7a4e91
Revises: 6ae3a72b6d16
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "b81c2f7a4e91"
down_revision = "6ae3a72b6d16"
branch_labels = None
depends_on = None


def upgrade():
    # --------------------------------------------------
    # 1. Create clients
    # --------------------------------------------------

    op.create_table(
        "clients",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("name", name="uq_clients_name"),
    )

    op.create_index("ix_clients_id", "clients", ["id"])
    op.create_index("ix_clients_name", "clients", ["name"])

    # --------------------------------------------------
    # 2. Create API keys
    # --------------------------------------------------

    op.create_table(
        "api_keys",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["clients.id"],
            name="fk_api_keys_client_id_clients",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("key_hash", name="uq_api_keys_key_hash"),
    )

    op.create_index("ix_api_keys_id", "api_keys", ["id"])
    op.create_index("ix_api_keys_client_id", "api_keys", ["client_id"])
    op.create_index("ix_api_keys_key_hash", "api_keys", ["key_hash"])

    # --------------------------------------------------
    # 3. Create model versions
    # --------------------------------------------------

    op.create_table(
        "model_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column(
            "metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("threshold", sa.Float(), nullable=True),
        sa.Column(
            "active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("name", name="uq_model_versions_name"),
    )

    op.create_index("ix_model_versions_id", "model_versions", ["id"])
    op.create_index(
        "ix_model_versions_name",
        "model_versions",
        ["name"],
    )


    # --------------------------------------------------
    # 4. Preserve the existing client and model names
    # --------------------------------------------------

    # Create a dedicated client for historical records.
    # No Python-side ID retrieval is needed.
    op.execute("""
        INSERT INTO clients (name)
        VALUES ('legacy-migrated')
    """)

    # Preserve every historical model-version name.
    # Historical thresholds are unknown, so leave them NULL.
    op.execute("""
        INSERT INTO model_versions (
            name,
            metrics,
            threshold,
            active
        )
        SELECT DISTINCT
            model_version,
            '{"legacy": true}'::jsonb,
            CAST(NULL AS DOUBLE PRECISION),
            false
        FROM fraud_decisions
    """)

    # --------------------------------------------------
    # 5. Rename the legacy table
    # --------------------------------------------------

    op.rename_table("fraud_decisions", "decisions")

    # --------------------------------------------------
    # 6. Add the new decision columns
    # --------------------------------------------------

    op.add_column(
        "decisions",
        sa.Column("client_id", sa.Integer(), nullable=True),
    )

    op.add_column(
        "decisions",
        sa.Column(
            "account_id",
            sa.String(length=100),
            nullable=True,
        ),
    )

    op.add_column(
        "decisions",
        sa.Column(
            "features",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )

    op.add_column(
        "decisions",
        sa.Column(
            "reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )

    op.add_column(
        "decisions",
        sa.Column("model_version_id", sa.Integer(), nullable=True),
    )


    # --------------------------------------------------
    # 7. Migrate all historical decision data
    # --------------------------------------------------

    op.execute("""
        UPDATE decisions AS d
        SET
            client_id = (
                SELECT id
                FROM clients
                WHERE name = 'legacy-migrated'
            ),
            features = jsonb_build_object(
                'transaction_type', d.transaction_type,
                'amount', d.amount
            ),
            reasons = '[]'::jsonb,
            model_version_id = (
                SELECT mv.id
                FROM model_versions AS mv
                WHERE mv.name = d.model_version
            )
    """)

    # --------------------------------------------------
    # 8. Convert the old score column
    # --------------------------------------------------

    op.alter_column(
        "decisions",
        "fraud_score",
        new_column_name="score",
        existing_type=sa.Float(),
        existing_nullable=False,
    )

    # --------------------------------------------------
    # 9. Remove the old columns after migration
    # --------------------------------------------------

    op.drop_column("decisions", "transaction_type")
    op.drop_column("decisions", "amount")
    op.drop_column("decisions", "model_version")

    # --------------------------------------------------
    # 10. Enforce new constraints
    # --------------------------------------------------

    op.alter_column(
        "decisions",
        "client_id",
        existing_type=sa.Integer(),
        nullable=False,
    )

    op.alter_column(
        "decisions",
        "features",
        existing_type=postgresql.JSONB(),
        nullable=False,
    )

    op.alter_column(
        "decisions",
        "reasons",
        existing_type=postgresql.JSONB(),
        nullable=False,
    )

    op.alter_column(
        "decisions",
        "model_version_id",
        existing_type=sa.Integer(),
        nullable=False,
    )

    op.create_foreign_key(
        "fk_decisions_client_id_clients",
        "decisions",
        "clients",
        ["client_id"],
        ["id"],
    )

    op.create_foreign_key(
        "fk_decisions_model_version_id_model_versions",
        "decisions",
        "model_versions",
        ["model_version_id"],
        ["id"],
    )

    # --------------------------------------------------
    # 11. Add the client/time lookup index
    # --------------------------------------------------

    op.create_index(
        "ix_decisions_client_created_at",
        "decisions",
        ["client_id", "created_at"],
    )

    # Rename the old ID index to match the new table.
    op.execute(
        "ALTER INDEX ix_fraud_decisions_id RENAME TO ix_decisions_id"
    )


def downgrade():
    # Remove the new lookup index.
    op.drop_index(
        "ix_decisions_client_created_at",
        table_name="decisions",
    )

    op.drop_constraint(
        "fk_decisions_model_version_id_model_versions",
        "decisions",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_decisions_client_id_clients",
        "decisions",
        type_="foreignkey",
    )

    # Restore the old columns.
    op.add_column(
        "decisions",
        sa.Column("transaction_type", sa.String(length=20), nullable=True),
    )

    op.add_column(
        "decisions",
        sa.Column("amount", sa.Float(), nullable=True),
    )

    op.add_column(
        "decisions",
        sa.Column("model_version", sa.String(length=100), nullable=True),
    )

    connection = op.get_bind()

    connection.execute(
        sa.text("""
            UPDATE decisions AS d
            SET
                transaction_type = COALESCE(
                    d.features ->> 'transaction_type',
                    'UNKNOWN'
                ),
                amount = COALESCE(
                    (d.features ->> 'amount')::double precision,
                    0
                ),
                model_version = mv.name
            FROM model_versions AS mv
            WHERE mv.id = d.model_version_id
        """)
    )

    op.alter_column(
        "decisions",
        "score",
        new_column_name="fraud_score",
        existing_type=sa.Float(),
        existing_nullable=False,
    )

    op.drop_column("decisions", "client_id")
    op.drop_column("decisions", "account_id")
    op.drop_column("decisions", "features")
    op.drop_column("decisions", "reasons")
    op.drop_column("decisions", "model_version_id")

    op.alter_column(
        "decisions",
        "transaction_type",
        existing_type=sa.String(length=20),
        nullable=False,
    )

    op.alter_column(
        "decisions",
        "amount",
        existing_type=sa.Float(),
        nullable=False,
    )

    op.alter_column(
        "decisions",
        "model_version",
        existing_type=sa.String(length=100),
        nullable=False,
    )

    op.rename_table("decisions", "fraud_decisions")

    op.execute(
        "ALTER INDEX ix_decisions_id RENAME TO ix_fraud_decisions_id"
    )

    # Remove new tables.
    op.drop_index("ix_model_versions_name", table_name="model_versions")
    op.drop_index("ix_model_versions_id", table_name="model_versions")
    op.drop_table("model_versions")

    op.drop_index("ix_api_keys_key_hash", table_name="api_keys")
    op.drop_index("ix_api_keys_client_id", table_name="api_keys")
    op.drop_index("ix_api_keys_id", table_name="api_keys")
    op.drop_table("api_keys")

    op.drop_index("ix_clients_name", table_name="clients")
    op.drop_index("ix_clients_id", table_name="clients")
    op.drop_table("clients")
