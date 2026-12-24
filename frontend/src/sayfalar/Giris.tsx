// Giriş (öğrenci numarası ya da kurum e-postasıyla gelen kodla) ve
// Öğrenci kodu okul e-postasına (varsayılan) ya da kişisel e-postasına isteyebilir (ayar açıksa); okulun e-posta
// filtresi kodları bazı öğrencilerde tutuyor.
// ilk girişte profil doldurma ekranları. Giriş ekranı iki parçalıdır: solda kurumsal tanıtım, sağda form;
// telefonda yalnızca form görünür.
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import {
  ApiHatasi, ben, girisSecenekleri, kodGir, kodIste, profilDoldur, type GirisKimligi, type GirisSecenekleri,
  type Kullanici,
} from "../api";
import { Dugme } from "../bilesenler/Dugme";
import { FormAlani } from "../bilesenler/FormAlani";
import { Simge } from "../bilesenler/Simge";
import { Uyari } from "../bilesenler/Uyari";
import { ORNEK_EPOSTA } from "../bilgiler";
import { Kutu } from "../ortak";
import { useTema } from "../tema";
import { ADRESLER, Bag } from "../yonlendirme";

const mesajOf = (e: unknown) => (e instanceof ApiHatasi || e instanceof Error ? e.message : "Bir hata oluştu.");

function OrtadaKart({ children }: { children: ReactNode }) {
  return (
    <div className="ortala">
      {children}
    </div>
  );
}

/** Sol paneldeki sade daire deseni (fotoğraf yok). */
function Desen() {
  return (
    <svg className="giris-desen" viewBox="0 0 560 560" fill="none" aria-hidden="true" focusable="false">
      {[270, 220, 170, 120, 70].map((r) => <circle key={r} cx="280" cy="280" r={r} stroke="currentColor" strokeWidth="2" />)}
    </svg>
  );
}

function Tanitim() {
  return (
    <aside className="giris-panel" aria-label="Sistem hakkında">
      <Desen />
      <div className="giris-kurum">
        <span className="logo-daire" aria-hidden="true">BAÜN</span>
        <div>
          <b>Balıkesir Üniversitesi</b>
          <span>Mühendislik Fakültesi</span>
        </div>
      </div>
      <div className="giris-tanitim">
        <span className="ust-yazi">Bilgisayar Mühendisliği Bölümü</span>
        <h2>Staj Yönetim Sistemi</h2>
        <p>Staj başvurusu, belge teslimi ve komisyon değerlendirmesi tek bir sistem üzerinden yürütülür.</p>
        <hr />
        <ul className="giris-maddeler">
          <li><Simge ad="tamam" boyut={20} />Başvuru ve form işlemleri</li>
          <li><Simge ad="tamam" boyut={20} />Belge kontrolü ve komisyon onayı</li>
          <li><Simge ad="tamam" boyut={20} />Staj sonu teslim ve değerlendirme</li>
        </ul>
      </div>
      <p className="giris-alt">© 2027 Balıkesir Üniversitesi · Staj Komisyonu</p>
    </aside>
  );
}

/** Kod gönderildikten sonraki sakin bilgi kutusu: adres, nereye bakılacağı, geçerlilik süresi. */
function KodBilgisi({ adres, dakika, kisisel }: { adres: string; dakika: number; kisisel: boolean }) {
  return (
    <div className="kod-bilgi" role="status" aria-live="polite">
      <Simge ad="posta" boyut={20} />
      <div>
        <p className="kod-bilgi-baslik">Kodu <span className="bolunmez">{adres}</span> adresine gönderdik.</p>
        {kisisel ? (
          <p>Kod birkaç dakika içinde ulaşır. Gelen kutunuzda görünmüyorsa İstenmeyen (Spam) klasörünü kontrol edin.</p>
        ) : (
          <p>
            Kod birkaç dakika içinde ulaşır. Gelen kutunuzda görünmüyorsa Gereksiz (Junk) klasörünü kontrol edin;
            Outlook'ta ve Teams'teki Outlook'ta da görünür.
          </p>
        )}
        <p className="ipucu">Kod {dakika} dakika geçerlidir.</p>
      </div>
    </div>
  );
}

const sureYazisi = (sn: number) => `${Math.floor(sn / 60)}:${String(sn % 60).padStart(2, "0")}`;

export function Giris({ girdi, uyari }: { girdi: (k: Kullanici) => void; uyari?: string }) {
  // Öğrenci numarasıyla, akademik ve idari personel (komisyon, danışman, büro) e-postayla girer. Rolü sunucu belirler.
  const [rol, setRol] = useState<"ogrenci" | "ogretmen">("ogrenci");
  const [kimlik, setKimlik] = useState("");
  // Öğrenci: kodun gideceği yer (okul e-postası varsayılan) ve kişisel e-posta adresi
  const [kanal, setKanal] = useState<"okul" | "kisisel">("okul");
  const [kisiselAdres, setKisiselAdres] = useState("");
  const [secenekler, setSecenekler] = useState<GirisSecenekleri | null>(null);
  const [kod, setKod] = useState("");
  const [asama, setAsama] = useState<"kimlik" | "kod">("kimlik");
  const [bilgi, setBilgi] = useState<{ adres: string; dakika: number } | null>(null);
  const [kalan, setKalan] = useState(0);
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const [tema, temaDegistir] = useTema();

  useEffect(() => {
    girisSecenekleri().then(setSecenekler).catch(() => setSecenekler(null));   // alınamazsa yalnızca okul e-postası
  }, []);
  const kisiselAcik = secenekler?.kisisel_eposta === true;
  const kisiselSecili = rol === "ogrenci" && kisiselAcik && kanal === "kisisel";
  const okulAlanAdi = secenekler?.okul_alan_adi ?? "ogr.balikesir.edu.tr";

  // "Tekrar gönder (0:45)" geri sayımı
  useEffect(() => {
    if (kalan <= 0) return;
    const z = window.setTimeout(() => setKalan((k) => k - 1), 1000);
    return () => window.clearTimeout(z);
  }, [kalan]);

  const kimlikBilgisi = (): GirisKimligi => {
    if (rol !== "ogrenci") return { eposta: kimlik.trim() };
    return kisiselSecili
      ? { ogrenci_no: kimlik.trim(), kanal: "kisisel", kisisel_eposta: kisiselAdres.trim() }
      : { ogrenci_no: kimlik.trim(), kanal: "okul" };
  };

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
      setHata("Öğrenci numarası 12 haneli olmalıdır.");
      return;
    }
    if (kisiselSecili && asama === "kimlik" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(kisiselAdres.trim())) {
      setHata("Kişisel e-posta adresinizi yazın.");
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

  const koyu = tema === "koyu";

  return (
    <div className="giris-sayfa">
      <Tanitim />
      <main id="icerik" className="giris-ana" tabIndex={-1}>
        <div className="giris-ust">
          <div className="giris-telefon-baslik">
            <span className="logo-daire" aria-hidden="true">BAÜN</span>
            <span>Staj Yönetim Sistemi</span>
          </div>
          <button type="button" className="tema-dugme" aria-label="Koyu tema" aria-pressed={koyu} onClick={temaDegistir}>
            <Simge ad={koyu ? "gunes" : "ay"} boyut={20} />
          </button>
        </div>
        <div className="giris-orta">
          <div className="giris-form">
            <div className="dikey">
              <h1>Oturum açın</h1>
              <p className="soluk">
                {rol === "ogrenci"
                  ? "Kurum e-posta adresinize tek kullanımlık bir doğrulama kodu gönderilir."
                  : "Kurum e-posta adresinize tek kullanımlık bir doğrulama kodu gönderilir."}
              </p>
            </div>
            {uyari && asama === "kimlik" && <Kutu renk="uyari">{uyari}</Kutu>}
            <form onSubmit={gonder} noValidate={false}>
              <fieldset className="rol-secim" data-secim={rol} disabled={asama === "kod"}>
                <legend>Giriş türü</legend>
                <span className="gosterge" aria-hidden="true" />
                <label>
                  <input type="radio" name="rol" value="ogrenci" checked={rol === "ogrenci"} onChange={() => { setRol("ogrenci"); setKimlik(""); }} />
                  Öğrenci
                </label>
                <label>
                  <input type="radio" name="rol" value="ogretmen" checked={rol === "ogretmen"} onChange={() => { setRol("ogretmen"); setKimlik(""); }} />
                  Akademik / İdari personel
                </label>
              </fieldset>
              {rol === "ogrenci" ? (
                <FormAlani etiket="Öğrenci numarası" yardim="Numaranızı girmeniz yeterlidir; adres otomatik tamamlanır.">
                  {(b) => (
                    <div className="ekli-girdi">
                      <input
                        {...b}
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
                      <span aria-hidden="true">@{okulAlanAdi}</span>
                    </div>
                  )}
                </FormAlani>
              ) : (
                <FormAlani etiket="Kurum e-posta adresi" yardim="Komisyon üyeleri, danışmanlar ve staj bürosu için.">
                  {(b) => (
                    <input
                      {...b}
                      type="email"
                      placeholder={ORNEK_EPOSTA.ogretmen}
                      value={kimlik}
                      onChange={(e) => setKimlik(e.target.value)}
                      disabled={asama === "kod"}
                      autoComplete="email"
                      required
                      autoFocus
                    />
                  )}
                </FormAlani>
              )}
              {rol === "ogrenci" && kisiselAcik && (
                <fieldset className="kod-yeri" disabled={asama === "kod"}>
                  <legend>Kodu nereye gönderelim?</legend>
                  <label className="secenek">
                    <input type="radio" name="kanal" value="okul" checked={kanal === "okul"} onChange={() => setKanal("okul")} />
                    <span>Okul e-postam <span className="soluk">({kimlik || "numara"}@{okulAlanAdi})</span></span>
                  </label>
                  <label className="secenek">
                    <input type="radio" name="kanal" value="kisisel" checked={kanal === "kisisel"} onChange={() => setKanal("kisisel")} />
                    <span>Kişisel e-postam</span>
                  </label>
                  {kanal === "kisisel" && (
                    <FormAlani etiket="Kişisel e-posta adresi"
                      yardim="İlk girişte bu adres numaranıza bağlanır; sonraki girişlerde yalnızca bu adres kabul edilir.">
                      {(b) => (
                        <input
                          {...b}
                          type="email"
                          placeholder="ad.soyad@gmail.com"
                          value={kisiselAdres}
                          onChange={(e) => setKisiselAdres(e.target.value)}
                          autoComplete="email"
                          required
                        />
                      )}
                    </FormAlani>
                  )}
                </fieldset>
              )}
              {asama === "kod" && bilgi && (
                <>
                  <KodBilgisi adres={bilgi.adres} dakika={bilgi.dakika} kisisel={kisiselSecili} />
                  <FormAlani etiket="6 haneli kod">
                    {(b) => (
                      <input
                        {...b}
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
                    )}
                  </FormAlani>
                </>
              )}
              {hata && <Kutu renk="hata">{hata}</Kutu>}
              <Dugme type="submit" boyut="buyuk" yukleniyor={bekle}>
                {asama === "kimlik" ? "Doğrulama kodu gönder" : "Giriş yap"}
              </Dugme>
              {asama === "kod" && (
                <div className="kod-dugmeleri">
                  <button type="button" className="ikincil" disabled={bekle || kalan > 0} onClick={() => void tekrarGonder()}
                    aria-label={kalan > 0 ? `Kodu tekrar gönder, ${kalan} saniye sonra açılır` : "Kodu tekrar gönder"}>
                    {kalan > 0 ? `Tekrar gönder (${sureYazisi(kalan)})` : "Kodu tekrar gönder"}
                  </button>
                  <button type="button" className="baglanti" onClick={degistir}>
                    {rol === "ogrenci" ? "Numarayı değiştir" : "E-posta adresini değiştir"}
                  </button>
                </div>
              )}
            </form>
            {asama === "kimlik" && (
              <Uyari tur="bilgi" sessiz>
                {rol === "ogrenci"
                  ? <>Kod okul e-postanızın Gereksiz klasörüne düşebilir; orada görürseniz “Gereksiz e-posta değil” deyin.
                    {kisiselAcik && " Hiç gelmezse kişisel e-postanızı seçin."}</>
                  : "Kod birkaç dakika içinde ulaşır. Gelen kutunuzda görünmüyorsa Gereksiz klasörünü kontrol edin."}
              </Uyari>
            )}
            <div className="giris-alt-satir">
              <Bag href={ADRESLER.bizeUlasin}>Bize ulaşın</Bag>
              <span>Türkçe</span>
            </div>
          </div>
        </div>
      </main>
    </div>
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
            Başvurularınızda kullanılacak bilgileri girin. Ad soyad ve öğrenci numarası sonradan değiştirilemez.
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
          Eksik ve hatırlatma mesajları e-posta adresinize gelir. Telegram'dan almak isterseniz girişten sonra ana sayfanızdan bağlayabilirsiniz.
        </p>
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        <button type="submit" className="dugme" disabled={bekle}>Kaydet ve devam et</button>
      </form>
    </OrtadaKart>
  );
}
