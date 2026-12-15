"""kendiliginden ogrenci hesabi

Revision ID: 2b34b8b475c9
Revises: a2f226b35d54
Create Date: 2026-12-15 19:35:39.144612
"""
from alembic import op
import sqlalchemy as sa


revision = '2b34b8b475c9'
down_revision = 'a2f226b35d54'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Giriş kodları en çok 10 dakika geçerli; eski kodlar silinip tablo e-postaya bağlanır.
    op.execute("DELETE FROM giris_kodlari")
    op.add_column('giris_kodlari', sa.Column('eposta', sa.String(length=255), nullable=False))
    op.drop_index('ix_giris_kodlari_kullanici_id', table_name='giris_kodlari')
    op.create_index(op.f('ix_giris_kodlari_eposta'), 'giris_kodlari', ['eposta'], unique=False)
    op.drop_constraint('giris_kodlari_kullanici_id_fkey', 'giris_kodlari', type_='foreignkey')
    op.drop_column('giris_kodlari', 'kullanici_id')
    op.alter_column('kullanicilar', 'ad_soyad',
               existing_type=sa.VARCHAR(length=200),
               nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM giris_kodlari")
    op.execute("DELETE FROM kullanicilar WHERE ad_soyad IS NULL")
    op.alter_column('kullanicilar', 'ad_soyad',
               existing_type=sa.VARCHAR(length=200),
               nullable=False)
    op.add_column('giris_kodlari', sa.Column('kullanici_id', sa.INTEGER(), autoincrement=False, nullable=False))
    op.create_foreign_key('giris_kodlari_kullanici_id_fkey', 'giris_kodlari', 'kullanicilar', ['kullanici_id'], ['id'], ondelete='CASCADE')
    op.drop_index(op.f('ix_giris_kodlari_eposta'), table_name='giris_kodlari')
    op.create_index('ix_giris_kodlari_kullanici_id', 'giris_kodlari', ['kullanici_id'], unique=False)
    op.drop_column('giris_kodlari', 'eposta')
