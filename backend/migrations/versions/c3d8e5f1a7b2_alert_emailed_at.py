"""alerts.emailed_at for alert e-mails

Revision ID: c3d8e5f1a7b2
Revises: b7c1f0a2d9e4
Create Date: 2026-12-22 09:00:00

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'c3d8e5f1a7b2'
down_revision = 'b7c1f0a2d9e4'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('alerts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('emailed_at', sa.DateTime(timezone=True), nullable=True))
    # Alerts that existed before e-mail was set up are not sent.
    op.execute("UPDATE alerts SET emailed_at = now()")


def downgrade():
    with op.batch_alter_table('alerts', schema=None) as batch_op:
        batch_op.drop_column('emailed_at')
