"""Bölümün resmi şablonunu (bos_formlar/*.docx) öğrencinin bilgileriyle doldurup PDF yapar.

- Başlık kutusuna (doküman no, ilk yayın ve revizyon tarihi, revizyon no, sayfa) dokunulmaz;
  şablondaki güncel sürüm olduğu gibi basılır.
- Yalnızca yazı alanları doldurulur. İmza, kaşe, öğrencinin elle yazacağı tarih ve komisyonun alanları
  şablondaki gibi boş kalır; boş bırakılan alan (ör. faks) da boş kalır.
- docx'ten PDF'e LibreOffice çevirir (backend imajında kurulu). Form tek sayfaya sığmazsa satır
  yükseklikleri biraz küçültülüp yeniden denenir.
- PDF'in meta verisine görünmez bir kimlik yazılır (/StajKimlik): başvuru numarası, form, sürüm ve
  bilgilerin özeti. Yüklenen PDF'te bu kimlik varsa belge başvuruyla eşleştirilir (app.formlar.islemler).
  Görünür karekod yoktur.
"""

import io
import re
import shutil
import subprocess
import tempfile
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

import docx
from docx.shared import Pt
from pypdf import PdfReader, PdfWriter

from app.formlar.tanim import GUNLER

YAZI_TIPI = "Liberation Sans"
KIMLIK_ANAHTARI = "/StajKimlik"
KIMLIK_ONEKI = "staj-otomasyonu"


class SablonHatasi(Exception):
    """Form PDF'e çevrilemedi (LibreOffice yok ya da çevirme bozuldu)."""


def sablon_yolu(tur: str) -> Path:
    from app.yapilandirma import yapilandirma

    yol = Path(yapilandirma().bos_formlar_klasoru) / f"{tur}.docx"
    if not yol.exists():
        raise SablonHatasi(f"{tur} şablonu bulunamadı (bos_formlar/{tur}.docx).")
    return yol


# --- docx doldurma ---------------------------------------------------------------------

# EK-1 ve EK-1A: alan -> (tablo, satır, sütun)
EK1_HUCRELERI = {
    "ad_soyad": (0, 1, 1), "dogum_tarihi": (0, 2, 1), "ogrenci_no": (0, 3, 1), "onceki_stajlar": (0, 0, 3),
    "isyeri_adi": (1, 0, 1), "faaliyet_alani": (1, 1, 1), "isyeri_telefon": (1, 2, 1), "faks": (1, 3, 1),
    "isyeri_eposta": (1, 4, 1), "calisan_sayisi": (1, 5, 1), "muhendis_sayisi_alani": (1, 6, 1),
    "yurt_disi": (1, 0, 3), "staj_baslama": (1, 1, 3), "staj_bitis": (1, 2, 3), "staj_turu_gun_sayisi": (1, 3, 3),
    "cumartesi": (1, 5, 3), "ucret_aliyor_mu": (1, 6, 3),
    "yetkili_ad": (2, 0, 1), "yetkili_unvan": (2, 1, 1), "yetkili_eposta": (2, 2, 1), "yetkili_telefon": (2, 3, 1),
}
EK2_OGRENCI = {"ad_soyad": 1, "tc_kimlik_no": 2, "dogum_tarihi": 3, "ogrenci_no": 4, "bolum": 5}
EK2_FIRMA = {"vergi_no": 0, "sgk_no": 1, "vergi_dairesi": 2, "firma_adi": 3, "calisan_sayisi": 4,
             "firma_adresi": 6, "banka_sube": 7, "gun_sayisi": 11}


def _yaz(paragraf, metin: str, punto: float = 9) -> None:
    parca = paragraf.add_run(metin)
    parca.font.name, parca.font.size = YAZI_TIPI, Pt(punto)
    parca.font.bold = parca.font.italic = False


# Bindirme (app.formlar.bindirme) doldurmayı izler: hangi hücreye hangi yazı hangi puntoyla yazılıyor.
# Ayarlıysa yazılacak yazıyı o belirler (ölçüm için işaret, boş şablon için hiçbir şey). İş parçacığına özgüdür.
izleyici: ContextVar = ContextVar("form_izleyici", default=None)


def _hucreye(hucre, metin: str, punto: float = 9, degistir: bool = False) -> None:
    iz = izleyici.get()
    if iz is not None:
        metin = iz.hucre(hucre, metin, punto, degistir)
    if metin:
        _yaz(hucre.paragraphs[0], metin, punto)


def _degistir(hucre, metin: str, punto: float = 9) -> None:
    """Hücrenin ilk paragrafındaki yer tutucuyu (ör. 'TR', noktalar) silip yerine metni yazar."""
    iz = izleyici.get()
    if iz is not None:
        iz.yer_tutucu(hucre, "".join(p.text for p in hucre.paragraphs[0].runs))
    for parca in hucre.paragraphs[0].runs:
        parca.text = ""
    _hucreye(hucre, metin, punto, degistir=True)


def _bolum_adi(belge, bolum: str) -> None:
    """Giriş metnindeki '……….Mühendisliği Bölümünde' noktalarının yerine bölüm adı."""
    for p in belge.paragraphs:
        if "Mühendisliği Bölümünde" in p.text and p.text.lstrip().startswith("…"):
            yazildi = False
            for parca in p.runs:
                if re.fullmatch(r"[….\s]*", parca.text) and parca.text and not yazildi:
                    parca.text, yazildi = f"{bolum} ", True
                elif "…" in parca.text:
                    temiz = re.sub(r"^[…\s.]+", "", parca.text)
                    parca.text = temiz if yazildi else f"{bolum} {temiz}"
                    yazildi = True
                elif yazildi and parca.text.startswith("."):
                    parca.text = parca.text.lstrip(".")
                if "Mühendisliği" in parca.text:
                    return
            return


def ek1_doldur(belge, a: dict) -> None:
    t = belge.tables
    _bolum_adi(belge, a.get("bolum") or "")
    _hucreye(t[0].cell(0, 1), " / ".join(x for x in (a.get("tc_kimlik_no"), a.get("uyruk")) if x))
    _hucreye(t[0].cell(3, 3), " / ".join(x for x in (a.get("eposta"), a.get("telefon")) if x), 7.5)
    for alan, (tablo, satir, sutun) in EK1_HUCRELERI.items():
        uzun = alan in ("isyeri_adi", "muhendis_sayisi_alani", "onceki_stajlar")
        _hucreye(t[tablo].cell(satir, sutun), a.get(alan) or "", 8.5 if uzun else 9)
    if a.get("staj_gunleri"):
        for gun in [g.strip() for g in a["staj_gunleri"].split(",")]:
            if gun in GUNLER:
                hucre = t[3].cell(1, GUNLER.index(gun))
                hucre.paragraphs[0].alignment = 1
                _hucreye(hucre, "X", 10)


def ek2_doldur(belge, a: dict) -> None:
    ogrenci, firma = belge.tables
    tarihler = f"{a.get('staj_baslama', '')} - {a.get('staj_bitis', '')}"
    iz = izleyici.get()
    paragraf_tarihi = iz.tarih(a.get("staj_baslama", ""), a.get("staj_bitis", "")) if iz is not None else tarihler
    for p in belge.paragraphs:
        if "staj tarihleri arasında" in p.text:
            for parca in p.runs:
                parca.text = re.sub(r"[….]+/[….]+/202[….]+\s*-\s*[….]+/[….]+/202[….]+", f" {paragraf_tarihi}", parca.text)
    for alan, satir in EK2_OGRENCI.items():
        _hucreye(ogrenci.cell(satir, 1), " " + (a.get(alan) or ""))
    _degistir(ogrenci.cell(6, 1), f": {a.get('telefon', '')}          E-posta: {a.get('eposta', '')}")
    for alan, satir in EK2_FIRMA.items():
        _hucreye(firma.cell(satir, 2), a.get(alan) or "")
    _hucreye(firma.cell(5, 2), " / ".join(x for x in (a.get("firma_telefon"), a.get("firma_faks")) if x))
    if a.get("iban"):
        _degistir(firma.cell(8, 2), a["iban"])
    if a.get("ucret"):
        _degistir(firma.cell(9, 2), a["ucret"])
    _degistir(firma.cell(10, 2), tarihler)


def satirlari_kis(belge, oran: float) -> None:
    for tablo in belge.tables:
        for satir in tablo.rows:
            if satir.height:
                satir.height = int(satir.height * oran)
    if oran < 0.9:
        for bolum in belge.sections:
            bolum.bottom_margin = int(bolum.bottom_margin * oran)


def docx_doldur(tur: str, basilacak: dict, oran: float = 1.0, sablon: Path | None = None) -> bytes:
    """Şablonu doldurur, docx baytlarını döndürür. Başlık ve alt bilgiye dokunulmaz."""
    belge = docx.Document(str(sablon or sablon_yolu(tur)))
    (ek2_doldur if tur == "EK-2" else ek1_doldur)(belge, basilacak)
    if oran < 1:
        satirlari_kis(belge, oran)
    cikti = io.BytesIO()
    belge.save(cikti)
    return cikti.getvalue()


# --- PDF ---------------------------------------------------------------------------------


def libreoffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def docx_pdf(icerik: bytes) -> bytes:
    """docx -> PDF (LibreOffice). Her çevirme kendi profil klasörünü kullanır; aynı anda iki çevirme
    birbirini bozmaz."""
    program = libreoffice()
    if program is None:
        raise SablonHatasi("LibreOffice kurulu değil; form PDF'e çevrilemiyor.")
    with tempfile.TemporaryDirectory(prefix="form_") as klasor:
        k = Path(klasor)
        (k / "form.docx").write_bytes(icerik)
        try:
            subprocess.run(
                [program, f"-env:UserInstallation=file://{k / 'profil'}", "--headless", "--convert-to", "pdf",
                 "--outdir", str(k), str(k / "form.docx")],
                check=True, capture_output=True, timeout=120, env={"HOME": str(k), "PATH": "/usr/bin:/bin"},
            )
        except (subprocess.SubprocessError, OSError) as e:
            raise SablonHatasi(f"Form PDF'e çevrilemedi: {type(e).__name__}") from None
        pdf = k / "form.pdf"
        if not pdf.exists():
            raise SablonHatasi("Form PDF'e çevrilemedi.")
        return pdf.read_bytes()


def sayfa_sayisi(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)


@dataclass(frozen=True)
class Kimlik:
    basvuru_id: int
    tur: str
    surum: int
    ozet: str

    def metin(self) -> str:
        return f"{KIMLIK_ONEKI};v1;basvuru={self.basvuru_id};tur={self.tur};surum={self.surum};ozet={self.ozet[:16]}"


def kimlik_coz(metin: str | None) -> Kimlik | None:
    if not metin or not str(metin).startswith(KIMLIK_ONEKI + ";"):
        return None
    parcalar = dict(p.split("=", 1) for p in str(metin).split(";") if "=" in p)
    try:
        return Kimlik(int(parcalar["basvuru"]), parcalar["tur"], int(parcalar["surum"]), parcalar.get("ozet", ""))
    except (KeyError, ValueError):
        return None


def kimlik_yaz(pdf: bytes, kimlik: Kimlik, baslik: str) -> bytes:
    okuyucu = PdfReader(io.BytesIO(pdf))
    yazici = PdfWriter(clone_from=okuyucu)
    yazici.add_metadata({KIMLIK_ANAHTARI: kimlik.metin(), "/Title": baslik,
                         "/Creator": "Staj Portalı · Bilgisayar Mühendisliği"})
    cikti = io.BytesIO()
    yazici.write(cikti)
    return cikti.getvalue()


def kimlik_oku(icerik: bytes) -> Kimlik | None:
    """Yüklenen PDF'teki görünmez kimlik; yoksa (taranmış belge, fotoğraf) None."""
    if not icerik.startswith(b"%PDF-"):
        return None
    try:
        meta = PdfReader(io.BytesIO(icerik)).metadata or {}
        return kimlik_coz(meta.get(KIMLIK_ANAHTARI))
    except Exception:  # bozuk PDF: kimlik yok sayılır, okuma kendisi hata verir
        return None


_SABLON_RESIMLERI: dict[str, frozenset[str]] = {}


def sablon_resimleri(tur: str) -> frozenset[str]:
    """Şablonun kendi resimleri (başlık kutusundaki üniversite logosu): sistemin bastığı formda vardır,
    yapıştırılmış imza ya da kaşe sayılmaz. Boş şablon bir kez PDF'e çevrilir, sonuç bellekte tutulur."""
    if tur not in _SABLON_RESIMLERI:
        from app import pdf_inceleme

        try:
            if _bindirme():
                from app.formlar import bindirme

                pdf = bindirme.bos_pdf(tur)
            else:
                pdf = docx_pdf(docx_doldur(tur, {}))
        except (SablonHatasi, OSError):
            return frozenset()          # bu kez bilinmiyor; sonraki yüklemede yeniden denenir
        _SABLON_RESIMLERI[tur] = frozenset(r["ozet"] for r in pdf_inceleme.resimleri_bul(pdf) or [])
    return _SABLON_RESIMLERI[tur]


def _bindirme() -> bool:
    from app.yapilandirma import yapilandirma

    return yapilandirma().pdf_uretici == "bindirme"


def pdf_uret(tur: str, basilacak: dict, kimlik: Kimlik, baslik: str, sablon: Path | None = None) -> bytes:
    """Formu doldurur, tek sayfaya sığdırır, PDF'e çevirir ve kimliği yazar.
    PDF_URETICI=bindirme ise LibreOffice yerine hazır şablon PDF'inin üzerine yazılır (app.formlar.bindirme)."""
    if _bindirme() and sablon is None:
        from app.formlar import bindirme

        return kimlik_yaz(bindirme.pdf_uret(tur, basilacak), kimlik, baslik)
    pdf = b""
    for oran in (1.0, 0.92, 0.84, 0.76):
        pdf = docx_pdf(docx_doldur(tur, basilacak, oran, sablon))
        if sayfa_sayisi(pdf) == 1:
            break
    return kimlik_yaz(pdf, kimlik, baslik)
