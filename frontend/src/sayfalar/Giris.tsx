// Giriş (e-postaya gelen kodla) ve ilk girişte profil doldurma ekranları. Öğrenci kodu okul e-postasına
// (varsayılan) ya da kişisel e-postasına (ayar açıksa), personel kurum e-postasına (varsayılan) ya da kişisel
// e-postasına ister; okulun e-posta sunucusu otomatik postaları bazen tutuyor ya da geri çeviriyor. Giriş ekranı iki parçalıdır: solda kurumsal tanıtım, sağda form;
// telefonda yalnızca form görünür.
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import {
  ApiHatasi, ben, girisSecenekleri, kodGir, kodIste, profilDoldur, type GirisKimligi, type GirisSecenekleri,
  type Kullanici,
} from "../api";
import { Dugme } from "../bilesenler/Dugme";
import { FormAlani } from "../bilesenler/FormAlani";
import { Logo } from "../bilesenler/Logo";
import { Simge } from "../bilesenler/Simge";
import { Uyari } from "../bilesenler/Uyari";
import { KURUM_ALAN_ADI } from "../bilgiler";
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
        <Logo />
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
function KodBilgisi({ adres, dakika, kisisel, demoKodu }: {
  adres: string; dakika: number; kisisel: boolean; demoKodu?: string;
}) {
  if (demoKodu) {
    return (
      <div className="kod-bilgi" role="status" aria-live="polite">
        <Simge ad="posta" boyut={20} />
        <div>
          <p className="kod-bilgi-baslik">Bu örnek hesaba e-posta gönderilmez.</p>
          <p>Giriş kodu: <b>{demoKodu}</b></p>
        </div>
      </div>
    );
  }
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

type Kanal = "okul" | "kisisel";

/**
 * Kodun nereye isteneceği: iki parçalı seçim (radyo grubu). Öğrencide "Okul e-postam", personelde "Kurum e-postam"
 * yazar. Ok tuşları seçimi değiştirir ve odak grupta kalır; tıklayınca ya da boşlukla seçince odak kutuya geçer.
 */
function KanalSecimi({ kanal, sec, kilitli, okulYazisi }: {
  kanal: Kanal; sec: (k: Kanal, klavyeyle: boolean) => void; kilitli: boolean; okulYazisi: string;
}) {
  const id = useId();
  const dugmeler = useRef<Record<Kanal, HTMLButtonElement | null>>({ okul: null, kisisel: null });

  function tus(e: KeyboardEvent<HTMLDivElement>) {
    const okTusu = ["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"].includes(e.key);
    const hedef: Kanal | null = okTusu ? (kanal === "okul" ? "kisisel" : "okul")
      : e.key === "Home" ? "okul" : e.key === "End" ? "kisisel" : null;
    if (!hedef) return;
    e.preventDefault();
    sec(hedef, true);
    dugmeler.current[hedef]?.focus();
  }

  const parca = (k: Kanal, yazi: string) => (
    <button
      ref={(el) => { dugmeler.current[k] = el; }}
      type="button"
      role="radio"
      aria-checked={kanal === k}
      tabIndex={kanal === k ? 0 : -1}
      disabled={kilitli}
      onClick={() => sec(k, false)}
    >
      {yazi}
    </button>
  );

  return (
    <div className="kod-yeri">
      <span id={`${id}-soru`} className="kod-yeri-soru">Kod nereye gelsin?</span>
      <div className="segment" role="radiogroup" aria-labelledby={`${id}-soru`} data-secim={kanal}
        aria-disabled={kilitli || undefined} onKeyDown={tus}>
        <span className="segment-gosterge" aria-hidden="true" />
        {parca("okul", okulYazisi)}
        {parca("kisisel", "Kişisel e-postam")}
      </div>
    </div>
  );
}

const DEMO_ADRESI = /^demo-[a-z]+@ornek\.test$/i;
const EPOSTA_BICIMI = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
// Kurum kutusuna tam adres yapıştırılırsa sabit ek ayıklanır; boşluk yazılmaz
const KURUM_EKI = new RegExp(`@${KURUM_ALAN_ADI.replace(/\./g, "\\.")}$`, "i");
const kurumYerelKismi = (yazi: string) => yazi.replace(/\s/g, "").replace(KURUM_EKI, "");

export function Giris({ girdi, uyari }: { girdi: (k: Kullanici) => void; uyari?: string }) {
  // Öğrenci numarasıyla, akademik ve idari personel (komisyon, danışman, büro) e-postayla girer. Rolü sunucu belirler.
  const [rol, setRol] = useState<"ogrenci" | "ogretmen">("ogrenci");
  // Tek kutu: öğrencide okul seçiliyse numara, personelde kurum seçiliyse "ad.soyad"; kişiselde tam e-posta
  const [kimlik, setKimlik] = useState("");
  // Kodun gideceği yer: öğrencide okul, personelde kurum e-postası varsayılan
  const [kanal, setKanal] = useState<Kanal>("okul");
  // Kişisel e-posta henüz bir numaraya bağlı değilse ikinci adım: numara istenir
  const [numaraAdimi, setNumaraAdimi] = useState(false);
  const [kisiselNumara, setKisiselNumara] = useState("");
  const kutu = useRef<HTMLInputElement>(null);
  const ekId = useId();
  const numaraMesajiId = useId();
  const [secenekler, setSecenekler] = useState<GirisSecenekleri | null>(null);
  const [kod, setKod] = useState("");
  const [asama, setAsama] = useState<"kimlik" | "kod">("kimlik");
  const [bilgi, setBilgi] = useState<{ adres: string; dakika: number; demoKodu?: string } | null>(null);
  const [kalan, setKalan] = useState(0);
  // Kod çok erken yeniden istendi: hata değil, geri sayımlı nötr bilgi kutusu gösterilir
  const [erkenIstek, setErkenIstek] = useState(false);
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const [tema, temaDegistir] = useTema();

  useEffect(() => {
    girisSecenekleri().then(setSecenekler).catch(() => setSecenekler(null));   // alınamazsa yalnızca okul e-postası
  }, []);
  const kisiselAcik = secenekler?.kisisel_eposta === true;
  const kisiselSecili = rol === "ogrenci" && kisiselAcik && kanal === "kisisel";
  const okulKutusu = rol === "ogrenci" && !kisiselSecili;
  const kurumKutusu = rol === "ogretmen" && kanal === "okul";
  const personelKisisel = rol === "ogretmen" && kanal === "kisisel";
  const okulAlanAdi = secenekler?.okul_alan_adi ?? "ogr.balikesir.edu.tr";
  // Deneme modunda örnek personel adresi kurum kutusuna tam yazılabilir (sabit ek gizlenir)
  const demoAdresi = kurumKutusu && !!secenekler?.demo_kodu && DEMO_ADRESI.test(kimlik.trim());

  // "Tekrar gönder (0:45)" geri sayımı
  useEffect(() => {
    if (kalan <= 0) return;
    const z = window.setTimeout(() => setKalan((k) => k - 1), 1000);
    return () => window.clearTimeout(z);
  }, [kalan]);

  const kimlikBilgisi = (): GirisKimligi => {
    if (rol !== "ogrenci") return { eposta: kurumKutusu && !demoAdresi ? `${kimlik.trim()}@${KURUM_ALAN_ADI}` : kimlik.trim() };
    if (!kisiselSecili) return { ogrenci_no: kimlik.trim(), kanal: "okul" };
    return numaraAdimi
      ? { ogrenci_no: kisiselNumara.trim(), kanal: "kisisel", kisisel_eposta: kimlik.trim() }
      : { kanal: "kisisel", kisisel_eposta: kimlik.trim() };
  };

  // Seçim değişince kutu temizlenir; tıklayınca odak kutuya geçer (ok tuşlarında grupta kalır)
  function kanalSec(k: Kanal, klavyeyle: boolean) {
    if (k !== kanal) {
      setKanal(k);
      setKimlik("");
      setHata("");
    }
    if (!klavyeyle) window.requestAnimationFrame(() => kutu.current?.focus());
  }

  function rolSec(r: "ogrenci" | "ogretmen") {
    setRol(r);
    setKanal("okul");
    setKimlik("");
    setNumaraAdimi(false);
    setHata("");
  }

  function geri() {
    setNumaraAdimi(false);
    setKisiselNumara("");
    setHata("");
    window.requestAnimationFrame(() => kutu.current?.focus());
  }

  async function kodGonder() {
    try {
      const c = await kodIste(kimlikBilgisi());
      if (c.numara_gerekli) {           // kişisel e-posta bağlı değil: kod gönderilmedi, numara istenir
        setNumaraAdimi(true);
        return;
      }
      setBilgi({ adres: c.adres, dakika: c.gecerlilik_dk, demoKodu: c.demo_kodu });
      setKalan(c.tekrar_sn);
      setErkenIstek(false);
      setAsama("kod");
    } catch (err) {
      // Bekleme süresi dolmadıysa kırmızı hata yerine geri sayım: az önce gönderilen kod hâlâ geçerli
      const a = err instanceof ApiHatasi ? err.ayrinti : undefined;
      const sn = Number(a?.tekrar_sn);
      if (!Number.isFinite(sn)) throw err;
      if (typeof a?.adres === "string") setBilgi({ adres: a.adres, dakika: Number(a.gecerlilik_dk) || 10 });
      setKalan(sn);
      setErkenIstek(true);
      setAsama("kod");
    }
  }

  async function gonder(e: FormEvent) {
    e.preventDefault();
    setHata("");
    if (asama === "kimlik" && okulKutusu && !/^\d{12}$/.test(kimlik.trim())) {
      setHata("Öğrenci numarası 12 haneli olmalıdır.");
      return;
    }
    if (asama === "kimlik" && kurumKutusu && !demoAdresi && (!kimlik.trim() || kimlik.includes("@"))) {
      setHata(kimlik.includes("@")
        ? "Kutuya yalnızca adresin @ işaretinden önceki kısmını yazın. Başka bir adres için Kişisel e-postam'ı seçin."
        : "Kurum e-postanızın ad.soyad kısmını yazın.");
      return;
    }
    if (asama === "kimlik" && (kisiselSecili || personelKisisel) && !EPOSTA_BICIMI.test(kimlik.trim())) {
      setHata("Kişisel e-posta adresinizi yazın.");
      return;
    }
    if (asama === "kimlik" && kisiselSecili && numaraAdimi && !/^\d{12}$/.test(kisiselNumara.trim())) {
      setHata("Öğrenci numarası 12 haneli olmalıdır.");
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
    setErkenIstek(false);
  }

  const koyu = tema === "koyu";

  return (
    <div className="giris-sayfa">
      <Tanitim />
      <main id="icerik" className="giris-ana" tabIndex={-1}>
        <div className="giris-ust">
          <div className="giris-telefon-baslik">
            <Logo />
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
                  : "Yazdığınız e-posta adresine tek kullanımlık bir doğrulama kodu gönderilir."}
              </p>
            </div>
            {uyari && asama === "kimlik" && <Kutu renk="uyari">{uyari}</Kutu>}
            {secenekler?.demo_kodu && asama === "kimlik" && (
              <Uyari tur="bilgi" sessiz>Deneme sürümü: örnek hesaplarla giriş kodu {secenekler.demo_kodu}.</Uyari>
            )}
            <form onSubmit={gonder} noValidate={false}>
              <fieldset className="rol-secim" data-secim={rol} disabled={asama === "kod"}>
                <legend>Giriş türü</legend>
                <span className="gosterge" aria-hidden="true" />
                <label>
                  <input type="radio" name="rol" value="ogrenci" checked={rol === "ogrenci"} onChange={() => rolSec("ogrenci")} />
                  Öğrenci
                </label>
                <label>
                  <input type="radio" name="rol" value="ogretmen" checked={rol === "ogretmen"} onChange={() => rolSec("ogretmen")} />
                  Akademik / İdari personel
                </label>
              </fieldset>
              {rol === "ogrenci" && numaraAdimi ? (
                <div className="numara-adimi">
                  <p id={numaraMesajiId} className="numara-adimi-mesaj">
                    Bu e-posta henüz bir numaraya bağlı değil. Öğrenci numaranızı yazın.
                    <span className="numara-adimi-adres">{kimlik.trim()}</span>
                  </p>
                  <FormAlani etiket="Öğrenci numarası" yardim="İlk girişte bu e-posta numaranıza bağlanır.">
                    {(b) => (
                      <input
                        {...b}
                        aria-describedby={[numaraMesajiId, b["aria-describedby"]].filter(Boolean).join(" ")}
                        type="text"
                        inputMode="numeric"
                        placeholder="202313709001"
                        maxLength={12}
                        value={kisiselNumara}
                        onChange={(e) => setKisiselNumara(e.target.value.replace(/\D/g, ""))}
                        disabled={asama === "kod"}
                        autoComplete="off"
                        required
                        autoFocus
                      />
                    )}
                  </FormAlani>
                  {asama === "kimlik" && (
                    <button type="button" className="baglanti numara-geri" onClick={geri}>
                      <Simge ad="sol" boyut={16} />Geri
                    </button>
                  )}
                </div>
              ) : (
                <>
                  {/* Tek kutu: yeri ve yüksekliği seçimle ve rolle değişmez; rol değişince yeniden kurulur (odak) */}
                  <FormAlani key={rol} className="tek-kutu" etiket={
                    okulKutusu ? "Okul e-postanız" : kurumKutusu ? "Kurum e-postanız" : "Kişisel e-postanız"}>
                    {(b) => okulKutusu || kurumKutusu ? (
                      <div className="ekli-girdi">
                        <input
                          {...b}
                          ref={kutu}
                          aria-describedby={[b["aria-describedby"], ekId].filter(Boolean).join(" ")}
                          type="text"
                          inputMode={okulKutusu ? "numeric" : "email"}
                          placeholder={okulKutusu ? "öğrenci numaranız" : "ad.soyad"}
                          maxLength={okulKutusu ? 12 : undefined}
                          autoCapitalize="none"
                          spellCheck={false}
                          onChange={(e) => setKimlik(okulKutusu ? e.target.value.replace(/\D/g, "") : kurumYerelKismi(e.target.value))}
                          value={kimlik}
                          disabled={asama === "kod"}
                          autoComplete="username"
                          required
                          autoFocus
                        />
                        <span id={ekId} hidden={demoAdresi}>@{okulKutusu ? okulAlanAdi : KURUM_ALAN_ADI}</span>
                      </div>
                    ) : (
                      <input
                        {...b}
                        ref={kutu}
                        type="email"
                        placeholder="e-posta adresiniz"
                        value={kimlik}
                        onChange={(e) => setKimlik(e.target.value)}
                        disabled={asama === "kod"}
                        autoComplete="email"
                        required
                      />
                    )}
                  </FormAlani>
                  {(rol === "ogretmen" || kisiselAcik) && (
                    <KanalSecimi kanal={kanal} sec={kanalSec} kilitli={asama === "kod"}
                      okulYazisi={rol === "ogrenci" ? "Okul e-postam" : "Kurum e-postam"} />
                  )}
                </>
              )}
              {asama === "kod" && bilgi && (
                <>
                  <KodBilgisi adres={bilgi.adres} dakika={bilgi.dakika} kisisel={kisiselSecili || personelKisisel}
                    demoKodu={bilgi.demoKodu} />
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
              {asama === "kod" && erkenIstek && kalan > 0 && (
                // sessiz: sayaç her saniye değiştiği için ekran okuyucuya duyurulmaz
                <Uyari tur="bilgi" sessiz>Yeni kod için {kalan} saniye bekleyin. Az önce gönderilen kod geçerli.</Uyari>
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
                    {rol === "ogrenci" && (okulKutusu || numaraAdimi) ? "Numarayı değiştir" : "E-posta adresini değiştir"}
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
