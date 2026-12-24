// Yönetim paneli: e-posta ayarlarını deneme. Başkanın kendi adresine hemen bir deneme e-postası gider;
// sonuç ve (varsa) hatanın nedeni ekranda yazar. SMTP parolası hiçbir yerde gösterilmez.
import { useState } from "react";
import { testEpostasi, type EpostaDenemesi as Sonuc } from "../../api";
import { Dugme } from "../../bilesenler/Dugme";
import { Kart } from "../../bilesenler/Kart";
import { Uyari } from "../../bilesenler/Uyari";

export function EpostaDenemesi() {
  const [bekle, setBekle] = useState(false);
  const [sonuc, setSonuc] = useState<Sonuc | null>(null);
  const [hata, setHata] = useState("");

  async function gonder() {
    setBekle(true);
    setHata("");
    setSonuc(null);
    try {
      setSonuc(await testEpostasi());
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <Kart baslik="E-posta ayarlarını dene" aciklama="SMTP ayarları .env dosyasındadır (docs/kurulum.md). Deneme e-postası kendi adresinize gider.">
      <div><Dugme tur="ikincil" simge="posta" yukleniyor={bekle} onClick={() => void gonder()}>Test e-postası gönder</Dugme></div>
      <div aria-live="polite">
        {hata && <Uyari tur="hata">{hata}</Uyari>}
        {sonuc && (
          <Uyari tur={sonuc.gonderildi ? "basari" : "hata"} baslik={sonuc.mesaj}>
            <p className="kucuk-yazi">Alıcı: {sonuc.alici} · Yöntem: {sonuc.yontem}</p>
          </Uyari>
        )}
      </div>
    </Kart>
  );
}
