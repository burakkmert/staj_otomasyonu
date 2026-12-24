"""Komisyonun yüklediği kaynak belgelerden (yönetmelik, yönerge, el kitabı) metin çıkarma.

PDF'te metin katmanı okunur (pypdf); taranmış, metni olmayan PDF reddedilir. Word (.docx)
paragrafları sırayla alınır; başlık biçimindeki paragraflar "## " başlığı olur, böylece belge
bölümlere ayrılır. Düz metin ve Markdown olduğu gibi okunur. Belge modele bütün olarak gitmez;
yalnızca soruyla örtüşen parçaları gider.
"""

import io

PDF, DOCX = "application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
UZANTILAR = {".pdf": PDF, ".docx": DOCX, ".txt": "text/plain", ".md": "text/markdown"}
EN_BUYUK_BAYT = 20 * 1024 * 1024
EN_AZ_KARAKTER = 200


class BelgeOkunamadi(Exception):
    """Belgeden metin çıkarılamadı. Mesaj kullanıcıya gösterilir."""


def mime_turu(dosya_adi: str) -> str | None:
    ad = dosya_adi.lower()
    for uzanti, tur in UZANTILAR.items():
        if ad.endswith(uzanti):
            return tur
    return None


def _pdf(icerik: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        okuyucu = PdfReader(io.BytesIO(icerik))
        if okuyucu.is_encrypted:
            raise BelgeOkunamadi("PDF parolalı; parolasız bir kopyasını yükleyin.")
        sayfalar = [(s.extract_text() or "").strip() for s in okuyucu.pages]
    except PdfReadError:
        raise BelgeOkunamadi("PDF açılamadı.") from None
    return "\n\n".join(s for s in sayfalar if s)


def _docx(icerik: bytes) -> str:
    import docx

    try:
        belge = docx.Document(io.BytesIO(icerik))
    except Exception:
        raise BelgeOkunamadi("Word dosyası açılamadı.") from None
    satirlar = []
    for p in belge.paragraphs:
        metin = p.text.strip()
        if not metin:
            continue
        stil = (p.style.name if p.style is not None else "") or ""
        satirlar.append(f"## {metin}" if stil.lower().startswith(("heading", "başlık")) else metin)
    for tablo in belge.tables:
        for satir in tablo.rows:
            hucreler = [h.text.strip() for h in satir.cells]
            if any(hucreler):
                satirlar.append(" | ".join(hucreler))
    return "\n\n".join(satirlar)


def metin_cikar(icerik: bytes, mime: str) -> str:
    if len(icerik) > EN_BUYUK_BAYT:
        raise BelgeOkunamadi("Dosya 20 MB'tan büyük olamaz.")
    if mime == PDF:
        metin = _pdf(icerik)
    elif mime == DOCX:
        metin = _docx(icerik)
    else:
        try:
            metin = icerik.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise BelgeOkunamadi("Metin dosyası UTF-8 olmalı.") from None
    metin = metin.replace("\x00", "").strip()
    if len(metin) < EN_AZ_KARAKTER:
        raise BelgeOkunamadi("Belgede okunabilir metin bulunamadı. Taranmış PDF yerine metin içeren bir "
                             "PDF ya da Word dosyası yükleyin.")
    return metin
