"""Veritabanındaki takvimi tarih hesabının kullandığı Takvim nesnesine çevirir."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modeller import AkademikTakvim, Tatil, TatilTuru
from app.tarih import Takvim


def takvimi_yukle(db: Session) -> Takvim:
    tatiller = db.scalars(select(Tatil)).all()
    return Takvim(
        tam_tatiller=frozenset(t.tarih for t in tatiller if t.tur == TatilTuru.tam),
        yarim_gunler=frozenset(t.tarih for t in tatiller if t.tur == TatilTuru.yarim),
        # Bir yılın en az bir tatili girildiyse o yıl girilmiş sayılır.
        girilen_yillar=frozenset(t.tarih.year for t in tatiller),
    )


def bahar_butunlemesi_son_gun(db: Session, akademik_yil: str) -> date | None:
    olay = db.scalar(
        select(AkademikTakvim).where(
            AkademikTakvim.akademik_yil == akademik_yil,
            AkademikTakvim.olay == "bahar_butunlemesi",
        )
    )
    return olay.bitis if olay else None
