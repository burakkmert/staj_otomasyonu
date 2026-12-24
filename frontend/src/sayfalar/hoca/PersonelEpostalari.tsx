// Yönetim paneli: personelin (komisyon, danışman, büro) kişisel e-postası. Okulun e-posta sunucusu otomatik
// postaları geri çevirebildiği için personel kurum adresinin yanında kişisel bir adresle de girebilir; kod giriş
// ekranına yazılan adrese gider. Başkan adresi ekler, değiştirir ya da kaldırır (onay penceresiyle; işlem kaydına
// yazılır). Hesap açmak sunucuda komutladır (./sunucu/staj.sh hesap).
import { useEffect, useState, type FormEvent } from "react";
import { personelKisiselEposta, personelListesi, type PersonelHesabi } from "../../api";
import { Dugme } from "../../bilesenler/Dugme";
import { FormAlani } from "../../bilesenler/FormAlani";
import { Kart } from "../../bilesenler/Kart";
import { OnayPenceresi } from "../../bilesenler/OnayPenceresi";
import { Uyari } from "../../bilesenler/Uyari";

const ROL_ADI: Record<PersonelHesabi["rol"], string> = {
  baskan: "Komisyon başkanı", uye: "Komisyon üyesi", danisman: "Danışman", buro: "Staj bürosu",
};

export function PersonelEpostalari() {
  const [liste, setListe] = useState<PersonelHesabi[] | null>(null);
  const [duzenlenen, setDuzenlenen] = useState<PersonelHesabi | null>(null);
  const [adres, setAdres] = useState("");
  // Onay penceresinde gösterilecek değişiklik: yeni adres ("" kaldırır)
  const [onay, setOnay] = useState<{ hesap: PersonelHesabi; yeni: string } | null>(null);
  const [hata, setHata] = useState("");
  const [alanHatasi, setAlanHatasi] = useState("");
  const [bilgi, setBilgi] = useState("");

  useEffect(() => {
    personelListesi().then(setListe).catch((e: Error) => setHata(e.message));
  }, []);

  function duzenle(h: PersonelHesabi) {
    setDuzenlenen(h);
    setAdres(h.kisisel_eposta ?? "");
    setAlanHatasi("");
    setBilgi("");
    setHata("");
  }

  function kaydetIste(e: FormEvent) {
    e.preventDefault();
    if (!duzenlenen) return;
    setOnay({ hesap: duzenlenen, yeni: adres.trim().toLowerCase() });
  }

  async function uygula() {
    if (!onay) return;
    const { hesap, yeni } = onay;
    setOnay(null);
    setHata("");
    try {
      const guncel = await personelKisiselEposta(hesap.id, yeni);
      setListe((l) => l?.map((h) => (h.id === guncel.id ? guncel : h)) ?? null);
      setDuzenlenen(null);
      setBilgi(guncel.kisisel_eposta
        ? `${guncel.ad_soyad ?? guncel.eposta} artık ${guncel.kisisel_eposta} adresiyle de girebilir.`
        : `${guncel.ad_soyad ?? guncel.eposta} için kişisel e-posta kaldırıldı.`);
    } catch (err) {
      if (duzenlenen?.id === hesap.id) setAlanHatasi((err as Error).message);
      else setHata((err as Error).message);
    }
  }

  const degisti = duzenlenen && adres.trim().toLowerCase() !== (duzenlenen.kisisel_eposta ?? "");

  return (
    <Kart baslik="Personel e-postaları"
      aciklama="Okulun e-posta sunucusu giriş kodlarını geri çevirebiliyor. Kişisel e-posta eklenen personel giriş ekranına bu adresi de yazabilir; kod yazılan adrese gider.">
      <div aria-live="polite">
        {hata && <Uyari tur="hata">{hata}</Uyari>}
        {bilgi && <Uyari tur="basari">{bilgi}</Uyari>}
      </div>
      {liste && liste.length === 0 && <p className="soluk">Personel hesabı yok.</p>}
      {liste && liste.length > 0 && (
        <ul className="personel-listesi">
          {liste.map((h) => (
            <li key={h.id} aria-label={h.ad_soyad ?? h.eposta}>
              <div className="personel-bilgi">
                <span className="personel-ad">{h.ad_soyad ?? "Adı girilmedi"}</span>
                <span className="soluk">{ROL_ADI[h.rol]}</span>
                <span className="bolunmez">Kurum: {h.eposta}</span>
                <span className="bolunmez">
                  Kişisel: {h.kisisel_eposta ?? <span className="soluk">Eklenmedi</span>}
                </span>
              </div>
              {duzenlenen?.id === h.id ? (
                <form className="dikey personel-duzenle" onSubmit={kaydetIste} noValidate
                  aria-label={`${h.ad_soyad ?? h.eposta} kişisel e-postası`}>
                  <FormAlani etiket="Kişisel e-posta" hata={alanHatasi}
                    yardim="Boş bırakıp kaydederseniz kişisel e-posta kaldırılır.">
                    {(b) => (
                      <input {...b} type="email" value={adres} autoFocus placeholder="ad.soyad@gmail.com"
                        onChange={(e) => { setAdres(e.target.value); setAlanHatasi(""); }} />
                    )}
                  </FormAlani>
                  <div className="personel-dugmeleri">
                    <Dugme type="submit" tur="ikincil" boyut="kucuk" disabled={!degisti}>Kaydet</Dugme>
                    <Dugme tur="sessiz" boyut="kucuk" onClick={() => setDuzenlenen(null)}>Vazgeç</Dugme>
                  </div>
                </form>
              ) : (
                <Dugme tur="ikincil" boyut="kucuk" onClick={() => duzenle(h)}
                  aria-label={`${h.ad_soyad ?? h.eposta} kişisel e-postasını değiştir`}>
                  {h.kisisel_eposta ? "Değiştir" : "Kişisel e-posta ekle"}
                </Dugme>
              )}
            </li>
          ))}
        </ul>
      )}
      <OnayPenceresi acik={onay !== null} tehlikeli={onay?.yeni === ""}
        baslik={onay?.yeni === "" ? "Kişisel e-posta kaldırılsın mı?" : "Kişisel e-posta kaydedilsin mi?"}
        onayYazisi={onay?.yeni === "" ? "Kaldır" : "Kaydet"}
        onOnay={() => void uygula()} onVazgec={() => setOnay(null)}>
        {onay && (
          <p>
            {onay.hesap.ad_soyad ?? onay.hesap.eposta}: {onay.hesap.kisisel_eposta ?? "kişisel e-posta yok"} →{" "}
            {onay.yeni || "kaldırılır"}
          </p>
        )}
        <p>Eski adrese gönderilmiş, kullanılmamış giriş kodları geçersiz olur. Değişiklik işlem kaydına yazılır.</p>
      </OnayPenceresi>
    </Kart>
  );
}
