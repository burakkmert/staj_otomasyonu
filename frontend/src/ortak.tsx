// Bütün sayfalarda kullanılan parçalar: çerçeve (üst çubuk, sol menü), rozet, mesaj kutusu.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { HOCA_ROLLERI, type Kullanici } from "./api";
import type { Renk } from "./durum";
import { hocaOgesiAcik, MENU, type MenuOgesi } from "./menu";
import { useTema } from "./tema";
import { ADRESLER, Bag, useAdres } from "./yonlendirme";

const TELEFON = "(max-width: 900px)";

function MenuListesi({ ogeler, secili, etiket }: { ogeler: MenuOgesi[]; secili: (o: MenuOgesi) => boolean; etiket?: string }) {
  if (ogeler.length === 0) return null;
  return (
    <div className="menu-grup">
      {etiket && <div className="menu-etiket">{etiket}</div>}
      <ul>
        {ogeler.map((o) => (
          <li key={o.adres}>
            <Bag href={o.adres} aria-current={secili(o) ? "page" : undefined}>{o.ad}</Bag>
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

  return (
    <>
      <a className="atla" href="#icerik">İçeriğe geç</a>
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
          <span aria-hidden="true">{acik ? "✕" : "☰"}</span>
        </button>
        <div className="marka">
          <b>Staj Portalı</b>
          <span aria-hidden="true"> · </span>
          <span>Bilgisayar Mühendisliği</span>
        </div>
        <button type="button" className="tema-dugme" aria-pressed={koyu} onClick={temaDegistir}>
          <span aria-hidden="true">{koyu ? "☾" : "☀"}</span>
          <span className="tema-yazi">Koyu tema</span>
        </button>
      </header>
      <div className="sayfa-govde">
        {acik && <div className="perde" onClick={() => setAcik(false)} />}
        <nav ref={yanMenu} id="yan-menu" className={acik ? "yan acik" : "yan"} aria-label="Ana menü">
          <MenuListesi ogeler={genel} secili={secili} />
          <MenuListesi ogeler={ogrenciye} secili={secili} etiket="Başvuru" />
          <MenuListesi ogeler={hocaya} secili={secili} etiket="Komisyon" />
          <div className="menu-alt">
            {kullanici ? (
              <>
                <div className="kimlik">
                  <span className="logo-yeri" aria-hidden="true">BAÜN</span>
                  <div className="kimlik-yazi">
                    <span className="kimlik-ad">{kullanici.ad_soyad ?? kullanici.eposta}</span>
                    {kullanici.ogrenci_no && <span className="soluk">{kullanici.ogrenci_no}</span>}
                    <span className="soluk">{kullanici.rol_metni}</span>
                  </div>
                </div>
                <button type="button" className="ikincil kucuk" onClick={cikisYap}>Çıkış yap</button>
              </>
            ) : (
              <Bag className="dugme kucuk" href={ADRESLER.giris}>Giriş yap</Bag>
            )}
          </div>
        </nav>
        <main id="icerik" tabIndex={-1}>{children}</main>
      </div>
    </>
  );
}

export function SayfaBasi({ baslik, children }: { baslik: string; children?: ReactNode }) {
  return (
    <div className="sayfa-basi">
      <h1>{baslik}</h1>
      {children && <p>{children}</p>}
    </div>
  );
}

export const Rozet = ({ renk, children }: { renk: Renk; children: ReactNode }) => (
  <span className={`rozet ${renk}`}>{children}</span>
);

/** Renkli mesaj kutusu. Hata kutusu ekran okuyucuya hemen okunur. */
export function Kutu({ renk, baslik, children, sag }: { renk: Exclude<Renk, "sade">; baslik?: ReactNode; children?: ReactNode; sag?: ReactNode }) {
  return (
    <div className={`kutu ${renk}`} role={renk === "hata" ? "alert" : "status"}>
      <div className="govde">
        {baslik && <div className="baslik">{baslik}</div>}
        {children}
      </div>
      {sag}
    </div>
  );
}

export function Yukleniyor() {
  return <p className="soluk" role="status">Yükleniyor…</p>;
}
