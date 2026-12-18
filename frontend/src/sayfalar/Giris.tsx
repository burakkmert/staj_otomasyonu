// Giriş (e-postaya gelen kodla) ve ilk girişte profil doldurma ekranları.
import { useState, type FormEvent, type ReactNode } from "react";
import { ApiHatasi, ben, kodGir, kodIste, profilDoldur, type Kullanici } from "../api";
import { ORNEK_EPOSTA } from "../bilgiler";
import { Kutu } from "../ortak";

const mesajOf = (e: unknown) => (e instanceof ApiHatasi || e instanceof Error ? e.message : "Bir hata oluştu.");

function OrtadaKart({ children }: { children: ReactNode }) {
  return (
    <div className="ortala">
      {children}
    </div>
  );
}

export function Giris({ girdi, uyari }: { girdi: (k: Kullanici) => void; uyari?: string }) {
  // Yalnızca görünüşü değiştirir; rolü sunucu e-postadan belirler, bu seçim API'ye gitmez.
  const [rol, setRol] = useState<"ogrenci" | "ogretmen">("ogrenci");
  const [eposta, setEposta] = useState("");
  const [kod, setKod] = useState("");
  const [asama, setAsama] = useState<"eposta" | "kod">("eposta");
  const [mesaj, setMesaj] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);

  async function gonder(e: FormEvent) {
    e.preventDefault();
    setHata("");
    setBekle(true);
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
      setHata(mesajOf(err));
    } finally {
      setBekle(false);
    }
  }

  return (
    <OrtadaKart>
      <form className="kart" onSubmit={gonder}>
        <div className="sayfa-basi">
          <h1>Staj Başvurusu</h1>
          <p className="ipucu">Bilgisayar Mühendisliği · Okul e-postanla giriş yap, sana bir kod gönderelim.</p>
        </div>
        {uyari && asama === "eposta" && <Kutu renk="uyari">{uyari}</Kutu>}
        <fieldset className="rol-secim" data-secim={rol} disabled={asama === "kod"}>
          <legend className="gorunmez">Giriş türü</legend>
          <span className="gosterge" aria-hidden="true" />
          <label>
            <input type="radio" name="rol" value="ogrenci" checked={rol === "ogrenci"} onChange={() => setRol("ogrenci")} />
            Öğrenci
          </label>
          <label>
            <input type="radio" name="rol" value="ogretmen" checked={rol === "ogretmen"} onChange={() => setRol("ogretmen")} />
            Öğretmen
          </label>
        </fieldset>
        <label>
          {rol === "ogrenci" ? "Öğrenci e-postası" : "Öğretmen e-postası"}
          <input
            type="email"
            placeholder={ORNEK_EPOSTA[rol]}
            value={eposta}
            onChange={(e) => setEposta(e.target.value)}
            disabled={asama === "kod"}
            autoComplete="email"
            required
            autoFocus
          />
        </label>
        {asama === "kod" && (
          <>
            <Kutu renk="bilgi">{mesaj}</Kutu>
            <label>
              6 haneli kod
              <input
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                maxLength={6}
                value={kod}
                onChange={(e) => setKod(e.target.value.replace(/\D/g, ""))}
                required
                autoFocus
              />
            </label>
          </>
        )}
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        <button type="submit" className="dugme" disabled={bekle}>
          {asama === "eposta" ? "Kod gönder" : "Giriş yap"}
        </button>
        {asama === "kod" && (
          <button
            type="button"
            className="ikincil"
            onClick={() => { setAsama("eposta"); setKod(""); setMesaj(""); setHata(""); }}
          >
            E-postayı değiştir
          </button>
        )}
      </form>
    </OrtadaKart>
  );
}

export function IlkGiris({ kaydedildi }: { kaydedildi: (k: Kullanici) => void }) {
  const [adSoyad, setAdSoyad] = useState("");
  const [ogrenciNo, setOgrenciNo] = useState("");
  const [telefon, setTelefon] = useState("");
  const [whatsapp, setWhatsapp] = useState(false);
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);

  async function gonder(e: FormEvent) {
    e.preventDefault();
    setHata("");
    setBekle(true);
    try {
      kaydedildi(await profilDoldur({ ad_soyad: adSoyad, ogrenci_no: ogrenciNo, telefon, whatsapp_izni: whatsapp }));
    } catch (err) {
      setHata(mesajOf(err));
    } finally {
      setBekle(false);
    }
  }

  return (
    <OrtadaKart>
      <form className="kart" onSubmit={gonder}>
        <div className="sayfa-basi">
          <h1>İlk giriş</h1>
          <p className="ipucu">
            Başvurularında kullanılacak bilgilerini gir. Ad soyad ve öğrenci numarası sonradan değiştirilemez.
          </p>
        </div>
        <label>
          Ad soyad
          <input type="text" value={adSoyad} onChange={(e) => setAdSoyad(e.target.value)} autoComplete="name" required autoFocus />
        </label>
        <label>
          Öğrenci numarası
          <input type="text" inputMode="numeric" value={ogrenciNo} onChange={(e) => setOgrenciNo(e.target.value)} required />
        </label>
        <label>
          Cep telefonu
          <input type="tel" value={telefon} onChange={(e) => setTelefon(e.target.value)} autoComplete="tel" required />
          <span className="ipucu">Örnek: 0555 000 00 00</span>
        </label>
        <label className="onay-kutusu">
          <input type="checkbox" checked={whatsapp} onChange={(e) => setWhatsapp(e.target.checked)} />
          <span>
            Bildirimler WhatsApp'tan gelsin
            <small>Eksik ve hatırlatma mesajları bu numaraya gider. İşaretlemezsen e-postana gider.</small>
          </span>
        </label>
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        <button type="submit" className="dugme" disabled={bekle}>Kaydet ve devam et</button>
      </form>
    </OrtadaKart>
  );
}
