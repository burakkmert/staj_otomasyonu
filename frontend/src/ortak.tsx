// Bütün sayfalarda kullanılan parçalar: çerçeve (koyu turkuaz sol menü, üst çubuk), sayfa başı,
// durum etiketi ve uyarı kutusu için kısa adlar.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { HOCA_ROLLERI, type Kullanici } from "./api";
import { DurumEtiketi } from "./bilesenler/DurumEtiketi";
import { Iskelet } from "./bilesenler/Iskelet";
import { Logo } from "./bilesenler/Logo";
import { Simge } from "./bilesenler/Simge";
import { Uyari, type UyariTuru } from "./bilesenler/Uyari";
import type { Renk } from "./durum";
import { hocaOgesiAcik, MENU, type MenuOgesi } from "./menu";
import { useTema } from "./tema";
import { ADRESLER, Bag, incelemeNo, useAdres } from "./yonlendirme";

const TELEFON = "(max-width: 900px)";

function MenuListesi({ ogeler, secili, etiket }: { ogeler: MenuOgesi[]; secili: (o: MenuOgesi) => boolean; etiket?: string }) {
  if (ogeler.length === 0) return null;
  return (
    <div className="menu-grup">
      {etiket && <div className="menu-etiket">{etiket}</div>}
      <ul>
        {ogeler.map((o) => (
          <li key={o.adres}>
            <Bag href={o.adres} aria-current={secili(o) ? "page" : undefined}>
              <Simge ad={o.simge} boyut={20} />
              <span>{o.ad}</span>
            </Bag>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Sayfa çerçevesi. kullanici yoksa menünün altında "Giriş yap" görünür. */
export function Cerceve({ kullanici, cikisYap, children }: { kullanici: Kullanici | null; cikisYap: () => void; children: ReactNode }) {
  const adres = useAdres();
  const [tema, temaDegistir] = useTema();
  const [acik, setAcik] = useState(false);
  const menuDugmesi = useRef<HTMLButtonElement>(null);
  const yanMenu = useRef<HTMLElement>(null);

  const ogrenci = kullanici?.rol === "ogrenci" && !kullanici.profil_eksik;
  const hoca = !!kullanici && HOCA_ROLLERI.includes(kullanici.rol);
  const gorunen = MENU.filter((o) => o.hazir);
  const genel = gorunen.filter((o) => o.kimin === "herkes");
  const ogrenciye = ogrenci ? gorunen.filter((o) => o.kimin === "ogrenci") : [];
  const hocaya = hoca
    ? gorunen.filter((o) => hocaOgesiAcik(o, kullanici!.rol))
    : [];
  // Inceleme ekranında (/hoca/basvurular/12) "Başvurular" seçili görünür. Adresin kendi öğesi varsa
  // (ör. /basvurum/formlar) yalnızca o seçili görünür, üstteki "Başvurum" görünmez.
  const tamEslesen = gorunen.some((o) => o.adres === adres);
  const secili = (o: MenuOgesi) => adres === o.adres
    || (!tamEslesen && o.kimin !== "herkes" && adres.startsWith(o.adres + "/"));

  // Sayfa değişince telefondaki menü kapanır.
  useEffect(() => setAcik(false), [adres]);

  // Telefonda menü açılınca ilk bağlantıya geçilir; Esc ile kapanır ve odak ☰ düğmesine döner.
  useEffect(() => {
    if (!acik) return;
    yanMenu.current?.querySelector<HTMLElement>("a, button")?.focus();
    const tus = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setAcik(false);
        menuDugmesi.current?.focus();
      }
    };
    const genislik = window.matchMedia(TELEFON);
    const genisledi = () => { if (!genislik.matches) setAcik(false); };
    document.addEventListener("keydown", tus);
    genislik.addEventListener("change", genisledi);
    return () => {
      document.removeEventListener("keydown", tus);
      genislik.removeEventListener("change", genisledi);
    };
  }, [acik]);

  const koyu = tema === "koyu";
  const suanki = gorunen.find((o) => o.adres === adres);
  const grup = incelemeNo(adres) !== null ? "Komisyon"
    : suanki?.kimin === "ogrenci" || adres === ADRESLER.sonuc ? "Başvuru"
    : suanki && suanki.kimin !== "herkes" ? "Komisyon" : "Staj Yönetim Sistemi";
  const sayfaAdi = incelemeNo(adres) !== null ? "Başvuru incelemesi"
    : adres === ADRESLER.sonuc ? "Sonuç" : adres === ADRESLER.giris ? "Giriş" : adres === ADRESLER.ilkGiris ? "İlk giriş" : suanki?.ad;
  const bas = (kullanici?.ad_soyad ?? kullanici?.eposta ?? "?").trim().charAt(0).toLocaleUpperCase("tr");

  return (
    <>
      <a className="atla" href="#icerik">İçeriğe geç</a>
      <div className="uygulama">
        {acik && <div className="perde" onClick={() => setAcik(false)} />}
        <nav ref={yanMenu} id="yan-menu" className={acik ? "yan acik" : "yan"} aria-label="Ana menü">
          <div className="yan-logo">
            <Logo />
            <div>
              <b>Staj Yönetim Sistemi</b>
              <span>Bilgisayar Mühendisliği</span>
            </div>
          </div>
          <MenuListesi ogeler={genel} secili={secili} etiket="Genel" />
          <MenuListesi ogeler={ogrenciye} secili={secili} etiket="Başvuru" />
          <MenuListesi ogeler={hocaya} secili={secili} etiket="Komisyon" />
          <div className="menu-alt">
            {kullanici ? (
              <>
                {(() => {
                  const ic = (
                    <>
                      <span className="avatar" aria-hidden="true">{bas}</span>
                      <div className="kimlik-yazi">
                        <span className="kimlik-ad">{kullanici.ad_soyad ?? kullanici.eposta}</span>
                        <span>{[kullanici.ogrenci_no, kullanici.rol_metni].filter(Boolean).join(" · ")}</span>
                      </div>
                    </>
                  );
                  // Öğrencinin kişi kartı Bilgilerim sayfasını açar
                  return kullanici.rol === "ogrenci"
                    ? <Bag className="kimlik kimlik-bag" href={ADRESLER.bilgilerim} title="Bilgilerim">{ic}</Bag>
                    : <div className="kimlik">{ic}</div>;
                })()}
                <button type="button" className="cikis-dugme" onClick={cikisYap}>
                  <Simge ad="cikis" boyut={18} />Çıkış yap
                </button>
              </>
            ) : (
              <Bag className="cikis-dugme" href={ADRESLER.giris}><Simge ad="giris" boyut={18} />Giriş yap</Bag>
            )}
          </div>
        </nav>
        <div className="sag-kolon">
          {kullanici?.demo && <div className="demo-serit">Deneme sürümü — örnek hesap</div>}
          <header className="ust">
            <button
              ref={menuDugmesi}
              type="button"
              className="menu-dugme"
              aria-label="Menü"
              aria-expanded={acik}
              aria-controls="yan-menu"
              onClick={() => setAcik(!acik)}
            >
              <Simge ad={acik ? "kapat" : "menu"} boyut={22} />
            </button>
            <div className="marka">
              <Logo />
              <span>Staj Yönetim Sistemi</span>
            </div>
            <div className="ekmek">
              <span>{grup}</span>
              {sayfaAdi && sayfaAdi !== grup && (
                <>
                  <Simge ad="sag" boyut={16} />
                  <b>{sayfaAdi}</b>
                </>
              )}
            </div>
            <button type="button" className="tema-dugme" aria-label="Koyu tema" aria-pressed={koyu} onClick={temaDegistir}
              title={koyu ? "Açık temaya geç" : "Koyu temaya geç"}>
              <Simge ad={koyu ? "gunes" : "ay"} boyut={20} />
            </button>
          </header>
          <main id="icerik" tabIndex={-1}>{children}</main>
        </div>
      </div>
    </>
  );
}

/** Sayfa başlığı; ust küçük üst yazı (ör. "Adım 1 / 7"), sag sağdaki durum ya da düğme. */
export function SayfaBasi({ baslik, children, ust, sag, genis }: {
  baslik: string; children?: ReactNode; ust?: ReactNode; sag?: ReactNode; genis?: boolean;
}) {
  return (
    <div className={genis ? "sayfa-basi genis-bas" : "sayfa-basi"}>
      <div>
        {ust && <span className="ust-yazi">{ust}</span>}
        <h1>{baslik}</h1>
        {children && <p>{children}</p>}
      </div>
      {sag}
    </div>
  );
}

export const Rozet = ({ renk, children }: { renk: Renk; children: ReactNode }) => (
  <DurumEtiketi renk={renk}>{children}</DurumEtiketi>
);

const TUR: Record<Exclude<Renk, "sade">, UyariTuru> = { tamam: "basari", hata: "hata", uyari: "dikkat", bilgi: "bilgi" };

/** Renkli mesaj kutusu. Hata kutusu ekran okuyucuya hemen okunur. */
export function Kutu({ renk, baslik, children, sag }: { renk: Exclude<Renk, "sade">; baslik?: ReactNode; children?: ReactNode; sag?: ReactNode }) {
  return <Uyari tur={TUR[renk]} baslik={baslik} sag={sag}>{children}</Uyari>;
}

export function Yukleniyor() {
  return <Iskelet satir={3} />;
}
