"""drop fan speed columns (the lab PCs do not report fan speed)

Revision ID: b7c1f0a2d9e4
Revises: 6da2f5e60a15
Create Date: 2026-12-21 15:45:00

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'b7c1f0a2d9e4'
down_revision = '6da2f5e60a15'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('telemetry_samples', schema=None) as batch_op:
        batch_op.drop_column('fan_rpm')
    with op.batch_alter_table('telemetry', schema=None) as batch_op:
        batch_op.drop_column('fan_rpm_min')
        batch_op.drop_column('fan_rpm')


def downgrade():
    with op.batch_alter_table('telemetry', schema=None) as batch_op:
        batch_op.add_column(sa.Column('fan_rpm', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('fan_rpm_min', sa.Float(), nullable=True))
    with op.batch_alter_table('telemetry_samples', schema=None) as batch_op:
        batch_op.add_column(sa.Column('fan_rpm', sa.Float(), nullable=True))
