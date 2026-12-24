// Yönetim paneli: kişisel e-postayla öğrenci girişi. Ayar açılıp kapanır (.env'de kapalıysa panelden açılamaz);
// başkan bir öğrencinin numarasını yazıp hesaba bağlı kişisel e-postayı görür ve sıfırlayabilir.
import { useEffect, useState, type FormEvent } from "react";
import {
  kisiselEpostaSifirla, ogrenciGirisi, ogrenciGirisiDegistir, ogrenciHesabi,
  type OgrenciGirisi as Durum, type OgrenciHesabi,
} from "../../api";
import { Dugme } from "../../bilesenler/Dugme";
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
      setHesap(await ogrenciHesabi(numara.trim()));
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
      setHesap(await kisiselEpostaSifirla(hesap.ogrenci_no));
      setBilgi("Kişisel e-posta kaldırıldı. Öğrenci okul e-postasıyla ya da yeni bir kişisel adresle girebilir.");
    } catch (e) {
      setHata((e as Error).message);
    }
  }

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
      <OnayPenceresi acik={onay} baslik="Kişisel e-posta sıfırlansın mı?" onayYazisi="Sıfırla" tehlikeli
        onOnay={() => void sifirla()} onVazgec={() => setOnay(false)}>
        <p>{hesap?.kisisel_eposta} bu hesaptan kaldırılır. Öğrenci okul e-postasıyla ya da yeni bir kişisel adresle girer.</p>
      </OnayPenceresi>
    </Kart>
  );
}
