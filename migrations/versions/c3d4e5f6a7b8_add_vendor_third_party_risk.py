"""vendor criticality/risk score; assessment token + attestation fields

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
"""
from alembic import op
import sqlalchemy as sa

revision = 'c3d4e5f6a7b8'
down_revision = 'b2c3d4e5f6a7'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('vendors') as b:
        b.add_column(sa.Column('criticality', sa.String(20), nullable=True, server_default='Medium'))
        b.add_column(sa.Column('risk_score', sa.Integer(), nullable=True))
        b.add_column(sa.Column('risk_tier', sa.String(20), nullable=True))
    with op.batch_alter_table('vendor_assessments') as b:
        b.add_column(sa.Column('token_hash', sa.String(64), nullable=True))
        b.add_column(sa.Column('token_expires_at', sa.DateTime(), nullable=True))
        b.add_column(sa.Column('sent_to_email', sa.String(120), nullable=True))
        b.add_column(sa.Column('attested_by', sa.String(100), nullable=True))
        b.add_column(sa.Column('attested_title', sa.String(100), nullable=True))
        b.add_column(sa.Column('attested_at', sa.DateTime(), nullable=True))
        b.create_index('ix_vendor_assessments_token_hash', ['token_hash'], unique=True)


def downgrade():
    with op.batch_alter_table('vendor_assessments') as b:
        b.drop_index('ix_vendor_assessments_token_hash')
        for c in ('attested_at', 'attested_title', 'attested_by', 'sent_to_email', 'token_expires_at', 'token_hash'):
            b.drop_column(c)
    with op.batch_alter_table('vendors') as b:
        for c in ('risk_tier', 'risk_score', 'criticality'):
            b.drop_column(c)
