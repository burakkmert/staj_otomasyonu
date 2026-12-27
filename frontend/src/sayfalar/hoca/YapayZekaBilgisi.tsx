// Yönetim paneli: kullanılan yapay zekâ sağlayıcısı ve modeli (salt okunur; .env'den değişir) ve
// "Bağlantıyı dene". Deneme seçili sağlayıcıya küçük bir soru gönderir; belge ya da kişi bilgisi gitmez.
import { useEffect, useState } from "react";
import { yapayZekaBilgisi, yapayZekaDene, type YapayZekaBilgisi as Bilgi, type YapayZekaDenemesi } from "../../api";
import { Dugme } from "../../bilesenler/Dugme";
import { Kart } from "../../bilesenler/Kart";
import { Uyari } from "../../bilesenler/Uyari";

const ADLAR: Record<string, string> = {
  gemini: "Google Gemini",
  anthropic: "Anthropic (Claude)",
  openrouter: "OpenRouter",
  ollama: "Ollama (yerel model)",
  sahte: "Sahte (deneme, dışarıya istek gitmez)",
};

export function YapayZekaBilgisi() {
  const [bilgi, setBilgi] = useState<Bilgi | null>(null);
  const [bekle, setBekle] = useState(false);
  const [sonuc, setSonuc] = useState<YapayZekaDenemesi | null>(null);
  const [hata, setHata] = useState("");

  useEffect(() => {
    yapayZekaBilgisi().then(setBilgi).catch((e: Error) => setHata(e.message));
  }, []);

  async function dene() {
    setBekle(true);
    setHata("");
    setSonuc(null);
    try {
      setSonuc(await yapayZekaDene());
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  // Düğmedeki simge sonucu da gösterir: denemeden önce gönder, sonra başarılı ya da başarısız
  const simge = hata || sonuc?.basarili === false ? "carpi" : sonuc ? "tamam" : "gonder";

  return (
    <Kart baslik="Yapay zekâ" aciklama="Belge okuma ve soru-cevapta kullanılan sağlayıcı. Değiştirmek için .env dosyasındaki OKUMA_SAGLAYICI satırı düzenlenir (docs/kurulum.md).">
      {bilgi && (
        <dl className="ozet">
          <div><dt>Sağlayıcı</dt><dd>{ADLAR[bilgi.saglayici] ?? bilgi.saglayici}</dd></div>
          <div><dt>Okuma modeli</dt><dd className="bolunmez">{bilgi.okuma_modeli}</dd></div>
          <div><dt>Soru-cevap modeli</dt><dd className="bolunmez">{bilgi.sohbet_modeli}</dd></div>
          {bilgi.adres && <div><dt>Adres</dt><dd className="bolunmez">{bilgi.adres}</dd></div>}
          {bilgi.zaman_asimi_sn != null && (
            <div><dt>Okuma zaman aşımı</dt><dd>{Math.round(bilgi.zaman_asimi_sn / 60)} dakika</dd></div>
          )}
        </dl>
      )}
      <div>
        <Dugme tur="ikincil" simge={simge} yukleniyor={bekle} onClick={() => void dene()}>Bağlantıyı dene</Dugme>
      </div>
      <div aria-live="polite">
        {hata && <Uyari tur="hata">{hata}</Uyari>}
        {sonuc && (
          <Uyari tur={sonuc.basarili ? "basari" : "hata"} baslik={sonuc.basarili ? "Bağlantı çalışıyor" : "Bağlantı çalışmıyor"}>
            <p className="kucuk-yazi">{sonuc.mesaj}</p>
          </Uyari>
        )}
      </div>
    </Kart>
  );
}
