"""M0: claim owner, surveyor capacity and missing foreign keys

Revision ID: 0002
Revises: 0001

- claims.customer_id: added nullable, backfilled from policies.customer_id,
  then made NOT NULL with an index and a foreign key.
- surveyors.max_active_inspections: default 5.
- Foreign keys on settlements.claim_id, payments.settlement_id and
  repair_estimates.claim_id. The migration stops before changing anything if
  orphan rows exist, and names the table so they can be fixed first.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORPHAN_CHECKS = {
    "settlements": "SELECT COUNT(*) FROM settlements s LEFT JOIN claims c ON c.id = s.claim_id WHERE c.id IS NULL",
    "payments": "SELECT COUNT(*) FROM payments p LEFT JOIN settlements s ON s.id = p.settlement_id WHERE s.id IS NULL",
    "repair_estimates": "SELECT COUNT(*) FROM repair_estimates r LEFT JOIN claims c ON c.id = r.claim_id WHERE c.id IS NULL",
    "claims (no policy)": "SELECT COUNT(*) FROM claims c LEFT JOIN policies p ON p.id = c.policy_id WHERE p.id IS NULL",
}


def _stop_on_orphans() -> None:
    bind = op.get_bind()
    problems = []
    for table, query in _ORPHAN_CHECKS.items():
        count = bind.execute(sa.text(query)).scalar() or 0
        if count:
            problems.append(f"{table}: {count} orphan row(s)")
    if problems:
        raise RuntimeError(
            "Migration 0002 stopped; fix these rows first: " + "; ".join(problems)
        )


def upgrade() -> None:
    _stop_on_orphans()

    owner_type = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
    with op.batch_alter_table("claims") as batch_op:
        batch_op.add_column(sa.Column("customer_id", owner_type, nullable=True))

    op.execute(
        "UPDATE claims SET customer_id = "
        "(SELECT policies.customer_id FROM policies WHERE policies.id = claims.policy_id)"
    )

    with op.batch_alter_table("claims") as batch_op:
        batch_op.alter_column("customer_id", existing_type=owner_type, nullable=False)
        batch_op.create_index("ix_claims_customer_id", ["customer_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_claims_customer_id_customers", "customers", ["customer_id"], ["id"]
        )

    with op.batch_alter_table("surveyors") as batch_op:
        batch_op.add_column(
            sa.Column(
                "max_active_inspections",
                sa.Integer(),
                server_default=sa.text("5"),
                nullable=False,
            )
        )

    with op.batch_alter_table("settlements") as batch_op:
        batch_op.create_foreign_key(
            "fk_settlements_claim_id_claims", "claims", ["claim_id"], ["id"]
        )
    with op.batch_alter_table("payments") as batch_op:
        batch_op.create_foreign_key(
            "fk_payments_settlement_id_settlements", "settlements", ["settlement_id"], ["id"]
        )
    with op.batch_alter_table("repair_estimates") as batch_op:
        batch_op.create_foreign_key(
            "fk_repair_estimates_claim_id_claims", "claims", ["claim_id"], ["id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("repair_estimates") as batch_op:
        batch_op.drop_constraint("fk_repair_estimates_claim_id_claims", type_="foreignkey")
    with op.batch_alter_table("payments") as batch_op:
        batch_op.drop_constraint("fk_payments_settlement_id_settlements", type_="foreignkey")
    with op.batch_alter_table("settlements") as batch_op:
        batch_op.drop_constraint("fk_settlements_claim_id_claims", type_="foreignkey")
    with op.batch_alter_table("surveyors") as batch_op:
        batch_op.drop_column("max_active_inspections")
    with op.batch_alter_table("claims") as batch_op:
        batch_op.drop_constraint("fk_claims_customer_id_customers", type_="foreignkey")
        batch_op.drop_index("ix_claims_customer_id")
        batch_op.drop_column("customer_id")
