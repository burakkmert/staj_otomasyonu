// Bütün öğrenci sayfalarında kullanılan parçalar: üst çubuk, rozet, mesaj kutusu.
import type { ReactNode } from "react";
import type { Kullanici } from "./api";
import type { Renk } from "./durum";
import { ADRESLER, Bag, useAdres } from "./yonlendirme";

export function Cerceve({ kullanici, cikisYap, children }: { kullanici: Kullanici; cikisYap: () => void; children: ReactNode }) {
  const adres = useAdres();
  const ogrenci = kullanici.rol === "ogrenci";
  return (
    <>
      <a className="atla" href="#icerik">İçeriğe geç</a>
      <header className="ust">
        <div className="ust-ic">
          <Bag className="marka" href={ADRESLER.anaSayfa}>
            <b>Staj Başvurusu</b>
            <span>Bilgisayar Mühendisliği</span>
          </Bag>
          <nav aria-label="Ana menü">
            {ogrenci && (
              <Bag href={ADRESLER.anaSayfa} aria-current={adres === ADRESLER.anaSayfa ? "page" : undefined}>
                Başvurum
              </Bag>
            )}
            <span className="ad">{kullanici.ad_soyad ?? kullanici.eposta}</span>
            <button type="button" className="baglanti" onClick={cikisYap}>Çıkış</button>
          </nav>
        </div>
      </header>
      <main id="icerik" tabIndex={-1}>{children}</main>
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
