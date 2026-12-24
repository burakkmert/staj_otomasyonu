// Öğrenci: Bilgilerim. Ad soyad ve cep telefonu, başvuru komisyona gönderilene kadar düzeltilir; öğrenci numarası,
// okul e-postası ve bağlı kişisel e-posta salt okunur. Ad soyad formlara hesaptan girer: değişince daha önce
// indirilmiş formların yeniden indirilip imzalatılması gerekir (yüklenmiş belge geçersiz, EK-3 onayı sıfırlanır).
import { useEffect, useState, type FormEvent } from "react";
import { ApiHatasi, bilgilerim, bilgilerimiDegistir, type Bilgilerim as Veri, type Kullanici } from "../api";
import { Dugme } from "../bilesenler/Dugme";
import { FormAlani } from "../bilesenler/FormAlani";
import { Kart } from "../bilesenler/Kart";
import { Uyari } from "../bilesenler/Uyari";
import { SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

const ADLAR: Record<string, string> = { "EK-1": "EK-1", "EK-1A": "EK-1A", "EK-2": "EK-2" };

export function Bilgilerim({ degisti }: { degisti: (k: Kullanici) => void }) {
  const [veri, setVeri] = useState<Veri | null>(null);
  const [ad, setAd] = useState("");
  const [telefon, setTelefon] = useState("");
  const [alanHatasi, setAlanHatasi] = useState<Record<string, string>>({});
  const [hata, setHata] = useState("");
  const [kaydedildi, setKaydedildi] = useState(false);
  const [eskiyen, setEskiyen] = useState<string[]>([]);
  const [bekle, setBekle] = useState(false);

  function doldur(v: Veri) {
    setVeri(v);
    setAd(v.ad_soyad ?? "");
    setTelefon(v.telefon ?? "");
  }

  useEffect(() => {
    bilgilerim().then(doldur).catch((e: Error) => setHata(e.message));
  }, []);

  async function kaydet(e: FormEvent) {
    e.preventDefault();
    setHata("");
    setAlanHatasi({});
    setKaydedildi(false);
    setEskiyen([]);
    setBekle(true);
    try {
      const c = await bilgilerimiDegistir(ad, telefon);
      doldur(c);
      degisti(c.kullanici);
      setEskiyen(c.eskiyen_formlar);
      setKaydedildi(true);
    } catch (err) {
      const alanlar = err instanceof ApiHatasi ? err.ayrinti?.alanlar : undefined;
      if (alanlar && typeof alanlar === "object") setAlanHatasi(alanlar as Record<string, string>);
      else setHata((err as Error).message);
      if (err instanceof ApiHatasi && err.durum === 409) bilgilerim().then(doldur).catch(() => undefined);
    } finally {
      setBekle(false);
    }
  }

  if (!veri) return hata ? <Uyari tur="hata">{hata}</Uyari> : <Yukleniyor />;
  const kilitli = !veri.duzenlenebilir;

  return (
    <>
      <SayfaBasi baslik="Bilgilerim">
        Başvurularınızda ve formlarınızda kullanılan bilgiler.
      </SayfaBasi>

      <Kart baslik="Ad soyad ve telefon"
        aciklama={kilitli ? undefined : "Yanlış yazdıysanız başvurunuz komisyona gönderilene kadar düzeltebilirsiniz."}>
        {kilitli && <Uyari tur="bilgi">{veri.kilit_mesaji}</Uyari>}
        <form className="dikey bilgi-formu" onSubmit={kaydet} noValidate>
          <FormAlani etiket="Ad soyad" hata={alanHatasi.ad_soyad}
            yardim={kilitli ? undefined : "Yalnızca harf; adınız ve soyadınız (ör. Ayşe Yılmaz)."}>
            {(b) => (
              <input {...b} type="text" value={ad} onChange={(e) => setAd(e.target.value)} autoComplete="name"
                readOnly={kilitli} required />
            )}
          </FormAlani>
          <FormAlani etiket="Cep telefonu" hata={alanHatasi.telefon} yardim={kilitli ? undefined : "Örnek: 0555 000 00 00"}>
            {(b) => (
              <input {...b} type="tel" value={telefon} onChange={(e) => setTelefon(e.target.value)} autoComplete="tel"
                readOnly={kilitli} required />
            )}
          </FormAlani>
          {hata && <Uyari tur="hata">{hata}</Uyari>}
          {!kilitli && (
            <p className="ipucu">
              Ad soyadınız formlarınıza yazılır. Formu daha önce indirdiyseniz değişiklikten sonra yeniden indirip
              imzalatmanız gerekir.
            </p>
          )}
          {!kilitli && <div><Dugme type="submit" yukleniyor={bekle}>Kaydet</Dugme></div>}
        </form>
        <div aria-live="polite">
          {kaydedildi && eskiyen.length === 0 && <Uyari tur="basari">Bilgileriniz kaydedildi.</Uyari>}
          {kaydedildi && eskiyen.length > 0 && (
            <Uyari tur="dikkat" baslik="Bilgileriniz kaydedildi; formu yeniden indirmeniz gerekiyor">
              <p>
                Bilgiler değişti: {eskiyen.map((t) => ADLAR[t] ?? t).join(" ve ")} formunu yeniden indirip
                imzalatın ve yükleyin. Daha önce yüklediğiniz belge geçersiz oldu, EK-3 onayınız kaldırıldı.
              </p>
              <p><Bag href={ADRESLER.formlar}>Formlara git</Bag></p>
            </Uyari>
          )}
        </div>
      </Kart>

      <Kart baslik="Hesap" aciklama="Bu bilgiler buradan değiştirilemez.">
        <dl className="ozet">
          <div><dt>Öğrenci numarası</dt><dd>{veri.ogrenci_no}</dd></div>
          <div><dt>Okul e-postası</dt><dd className="bolunmez">{veri.okul_eposta}</dd></div>
          <div>
            <dt>Kişisel e-posta</dt>
            <dd className="bolunmez">{veri.kisisel_eposta ?? <span className="soluk">Bağlı değil</span>}</dd>
          </div>
        </dl>
        <p className="ipucu">
          {veri.kisisel_eposta
            ? "Kişisel e-postanızı komisyon değiştirir; değişiklik için komisyona yazın."
            : "Girişte kişisel e-postanızı seçerseniz o adres hesabınıza bağlanır; değişikliği komisyon yapar."}
        </p>
      </Kart>
    </>
  );
}
