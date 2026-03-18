"""empty message

Revision ID: cc15cc979fe2
Revises: 26e924b064aa
Create Date: 2025-02-20 23:54:15.770700

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'cc15cc979fe2'
down_revision = '26e924b064aa'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        'tasks',
        'id',
        server_default=sa.text("gen_random_uuid()")
    )
    op.alter_column(
        'products',
        'is_billet',
        server_default=sa.text("FALSE")
    )
    op.alter_column(
        'plans',
        'generate',
        server_default=sa.text("FALSE")
    )
    op.alter_column(
        'batchs',
        'count_received',
        server_default='0'
    )
    op.alter_column(
        'batchs',
        'count_rejected',
        server_default='0'
    )
    op.alter_column(
        'batchs',
        'comment',
        server_default=''
    )


def downgrade() -> None:
    op.alter_column(
        'tasks',
        'id',
        server_default=None
    )
    op.alter_column(
        'products',
        'is_billet',
        server_default=None
    )
    op.alter_column(
        'plans',
        'generate',
        server_default=None
    )
    op.alter_column(
        'batchs',
        'count_received',
        server_default=None
    )
    op.alter_column(
        'batchs',
        'count_rejected',
        server_default=None
    )
    op.alter_column(
        'batchs',
        'comment',
        server_default=None
    )
