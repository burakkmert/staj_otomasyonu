import { StrictMode, useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { ben, cikis, kodGir, kodIste, type Kullanici } from "./api";
import "./stil.css";

const ROL_ADI: Record<string, string> = {
  ogrenci: "Öğrenci",
  baskan: "Komisyon başkanı",
  danisman: "Danışman",
  buro: "Staj bürosu",
};

function Giris({ girdi }: { girdi: (k: Kullanici) => void }) {
  const [eposta, setEposta] = useState("");
  const [kod, setKod] = useState("");
  const [asama, setAsama] = useState<"eposta" | "kod">("eposta");
  const [mesaj, setMesaj] = useState("");
  const [hata, setHata] = useState("");

  async function gonder(e: FormEvent) {
    e.preventDefault();
    setHata("");
    try {
      if (asama === "eposta") {
        const c = await kodIste(eposta);
        setMesaj(c.mesaj);
        setAsama("kod");
      } else {
        await kodGir(eposta, kod);
        girdi(await ben());
      }
    } catch (err) {
      setHata((err as Error).message);
    }
  }

  return (
    <form className="kart" onSubmit={gonder}>
      <h1>Staj Otomasyonu</h1>
      <label>
        Okul e-postası
        <input
          type="email"
          value={eposta}
          onChange={(e) => setEposta(e.target.value)}
          disabled={asama === "kod"}
          required
          autoFocus
        />
      </label>
      {asama === "kod" && (
        <>
          <p className="bilgi">{mesaj}</p>
          <label>
            6 haneli kod
            <input
              inputMode="numeric"
              pattern="[0-9]{6}"
              maxLength={6}
              value={kod}
              onChange={(e) => setKod(e.target.value)}
              required
              autoFocus
            />
          </label>
        </>
      )}
      {hata && <p className="hata">{hata}</p>}
      <button type="submit">{asama === "eposta" ? "Kod gönder" : "Giriş yap"}</button>
      {asama === "kod" && (
        <button type="button" className="ikincil" onClick={() => { setAsama("eposta"); setKod(""); setMesaj(""); }}>
          E-postayı değiştir
        </button>
      )}
    </form>
  );
}

function Uygulama() {
  const [kullanici, setKullanici] = useState<Kullanici | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);

  useEffect(() => {
    ben().then(setKullanici).catch(() => setKullanici(null)).finally(() => setYukleniyor(false));
  }, []);

  if (yukleniyor) return null;
  if (!kullanici) return <Giris girdi={setKullanici} />;

  return (
    <div className="kart">
      <h1>Hoş geldiniz</h1>
      <p>{kullanici.ad_soyad}</p>
      <p className="bilgi">{kullanici.eposta} · {ROL_ADI[kullanici.rol] ?? kullanici.rol}</p>
      <button onClick={() => cikis().finally(() => setKullanici(null))}>Çıkış</button>
    </div>
  );
}

createRoot(document.getElementById("kok")!).render(
  <StrictMode>
    <Uygulama />
  </StrictMode>,
);
