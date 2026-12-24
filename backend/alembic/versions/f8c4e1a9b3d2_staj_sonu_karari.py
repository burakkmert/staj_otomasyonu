"""Staj sonu: komisyonun defter düzeltme isteği ve stajı kapatması

Revision ID: f8c4e1a9b3d2
Revises: e5b8d2f7a6c1
Create Date: 2026-12-24
"""
import sqlalchemy as sa
from alembic import op

revision = 'f8c4e1a9b3d2'
down_revision = 'e5b8d2f7a6c1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('basvurular', sa.Column('defter_duzeltme', sa.Text(), nullable=True))
    op.add_column('basvurular', sa.Column('defter_duzeltme_zamani', sa.DateTime(timezone=True), nullable=True))
    op.add_column('basvurular', sa.Column('staj_sonucu', sa.String(length=20), nullable=True))
    op.add_column('basvurular', sa.Column('kabul_gun', sa.Integer(), nullable=True))
    op.add_column('basvurular', sa.Column('sonuc_notu', sa.Text(), nullable=True))
    op.add_column('basvurular', sa.Column('sonuc_zamani', sa.DateTime(timezone=True), nullable=True))
    op.add_column('basvurular', sa.Column('sonuc_veren_id', sa.Integer(), nullable=True))
    op.create_foreign_key('basvurular_sonuc_veren_id_fkey', 'basvurular', 'kullanicilar', ['sonuc_veren_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('basvurular_sonuc_veren_id_fkey', 'basvurular', type_='foreignkey')
    for ad in ('sonuc_veren_id', 'sonuc_zamani', 'sonuc_notu', 'kabul_gun', 'staj_sonucu',
               'defter_duzeltme_zamani', 'defter_duzeltme'):
        op.drop_column('basvurular', ad)
