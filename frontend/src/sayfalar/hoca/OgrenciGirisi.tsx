// Yönetim paneli: kişisel e-postayla öğrenci girişi. Ayar açılıp kapanır (.env'de kapalıysa panelden açılamaz);
// başkan bir öğrencinin numarasını yazıp hesaba bağlı kişisel e-postayı görür ve sıfırlayabilir. Başkan aynı yerden
// öğrencinin ad soyadını ve telefonunu her zaman düzeltir (onay penceresiyle; işlem kaydına yazılır).
import { useEffect, useState, type FormEvent } from "react";
import {
  ApiHatasi, kisiselEpostaSifirla, ogrenciBilgileriniDuzelt, ogrenciGirisi, ogrenciGirisiDegistir, ogrenciHesabi,
  type OgrenciGirisi as Durum, type OgrenciHesabi,
} from "../../api";
import { Dugme } from "../../bilesenler/Dugme";
import { FormAlani } from "../../bilesenler/FormAlani";
import { Kart } from "../../bilesenler/Kart";
import { OnayPenceresi } from "../../bilesenler/OnayPenceresi";
import { Uyari } from "../../bilesenler/Uyari";
import { Rozet } from "../../ortak";

export function OgrenciGirisi() {
  const [durum, setDurum] = useState<Durum | null>(null);
  const [numara, setNumara] = useState("");
  const [hesap, setHesap] = useState<OgrenciHesabi | null>(null);
  const [hata, setHata] = useState("");
  const [bilgi, setBilgi] = useState("");
  const [bekle, setBekle] = useState(false);
  const [onay, setOnay] = useState(false);
  // Ad soyad ve telefon düzeltme
  const [ad, setAd] = useState("");
  const [telefon, setTelefon] = useState("");
  const [alanHatasi, setAlanHatasi] = useState<Record<string, string>>({});
  const [duzeltOnay, setDuzeltOnay] = useState(false);

  function hesapGeldi(h: OgrenciHesabi) {
    setHesap(h);
    setAd(h.ad_soyad ?? "");
    setTelefon(h.telefon ?? "");
    setAlanHatasi({});
  }

  useEffect(() => {
    ogrenciGirisi().then(setDurum).catch((e: Error) => setHata(e.message));
  }, []);

  async function degistir(acik: boolean) {
    setHata("");
    try {
      setDurum(await ogrenciGirisiDegistir(acik));
    } catch (e) {
      setHata((e as Error).message);
    }
  }

  async function bul(e: FormEvent) {
    e.preventDefault();
    setHata("");
    setBilgi("");
    setHesap(null);
    setBekle(true);
    try {
      hesapGeldi(await ogrenciHesabi(numara.trim()));
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  async function sifirla() {
    if (!hesap?.ogrenci_no) return;
    setOnay(false);
    setHata("");
    try {
      hesapGeldi(await kisiselEpostaSifirla(hesap.ogrenci_no));
      setBilgi("Kişisel e-posta kaldırıldı. Öğrenci okul e-postasıyla ya da yeni bir kişisel adresle girebilir.");
    } catch (e) {
      setHata((e as Error).message);
    }
  }

  function duzeltIste(e: FormEvent) {
    e.preventDefault();
    setBilgi("");
    setHata("");
    setDuzeltOnay(true);
  }

  async function duzelt() {
    if (!hesap?.ogrenci_no) return;
    setDuzeltOnay(false);
    setAlanHatasi({});
    try {
      const c = await ogrenciBilgileriniDuzelt(hesap.ogrenci_no, ad, telefon);
      hesapGeldi(c);
      setBilgi(c.eskiyen_formlar.length
        ? `Bilgiler düzeltildi. Öğrencinin ${c.eskiyen_formlar.join(" ve ")} formunu yeniden indirip imzalatması gerekiyor.`
        : "Bilgiler düzeltildi.");
    } catch (err) {
      const alanlar = err instanceof ApiHatasi ? err.ayrinti?.alanlar : undefined;
      if (alanlar && typeof alanlar === "object") setAlanHatasi(alanlar as Record<string, string>);
      else setHata((err as Error).message);
    }
  }

  const degisiklik = hesap && (ad.trim() !== (hesap.ad_soyad ?? "") || telefon.trim() !== (hesap.telefon ?? ""));

  return (
    <Kart baslik="Öğrenci girişi"
      aciklama="Okulun e-posta filtresi giriş kodlarını bazı öğrencilerde tutuyor. Açıkken öğrenci kodu kişisel e-postasına da isteyebilir; okul e-postası varsayılandır.">
      {durum && (
        <label className="anahtar-satiri">
          <span>
            <span className="anahtar-ad">Kişisel e-postayla öğrenci girişi</span>
            <span className="soluk anahtar-aciklama">
              {durum.sunucuda_acik
                ? "Kapalıyken öğrenci yalnızca okul e-postasıyla girer."
                : "Sunucuda kapalı (.env: KISISEL_EPOSTA_GIRISI=0); panelden açılamaz."}
            </span>
          </span>
          <input type="checkbox" role="switch" className="anahtar" checked={durum.acik}
            disabled={!durum.sunucuda_acik} onChange={(e) => void degistir(e.target.checked)} />
        </label>
      )}
      <form className="satir-form ogrenci-ara" onSubmit={bul} aria-label="Öğrenci hesabı ara">
        <label>
          Öğrenci numarası
          <input type="text" inputMode="numeric" maxLength={12} value={numara}
            onChange={(e) => setNumara(e.target.value.replace(/\D/g, ""))} required />
        </label>
        <Dugme type="submit" tur="ikincil" yukleniyor={bekle}>Hesabı göster</Dugme>
      </form>
      <div aria-live="polite">
        {hata && <Uyari tur="hata">{hata}</Uyari>}
        {bilgi && <Uyari tur="basari">{bilgi}</Uyari>}
        {hesap && (
          <dl className="ogrenci-hesabi">
            <dt>Öğrenci</dt><dd>{hesap.ad_soyad ?? "Adı girilmedi"} · {hesap.ogrenci_no}</dd>
            <dt>Cep telefonu</dt><dd>{hesap.telefon ?? <span className="soluk">Girilmedi</span>}</dd>
            <dt>Okul e-postası</dt>
            <dd>
              {hesap.okul_eposta}{" "}
              {hesap.okul_dogrulandi ? <Rozet renk="tamam">Doğrulandı</Rozet> : <Rozet renk="sade">Doğrulanmadı</Rozet>}
            </dd>
            <dt>Kişisel e-posta</dt>
            <dd>
              {hesap.kisisel_eposta ?? <span className="soluk">Bağlı değil</span>}
              {hesap.kisisel_eposta && (
                <> <Dugme tur="ikincil" boyut="kucuk" onClick={() => setOnay(true)}>Kişisel e-postayı sıfırla</Dugme></>
              )}
            </dd>
          </dl>
        )}
      </div>
      {hesap && (
        <form className="dikey ogrenci-duzelt" onSubmit={duzeltIste} aria-label="Ad soyad ve telefonu düzelt" noValidate>
          <h3>Ad soyad ve telefonu düzelt</h3>
          <FormAlani etiket="Ad soyad" hata={alanHatasi.ad_soyad}>
            {(b) => <input {...b} type="text" value={ad} onChange={(e) => setAd(e.target.value)} required />}
          </FormAlani>
          <FormAlani etiket="Cep telefonu" hata={alanHatasi.telefon}>
            {(b) => <input {...b} type="tel" value={telefon} onChange={(e) => setTelefon(e.target.value)} required />}
          </FormAlani>
          <p className="ipucu">
            Ad soyad formlara yazılır: öğrenci formunu indirdiyse yeniden indirip imzalatması gerekir. Komisyona
            gönderilmiş başvuru geri gönderilmez.
          </p>
          <div><Dugme type="submit" tur="ikincil" disabled={!degisiklik}>Düzelt</Dugme></div>
        </form>
      )}
      <OnayPenceresi acik={duzeltOnay} baslik="Öğrencinin bilgileri düzeltilsin mi?" onayYazisi="Düzelt"
        onOnay={() => void duzelt()} onVazgec={() => setDuzeltOnay(false)}>
        {hesap && (
          <ul>
            {ad.trim() !== (hesap.ad_soyad ?? "") && <li>Ad soyad: {hesap.ad_soyad ?? "boş"} → {ad.trim()}</li>}
            {telefon.trim() !== (hesap.telefon ?? "") && <li>Cep telefonu: {hesap.telefon ?? "boş"} → {telefon.trim()}</li>}
          </ul>
        )}
        <p>Değişiklik işlem kaydına yazılır.</p>
      </OnayPenceresi>
      <OnayPenceresi acik={onay} baslik="Kişisel e-posta sıfırlansın mı?" onayYazisi="Sıfırla" tehlikeli
        onOnay={() => void sifirla()} onVazgec={() => setOnay(false)}>
        <p>{hesap?.kisisel_eposta} bu hesaptan kaldırılır. Öğrenci okul e-postasıyla ya da yeni bir kişisel adresle girer.</p>
      </OnayPenceresi>
    </Kart>
  );
}
