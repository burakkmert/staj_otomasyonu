// Giriş (öğrenci numarası ya da e-posta ile gelen kodla, isteğe bağlı Microsoft okul hesabıyla) ve
// ilk girişte profil doldurma ekranları.
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ApiHatasi, ben, girisSecenekleri, kodGir, kodIste, profilDoldur, type Kullanici } from "../api";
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

/** Kod gönderildikten sonraki sakin bilgi kutusu: adres, nereye bakılacağı, geçerlilik süresi. */
function KodBilgisi({ adres, dakika }: { adres: string; dakika: number }) {
  return (
    <div className="kod-bilgi" role="status" aria-live="polite">
      <p className="kod-bilgi-baslik">Kodu <span className="bolunmez">{adres}</span> adresine gönderdik.</p>
      <p>
        Kod birkaç dakika içinde gelir. Gelen kutunda yoksa Gereksiz (Junk) klasörüne bak; Outlook'ta ve
        Teams'teki Outlook'ta da görünür.
      </p>
      <p className="ipucu">Kod {dakika} dakika geçerli.</p>
    </div>
  );
}

const sureYazisi = (sn: number) => `${Math.floor(sn / 60)}:${String(sn % 60).padStart(2, "0")}`;

const MICROSOFT_HATALARI: Record<string, string> = {
  microsoft_iptal: "Microsoft girişi tamamlanmadı.",
  microsoft_durum: "Microsoft girişinin süresi doldu. Yeniden dene.",
  microsoft_dogrulama: "Microsoft hesabın doğrulanamadı. Yeniden dene ya da kodla giriş yap.",
  microsoft_alan_adi: "Okul hesabınla giriş yap.",
  microsoft_kayitsiz: "Bu hesap sistemde kayıtlı değil. Komisyon başkanına başvur.",
};

export function Giris({ girdi, uyari }: { girdi: (k: Kullanici) => void; uyari?: string }) {
  // Öğrenci numarasıyla, öğretmen (komisyon, danışman, büro) e-postayla girer. Rolü sunucu belirler.
  const [rol, setRol] = useState<"ogrenci" | "ogretmen">("ogrenci");
  const [kimlik, setKimlik] = useState("");
  const [kod, setKod] = useState("");
  const [asama, setAsama] = useState<"kimlik" | "kod">("kimlik");
  const [bilgi, setBilgi] = useState<{ adres: string; dakika: number } | null>(null);
  const [kalan, setKalan] = useState(0);
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const [microsoft, setMicrosoft] = useState(false);
  const msHatasi = new URLSearchParams(window.location.search).get("hata");

  useEffect(() => {
    girisSecenekleri().then((s) => setMicrosoft(s.microsoft)).catch(() => setMicrosoft(false));
  }, []);

  // "Tekrar gönder (0:45)" geri sayımı
  useEffect(() => {
    if (kalan <= 0) return;
    const z = window.setTimeout(() => setKalan((k) => k - 1), 1000);
    return () => window.clearTimeout(z);
  }, [kalan]);

  const kimlikBilgisi = () => (rol === "ogrenci" ? { ogrenci_no: kimlik.trim() } : { eposta: kimlik.trim() });

  async function kodGonder() {
    try {
      const c = await kodIste(kimlikBilgisi());
      setBilgi({ adres: c.adres, dakika: c.gecerlilik_dk });
      setKalan(c.tekrar_sn);
      setAsama("kod");
    } catch (err) {
      // Bekleme süresi dolmadıysa kırmızı hata yerine geri sayım: az önce gönderilen kod hâlâ geçerli
      const a = err instanceof ApiHatasi ? err.ayrinti : undefined;
      const sn = Number(a?.tekrar_sn);
      if (!Number.isFinite(sn)) throw err;
      if (typeof a?.adres === "string") setBilgi({ adres: a.adres, dakika: Number(a.gecerlilik_dk) || 10 });
      setKalan(sn);
      setAsama("kod");
    }
  }

  async function gonder(e: FormEvent) {
    e.preventDefault();
    setHata("");
    if (rol === "ogrenci" && asama === "kimlik" && !/^\d{12}$/.test(kimlik.trim())) {
      setHata("Öğrenci numarası 12 haneli olmalı.");
      return;
    }
    setBekle(true);
    try {
      if (asama === "kimlik") await kodGonder();
      else {
        await kodGir(kimlikBilgisi(), kod);
        girdi(await ben());
      }
    } catch (err) {
      setHata(mesajOf(err));
    } finally {
      setBekle(false);
    }
  }

  async function tekrarGonder() {
    setHata("");
    setBekle(true);
    try {
      await kodGonder();
    } catch (err) {
      setHata(mesajOf(err));
    } finally {
      setBekle(false);
    }
  }

  function degistir() {
    setAsama("kimlik");
    setKod("");
    setBilgi(null);
    setHata("");
    setKalan(0);
  }

  return (
    <OrtadaKart>
      <form className="kart" onSubmit={gonder}>
        <div className="sayfa-basi">
          <h1>Staj Başvurusu</h1>
          <p className="ipucu">
            Bilgisayar Mühendisliği · {rol === "ogrenci"
              ? "Öğrenci numaranla giriş yap, okul e-postana bir kod gönderelim."
              : "Okul e-postanla giriş yap, sana bir kod gönderelim."}
          </p>
        </div>
        {uyari && asama === "kimlik" && <Kutu renk="uyari">{uyari}</Kutu>}
        {msHatasi && MICROSOFT_HATALARI[msHatasi] && asama === "kimlik" && (
          <Kutu renk="uyari">{MICROSOFT_HATALARI[msHatasi]}</Kutu>
        )}
        <fieldset className="rol-secim" data-secim={rol} disabled={asama === "kod"}>
          <legend className="gorunmez">Giriş türü</legend>
          <span className="gosterge" aria-hidden="true" />
          <label>
            <input type="radio" name="rol" value="ogrenci" checked={rol === "ogrenci"} onChange={() => { setRol("ogrenci"); setKimlik(""); }} />
            Öğrenci
          </label>
          <label>
            <input type="radio" name="rol" value="ogretmen" checked={rol === "ogretmen"} onChange={() => { setRol("ogretmen"); setKimlik(""); }} />
            Öğretmen
          </label>
        </fieldset>
        {rol === "ogrenci" ? (
          <label>
            Öğrenci numarası
            <input
              type="text"
              inputMode="numeric"
              placeholder="202313709001"
              maxLength={12}
              value={kimlik}
              onChange={(e) => setKimlik(e.target.value.replace(/\D/g, ""))}
              disabled={asama === "kod"}
              autoComplete="username"
              required
              autoFocus
            />
            <span className="ipucu">12 haneli numaran. Kod numara@ogr.balikesir.edu.tr adresine gider.</span>
          </label>
        ) : (
          <label>
            Öğretmen e-postası
            <input
              type="email"
              placeholder={ORNEK_EPOSTA.ogretmen}
              value={kimlik}
              onChange={(e) => setKimlik(e.target.value)}
              disabled={asama === "kod"}
              autoComplete="email"
              required
              autoFocus
            />
          </label>
        )}
        {asama === "kod" && bilgi && (
          <>
            <KodBilgisi adres={bilgi.adres} dakika={bilgi.dakika} />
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
          {asama === "kimlik" ? "Kod gönder" : "Giriş yap"}
        </button>
        {asama === "kod" && (
          <div className="kod-dugmeleri">
            <button type="button" className="ikincil" disabled={bekle || kalan > 0} onClick={() => void tekrarGonder()}
              aria-label={kalan > 0 ? `Kodu tekrar gönder, ${kalan} saniye sonra açılır` : "Kodu tekrar gönder"}>
              {kalan > 0 ? `Tekrar gönder (${sureYazisi(kalan)})` : "Kodu tekrar gönder"}
            </button>
            <button type="button" className="baglanti" onClick={degistir}>
              {rol === "ogrenci" ? "Numarayı değiştir" : "E-postayı değiştir"}
            </button>
          </div>
        )}
        {microsoft && asama === "kimlik" && (
          <a className="dugme ikincil ms-giris" href="/api/giris/microsoft">Microsoft (okul hesabı) ile giriş</a>
        )}
      </form>
    </OrtadaKart>
  );
}

export function IlkGiris({ kaydedildi }: { kaydedildi: (k: Kullanici) => void }) {
  const [adSoyad, setAdSoyad] = useState("");
  const [ogrenciNo, setOgrenciNo] = useState("");
  const [telefon, setTelefon] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);

  async function gonder(e: FormEvent) {
    e.preventDefault();
    setHata("");
    setBekle(true);
    try {
      kaydedildi(await profilDoldur({ ad_soyad: adSoyad, ogrenci_no: ogrenciNo, telefon }));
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
        <p className="ipucu">
          Eksik ve hatırlatma mesajları e-postana gelir. Telegram'dan almak istersen girişten sonra ana sayfandan bağlayabilirsin.
        </p>
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        <button type="submit" className="dugme" disabled={bekle}>Kaydet ve devam et</button>
      </form>
    </OrtadaKart>
  );
}
