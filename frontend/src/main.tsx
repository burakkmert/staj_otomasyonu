import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { ApiHatasi, ben, cikis, OTURUM_BITTI, type Kullanici } from "./api";
import { Cerceve, Kutu, SayfaBasi } from "./ortak";
import { AnaSayfa } from "./sayfalar/AnaSayfa";
import { Belgeler } from "./sayfalar/Belgeler";
import { BizeUlasin } from "./sayfalar/BizeUlasin";
import { Ek3Onayi } from "./sayfalar/Ek3";
import { Giris, IlkGiris } from "./sayfalar/Giris";
import { Sonuc } from "./sayfalar/Sonuc";
import { StajGunleri } from "./sayfalar/StajGunleri";
import { ADRESLER, git, HERKESE_ACIK, useAdres } from "./yonlendirme";
import "./tema.css";
import "./stil.css";

const OGRENCI_SAYFALARI: string[] = [ADRESLER.anaSayfa, ADRESLER.gunler, ADRESLER.belgeler, ADRESLER.ek3, ADRESLER.sonuc];

/** Girişten sonra dönülecek adres; yalnızca bilinen öğrenci sayfaları kabul edilir. */
function donusAdresi(): string {
  const sonra = new URLSearchParams(window.location.search).get("sonra");
  return sonra && OGRENCI_SAYFALARI.includes(sonra) ? sonra : ADRESLER.anaSayfa;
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
      setGirisUyarisi("Oturumun sona erdi. Kaldığın yerden devam etmek için yeniden giriş yap.");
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
        const sonra = OGRENCI_SAYFALARI.includes(adres) && adres !== ADRESLER.anaSayfa ? `?sonra=${encodeURIComponent(adres)}` : "";
        git(ADRESLER.giris + sonra, true);
      }
    } else if (kullanici.profil_eksik) {
      if (adres !== ADRESLER.ilkGiris) git(ADRESLER.ilkGiris, true);
    } else if (adres === ADRESLER.giris || adres === ADRESLER.ilkGiris || !OGRENCI_SAYFALARI.includes(adres)) {
      git(adres === ADRESLER.giris ? donusAdresi() : ADRESLER.anaSayfa, true);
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
        <BizeUlasin />
      </Cerceve>
    );
  }
  if (!kullanici) {
    return (
      <Cerceve kullanici={null} cikisYap={cikisYap}>
        <Giris girdi={girdi} uyari={girisUyarisi} />
      </Cerceve>
    );
  }
  if (kullanici.profil_eksik) {
    return (
      <Cerceve kullanici={kullanici} cikisYap={cikisYap}>
        <IlkGiris kaydedildi={setKullanici} />
      </Cerceve>
    );
  }

  if (kullanici.rol !== "ogrenci") {
    return (
      <Cerceve kullanici={kullanici} cikisYap={cikisYap}>
        <SayfaBasi baslik="Bu sayfalar öğrenciler içindir">
          Hesabın öğrenci hesabı olmadığı için başvuru ekranlarını açamazsın.
        </SayfaBasi>
      </Cerceve>
    );
  }

  let sayfa;
  if (adres === ADRESLER.gunler) sayfa = <StajGunleri />;
  else if (adres === ADRESLER.belgeler) sayfa = <Belgeler />;
  else if (adres === ADRESLER.ek3) sayfa = <Ek3Onayi />;
  else if (adres === ADRESLER.sonuc) sayfa = <Sonuc />;
  else sayfa = <AnaSayfa kullanici={kullanici} kullaniciDegisti={setKullanici} />;

  return (
    <Cerceve kullanici={kullanici} cikisYap={cikisYap}>
      {sayfa}
    </Cerceve>
  );
}

createRoot(document.getElementById("kok")!).render(
  <StrictMode>
    <Uygulama />
  </StrictMode>,
);
