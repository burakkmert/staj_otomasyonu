import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { ApiHatasi, ben, cikis, HOCA_ROLLERI, OTURUM_BITTI, type Kullanici } from "./api";
import { isciyiKaydet } from "./cihaz_bildirimi";
import { hocaOgesiAcik, MENU } from "./menu";
import { Cerceve, Kutu, SayfaBasi } from "./ortak";
import { AnaSayfa } from "./sayfalar/AnaSayfa";
import { Belgeler } from "./sayfalar/Belgeler";
import { Formlar } from "./sayfalar/Formlar";
import { BizeUlasin } from "./sayfalar/BizeUlasin";
import { Ek3Onayi } from "./sayfalar/Ek3";
import { Giris, IlkGiris } from "./sayfalar/Giris";
import { YeniSurum } from "./surum";
import { HocaBasvurular } from "./sayfalar/hoca/Basvurular";
import { Inceleme } from "./sayfalar/hoca/Inceleme";
import { HocaSorular } from "./sayfalar/hoca/Sorular";
import { Bildirimler } from "./sayfalar/Bildirimler";
import { Bilgilerim } from "./sayfalar/Bilgilerim";
import { TopluIslem } from "./sayfalar/hoca/TopluIslem";
import { YonetimPaneli } from "./sayfalar/hoca/YonetimPaneli";
import { Portal } from "./sayfalar/Portal";
import { Sonuc } from "./sayfalar/Sonuc";
import { StajSonu } from "./sayfalar/StajSonu";
import { SoruSor } from "./sayfalar/SoruSor";
import { StajSureci } from "./sayfalar/StajSureci";
import { StajGunleri } from "./sayfalar/StajGunleri";
import { SohbetPenceresi } from "./sohbet_penceresi";
import { TostSaglayici } from "./bilesenler/Tost";
import { ADRESLER, git, HERKESE_ACIK, incelemeNo, useAdres } from "./yonlendirme";
import "./tema.css";
import "./stil.css";

const OGRENCI_SAYFALARI: string[] = [ADRESLER.anaSayfa, ADRESLER.gunler, ADRESLER.formlar, ADRESLER.belgeler, ADRESLER.ek3, ADRESLER.sonuc,
  ADRESLER.stajSonu, ADRESLER.bildirimler, ADRESLER.bilgilerim];

const hocaSayfasi = (adres: string) =>
  adres === ADRESLER.hocaBasvurular || incelemeNo(adres) !== null || adres === ADRESLER.topluIslem || adres === ADRESLER.yonetim
  || adres === ADRESLER.hocaSorular || adres === ADRESLER.bildirimler;
const hocaMi = (k: Kullanici) => HOCA_ROLLERI.includes(k.rol);

/** Hoca sayfasını bu rol açabilir mi? Toplu işlem başkan ve büroda, yönetim paneli yalnızca başkanda. */
function hocaAcabilir(k: Kullanici, adres: string): boolean {
  const oge = MENU.find((o) => o.adres === adres && (o.kimin === "hoca" || o.kimin === "baskan"));
  return hocaSayfasi(adres) && (!oge || hocaOgesiAcik(oge, k.rol));
}

/** Kullanıcının açabildiği sayfa mı? Öğrenci hoca sayfalarını, hoca öğrenci sayfalarını açamaz. */
const acabilir = (k: Kullanici, adres: string) =>
  HERKESE_ACIK.includes(adres) || (hocaMi(k) ? hocaAcabilir(k, adres) : OGRENCI_SAYFALARI.includes(adres));
const baslangicSayfasi = (k: Kullanici) => (hocaMi(k) ? ADRESLER.hocaBasvurular : ADRESLER.anaSayfa);

/** Girişten sonra dönülecek adres; yalnızca kullanıcının açabildiği sayfalar kabul edilir. */
function donusAdresi(k: Kullanici): string {
  const sonra = new URLSearchParams(window.location.search).get("sonra");
  return sonra && acabilir(k, sonra) ? sonra : baslangicSayfasi(k);
}

function Uygulama() {
  const adres = useAdres();
  const [kullanici, setKullanici] = useState<Kullanici | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [baglantiHatasi, setBaglantiHatasi] = useState("");
  const [girisUyarisi, setGirisUyarisi] = useState("");

  useEffect(() => {
    ben()
      .then(setKullanici)
      .catch((e) => {
        setKullanici(null);
        if (e instanceof ApiHatasi && e.durum !== 401) setBaglantiHatasi(e.message);
      })
      .finally(() => setYukleniyor(false));
  }, []);

  // Oturum süresi dolunca herhangi bir istek 401 alır; kullanıcı giriş sayfasına döner.
  useEffect(() => {
    const bitti = () => {
      setKullanici(null);
      setGirisUyarisi("Oturumunuz sona erdi. Kaldığınız yerden devam etmek için yeniden giriş yapın.");
    };
    window.addEventListener(OTURUM_BITTI, bitti);
    return () => window.removeEventListener(OTURUM_BITTI, bitti);
  }, []);

  // Adresi kullanıcının durumuna göre düzelt: giriş yoksa giriş sayfası, profil eksikse ilk giriş.
  useEffect(() => {
    if (yukleniyor || baglantiHatasi) return;
    if (HERKESE_ACIK.includes(adres)) return;
    if (!kullanici) {
      if (adres !== ADRESLER.giris) {
        const bilinen = (OGRENCI_SAYFALARI.includes(adres) || hocaSayfasi(adres)) && adres !== ADRESLER.anaSayfa;
        const sonra = bilinen ? `?sonra=${encodeURIComponent(adres)}` : "";
        git(ADRESLER.giris + sonra, true);
      }
    } else if (kullanici.profil_eksik) {
      if (adres !== ADRESLER.ilkGiris) git(ADRESLER.ilkGiris, true);
    } else if (adres === ADRESLER.giris || adres === ADRESLER.ilkGiris || !acabilir(kullanici, adres)) {
      git(adres === ADRESLER.giris ? donusAdresi(kullanici) : baslangicSayfasi(kullanici), true);
    }
  }, [yukleniyor, baglantiHatasi, kullanici, adres]);

  function girdi(k: Kullanici) {
    setGirisUyarisi("");
    setKullanici(k);
  }

  function cikisYap() {
    cikis().finally(() => {
      setKullanici(null);
      git(ADRESLER.giris);
    });
  }

  if (yukleniyor) return null;
  if (baglantiHatasi) {
    return (
      <main id="icerik" className="ortala">
        <div className="kart">
          <Kutu renk="hata" baslik="Sayfa açılamadı">{baglantiHatasi}</Kutu>
          <button type="button" className="dugme" onClick={() => window.location.reload()}>Yeniden dene</button>
        </div>
      </main>
    );
  }
  if (HERKESE_ACIK.includes(adres)) {
    return (
      <Cerceve kullanici={kullanici} cikisYap={cikisYap}>
        {adres === ADRESLER.portal ? <Portal />
          : adres === ADRESLER.stajSureci ? <StajSureci />
          : adres === ADRESLER.soruSor ? <SoruSor kullanici={kullanici} />
          : <BizeUlasin />}
      </Cerceve>
    );
  }
  if (!kullanici) {
    return (
      <Giris girdi={girdi} uyari={girisUyarisi} />
    );
  }
  if (kullanici.profil_eksik) {
    return (
      <Cerceve kullanici={kullanici} cikisYap={cikisYap}>
        <IlkGiris kaydedildi={setKullanici} />
      </Cerceve>
    );
  }

  if (hocaMi(kullanici)) {
    const no = incelemeNo(adres);
    return (
      <Cerceve kullanici={kullanici} cikisYap={cikisYap}>
        {no !== null ? <Inceleme key={no} id={no} />
          : adres === ADRESLER.topluIslem ? <TopluIslem kullanici={kullanici} />
          : adres === ADRESLER.yonetim ? <YonetimPaneli />
          : adres === ADRESLER.hocaSorular ? <HocaSorular />
          : adres === ADRESLER.bildirimler ? <Bildirimler kullanici={kullanici} degisti={setKullanici} />
          : <HocaBasvurular kullanici={kullanici} />}
      </Cerceve>
    );
  }
  if (kullanici.rol !== "ogrenci") {
    return (
      <Cerceve kullanici={kullanici} cikisYap={cikisYap}>
        <SayfaBasi baslik="Bu hesapla açılacak sayfa yok">
          Hesabınızın rolü tanınmadı. Komisyon başkanına başvurun.
        </SayfaBasi>
      </Cerceve>
    );
  }

  let sayfa;
  if (adres === ADRESLER.gunler) sayfa = <StajGunleri />;
  else if (adres === ADRESLER.formlar) sayfa = <Formlar />;
  else if (adres === ADRESLER.belgeler) sayfa = <Belgeler />;
  else if (adres === ADRESLER.ek3) sayfa = <Ek3Onayi />;
  else if (adres === ADRESLER.sonuc) sayfa = <Sonuc />;
  else if (adres === ADRESLER.stajSonu) sayfa = <StajSonu />;
  else if (adres === ADRESLER.bildirimler) sayfa = <Bildirimler kullanici={kullanici} degisti={setKullanici} />;
  else if (adres === ADRESLER.bilgilerim) sayfa = <Bilgilerim degisti={setKullanici} />;
  else sayfa = <AnaSayfa kullanici={kullanici} kullaniciDegisti={setKullanici} />;

  return (
    <Cerceve kullanici={kullanici} cikisYap={cikisYap}>
      {sayfa}
    </Cerceve>
  );
}

createRoot(document.getElementById("kok")!).render(
  <StrictMode>
    <TostSaglayici>
      <Uygulama />
      <SohbetPenceresi />
      <YeniSurum />
    </TostSaglayici>
  </StrictMode>,
);

// Telefonda "ana ekrana ekle" için service worker (public/sw.js); bildirim izni Bildirimler sayfasında istenir.
window.addEventListener("load", () => { void isciyiKaydet(); });
