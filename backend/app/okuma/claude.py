"""Claude okuyucusu: sonra eklenecek.

Eklenirken GeminiOkuyucu ile aynı arayüze uyacak: oku ve isaretlere_bak (belge, tanim) -> OkumaSonucu.
Aynı TALIMAT ve json_semasi (app.okuma.sema) kullanılacak; anahtar STAJ_CLAUDE_KEY'den okunacak.
"""

from app.okuma.alanlar import BelgeTanimi
from app.okuma.temel import Belge, OkumaHatasi, OkumaSonucu


class ClaudeOkuyucu:
    saglayici = "claude"

    def __init__(self, anahtar: str, model: str):
        if not anahtar:
            raise OkumaHatasi("STAJ_CLAUDE_KEY boş. Anahtarı .env dosyasına yazın.")
        self.model = model

    def __repr__(self) -> str:
        return f"ClaudeOkuyucu(model={self.model!r})"

    def oku(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        raise OkumaHatasi("Claude okuyucusu henüz eklenmedi; OKUMA_SAGLAYICI=gemini kullanın.")

    def isaretlere_bak(self, belge: Belge, tanim: BelgeTanimi) -> OkumaSonucu:
        raise OkumaHatasi("Claude okuyucusu henüz eklenmedi; OKUMA_SAGLAYICI=gemini kullanın.")

    def defter_oku(self, belge: Belge) -> OkumaSonucu:
        raise OkumaHatasi("Claude okuyucusu henüz eklenmedi; OKUMA_SAGLAYICI=gemini kullanın.")
