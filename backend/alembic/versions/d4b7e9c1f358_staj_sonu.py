"""Staj sonu: zarfın teslim alındığı gün, vlog bağlantısı, belgenin sayfa sayısı

Revision ID: d4b7e9c1f358
Revises: c9f4a2b8d136
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = 'd4b7e9c1f358'
down_revision = 'c9f4a2b8d136'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("basvurular", sa.Column("zarf_teslim", sa.Date(), nullable=True))
    op.add_column("basvurular", sa.Column("vlog_baglantisi", sa.String(500), nullable=True))
    op.add_column("belgeler", sa.Column("sayfa_sayisi", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("belgeler", "sayfa_sayisi")
    op.drop_column("basvurular", "vlog_baglantisi")
    op.drop_column("basvurular", "zarf_teslim")
