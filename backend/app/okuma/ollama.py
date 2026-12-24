"""Yerel model okuyucusu: Ollama (http://ollama:11434/api/chat).

İsteğe bağlıdır; yalnızca OKUMA_SAGLAYICI=ollama ile seçilir. Belge kurum dışına çıkmaz: istek,
komisyonun kendi makinesinde çalışan Ollama'ya gider. Anahtar gerekmez.

Talimat, alan listesi, JSON şeması ve doğrulama öteki okuyucularla aynıdır (MesajliOkuyucu). Ollama
PDF okumaz: PDF'in her sayfası görüntüye (JPEG) çevrilir; fotoğraflar da aynı genişliğe küçültülür.
Cevabın şemaya uyması için şema "format" alanında gönderilir (structured outputs).

Görsel modeller yavaştır, özellikle ekran kartı yoksa. Zaman aşımı OLLAMA_ZAMAN_ASIMI_SN ile ayarlanır
(varsayılan 15 dakika). Zaman aşımında istek hemen yinelenmez: ServisHatasi verilir, belge
"okuma bekliyor"a geçer ve zamanlayıcı OKUMA_YENIDEN_DENEME_DK sonra yeniden dener. Bağlantı kopması ve
sunucu hatası (model belleğe yüklenirken olabilir) bir kez kısa beklemeyle yinelenir.
"""

import base64
import io
import json
import time
from collections.abc import Callable

import httpx
from PIL import Image, ImageOps

from app.okuma.mesajli import Kullanim, MesajliOkuyucu, Parca
from app.okuma.temel import OkumaHatasi, ServisHatasi

VARSAYILAN_ADRES = "http://ollama:11434"
VARSAYILAN_ZAMAN_ASIMI_SN = 900.0
VARSAYILAN_GORUNTU_GENISLIGI = 1024
VARSAYILAN_BAGLAM = 16384
JPEG_KALITESI = 90


def kok_adres(adres: str) -> str:
    return (adres or VARSAYILAN_ADRES).strip().rstrip("/")


def _jpeg(goruntu: Image.Image, genislik: int) -> bytes:
    goruntu = goruntu.convert("RGB")
    if goruntu.width > genislik:
        oran = genislik / goruntu.width
        goruntu = goruntu.resize((genislik, max(1, round(goruntu.height * oran))), Image.Resampling.LANCZOS)
    tampon = io.BytesIO()
    goruntu.save(tampon, "JPEG", quality=JPEG_KALITESI)
    return tampon.getvalue()


def goruntulere_cevir(icerik: bytes, mime_turu: str, genislik: int) -> list[bytes]:
    """Belgeyi modele gidecek JPEG görüntülere çevirir: PDF'te sayfa başına bir görüntü."""
    try:
        if mime_turu != "application/pdf":
            return [_jpeg(ImageOps.exif_transpose(Image.open(io.BytesIO(icerik))), genislik)]
        import pypdfium2

        from app.okuma.ikinci_bakis import _pdfium_kilidi

        with _pdfium_kilidi:
            pdf = pypdfium2.PdfDocument(icerik)
            try:
                cikti = []
                for sayfa in pdf:
                    olcek = genislik / sayfa.get_width()
                    cikti.append(_jpeg(sayfa.render(scale=olcek).to_pil(), genislik))
                return cikti
            finally:
                pdf.close()
    except Exception as e:      # bozuk ya da şifreli dosya
        raise OkumaHatasi(f"Belge görüntüye çevrilemedi ({type(e).__name__}).") from None


class OllamaOkuyucu(MesajliOkuyucu):
    saglayici = "ollama"
    # Zaman aşımında hemen yinelenmez; bağlantı ve sunucu hatasında bir kez yinelenir.
    en_cok_yeniden_deneme = 1
    zaman_asiminda_yeniden_dene = False

    def __init__(
        self,
        adres: str,
        model: str,
        istemci: httpx.Client | None = None,
        uyu: Callable[[float], None] = time.sleep,
        zaman_asimi: float = VARSAYILAN_ZAMAN_ASIMI_SN,
        goruntu_genisligi: int = VARSAYILAN_GORUNTU_GENISLIGI,
        baglam: int = VARSAYILAN_BAGLAM,
    ):
        if not model:
            raise OkumaHatasi("OLLAMA_MODEL boş. Model adını .env dosyasına yazın (bkz. docs/kurulum.md).")
        self.model = model
        self.kok = kok_adres(adres)
        self.adres = f"{self.kok}/api/chat"
        self.zaman_asimi = zaman_asimi
        self.goruntu_genisligi = int(goruntu_genisligi)
        self.baglam = int(baglam)
        # Önbellek anahtarına girer (okuma_isi.onbellek_anahtari): genişlik değişince yeniden okunur
        self.cozunurluk = f"{self.goruntu_genisligi}px"
        self._anahtar = ""
        self._istemci = istemci or httpx.Client(timeout=zaman_asimi)
        self._uyu = uyu

    def __repr__(self) -> str:
        return f"OllamaOkuyucu(adres={self.kok!r}, model={self.model!r})"

    def _basliklar(self) -> dict:
        return {"Content-Type": "application/json"}

    def _govde(self, sistem: str, parcalar: list[Parca], sema: dict) -> dict:
        """Metin parçası yeni bir kullanıcı mesajı açar; ardından gelen belgeler o mesajın görüntüleri olur.
        Böylece ikinci bakıştaki "kutu metni + kutu görüntüsü" sırası korunur."""
        mesajlar: list[dict] = [{"role": "system", "content": sistem}]
        for p in parcalar:
            if p.metin is not None:
                mesajlar.append({"role": "user", "content": p.metin})
                continue
            if mesajlar[-1]["role"] != "user":
                mesajlar.append({"role": "user", "content": ""})
            mesajlar[-1].setdefault("images", []).extend(
                base64.b64encode(g).decode("ascii")
                for g in goruntulere_cevir(p.icerik, p.mime_turu, self.goruntu_genisligi)
            )
        return {
            "model": self.model,
            "messages": mesajlar,
            "format": sema,
            "stream": False,
            "options": {"temperature": 0, "num_ctx": self.baglam},
        }

    def _cevap(self, ham: dict) -> tuple[object, Kullanim]:
        try:
            metin = ham["message"]["content"]
        except (KeyError, TypeError):
            raise OkumaHatasi("Cevapta model çıktısı bulunamadı.") from None
        try:
            veri = json.loads(metin or "")
        except ValueError:
            raise OkumaHatasi(f"Cevap JSON değil: {str(metin)[:200]}") from None
        return veri, Kullanim(giris=int(ham.get("prompt_eval_count") or 0), cikis=int(ham.get("eval_count") or 0))

    def _hata_denetle(self, durum: int, mesaj: str) -> None:
        # Model indirilmemişse belge sorunu değil, kurulum eksiği: belge bekler, model inince okunur.
        if durum == 404:
            raise ServisHatasi(f"Ollama'da {self.model!r} modeli yok ({mesaj}). "
                               f"Sunucuda: ollama pull {self.model}")


def yuklu_modeller(adres: str, istemci: httpx.Client | None = None, zaman_asimi: float = 10.0) -> list[str]:
    """Ollama'da indirilmiş modellerin adları (GET /api/tags). Ulaşılamazsa ServisHatasi."""
    istemci = istemci or httpx.Client(timeout=zaman_asimi)
    try:
        yanit = istemci.get(f"{kok_adres(adres)}/api/tags")
    except (httpx.TimeoutException, httpx.TransportError) as e:
        raise ServisHatasi(f"Ollama'ya ulaşılamadı ({type(e).__name__}).") from None
    if yanit.status_code != 200:
        raise ServisHatasi(f"Ollama {yanit.status_code} döndü.")
    try:
        return [str(m.get("name") or m.get("model")) for m in yanit.json().get("models") or []]
    except (ValueError, AttributeError):
        raise ServisHatasi("Ollama'nın model listesi okunamadı.") from None


def model_yuklu_mu(model: str, yukluler: list[str]) -> bool:
    """"qwen2.5vl" ile "qwen2.5vl:latest" aynı modeldir."""
    ad = model if ":" in model else f"{model}:latest"
    return model in yukluler or ad in yukluler
