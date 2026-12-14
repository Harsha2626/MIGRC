"""add risks.last_reviewed / next_review / review_cycle_days

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
"""
from datetime import date, timedelta
from alembic import op
import sqlalchemy as sa

revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('risks') as b:
        b.add_column(sa.Column('last_reviewed', sa.String(20), nullable=True))
        b.add_column(sa.Column('next_review', sa.String(20), nullable=True))
        b.add_column(sa.Column('review_cycle_days', sa.Integer(), nullable=True, server_default='90'))
    # Existing risks get their first reassessment 90 days out, not an instant overdue flood.
    op.execute(sa.text("UPDATE risks SET next_review = :d WHERE next_review IS NULL")
               .bindparams(d=(date.today() + timedelta(days=90)).strftime('%Y-%m-%d')))


def downgrade():
    with op.batch_alter_table('risks') as b:
        b.drop_column('review_cycle_days')
        b.drop_column('next_review')
        b.drop_column('last_reviewed')
