"""belge resimleri ve yükleme günü

PDF içinde ayrı resim olarak eklenmiş görüntüler (yapıştırılmış imza ve kaşe incelemesi) ve
belgenin sistem gününe göre yüklendiği gün (54 numaralı kontrol).

Revision ID: b7e1c4a90d21
Revises: 5fc96b585480
Create Date: 2026-12-18 12:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = 'b7e1c4a90d21'
down_revision = '5fc96b585480'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('belgeler', sa.Column('yukleme_gunu', sa.Date(), nullable=True))
    op.add_column('belgeler', sa.Column('pdf_incelendi', sa.Boolean(), server_default='false', nullable=False))
    # Var olan belgelerde yükleme günü, yükleme zamanının günüdür.
    op.execute("UPDATE belgeler SET yukleme_gunu = yukleme::date")
    op.create_table(
        'belge_resimleri',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('belge_id', sa.Integer(), nullable=False),
        sa.Column('sayfa', sa.Integer(), nullable=False),
        sa.Column('ozet', sa.String(length=64), nullable=False),
        sa.Column('oran', sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(['belge_id'], ['belgeler.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_belge_resimleri_belge_id'), 'belge_resimleri', ['belge_id'], unique=False)
    op.create_index(op.f('ix_belge_resimleri_ozet'), 'belge_resimleri', ['ozet'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_belge_resimleri_ozet'), table_name='belge_resimleri')
    op.drop_index(op.f('ix_belge_resimleri_belge_id'), table_name='belge_resimleri')
    op.drop_table('belge_resimleri')
    op.drop_column('belgeler', 'pdf_incelendi')
    op.drop_column('belgeler', 'yukleme_gunu')
