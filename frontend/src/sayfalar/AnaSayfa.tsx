// Öğrencinin ana sayfası: büyük "Sıradaki işiniz" kartı, yedi adımlı çubuk, staj özeti, belgelerin durumu, iletişim.
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ben, telefonDegistir, telegramKaldir, telegramKodu, type Basvuru, type Donem, type Kullanici } from "../api";
import { ogrenciAdimlari } from "../adimlar";
import { AdimCubugu } from "../bilesenler/AdimCubugu";
import { DugmeBag } from "../bilesenler/Dugme";
import { Kart } from "../bilesenler/Kart";
import { Simge, type SimgeAdi } from "../bilesenler/Simge";
import { gunAyHafta, gunSaat, tamTarih, tamTarihGun } from "../bicim";
import { BELGE_ADI, belgeHali, belgeSorunlari, genelSorunlar, OGRENCIDE, type BelgeTuru, type Renk } from "../durum";
import { useBasvuru } from "../kancalar";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

type Is = {
  baslik: string; metin: ReactNode; dugme?: { yazi: string; adres: string };
  simge?: SimgeAdi; tur?: "normal" | "dikkat" | "hata";
};

/** Öğrencinin şimdi yapması gereken tek iş. */
// Son gün metinde yazılmaz; kartın sağında geri sayım olarak görünür.
function siradakiIs(b: Basvuru | null): Is {
  if (!b) {
    return {
      baslik: "Staj başvurunuzu başlatın",
      metin: `Önce staj günlerinizi seçin; bitiş gününü sistem hesaplar.`,
      dugme: { yazi: "Yeni başvuru", adres: ADRESLER.gunler }, simge: "takvim",
    };
  }
  if (!OGRENCIDE.has(b.durum)) {
    return {
      baslik: b.siradaki_adim ?? `Başvurunuz: ${b.durum_metni}`,
      metin: (b.gonderim_zamani ? `Başvurunuzu ${gunSaat(b.gonderim_zamani)} tarihinde gönderdiniz. ` : "Başvurunuz komisyonda. ")
        + (b.geri_cekilebilir
          ? "Komisyon incelemeye alana kadar geri çekip düzeltebilirsiniz."
          : "Artık değişiklik yapamazsınız."),
      dugme: { yazi: "Başvurunun durumu", adres: ADRESLER.sonuc }, simge: b.durum === "reddedildi" ? "hata" : "saat",
      tur: b.durum === "reddedildi" ? "hata" : "normal",
    };
  }
  const belgelere = { yazi: "Belgelere git", adres: ADRESLER.belgeler };
  if (b.durum === "duzeltme_istendi") {
    return {
      baslik: "Komisyon düzeltme istedi",
      metin: `${b.hoca_notu ?? "Komisyonun notuna bakın."} Düzelttikten sonra başvurunuzu yeniden gönderin.`,
      dugme: belgelere, simge: "kalem", tur: "hata",
    };
  }
  const formlara = { yazi: "Formlara git", adres: ADRESLER.formlar };
  for (const f of b.formlar) {
    if (f.yeniden_indirilmeli) {
      return {
        baslik: `${f.tur} bilgileriniz değişti`,
        metin: `Formu yeniden indirip imzalatmanız ve yüklemeniz gerekiyor; önceki belge geçersiz sayılır.`,
        dugme: { ...formlara, yazi: "Formu yeniden indir" }, simge: "indir", tur: "dikkat",
      };
    }
    if (!f.indirildi) {
      return {
        baslik: `${f.tur} formunu doldurun`,
        metin: f.kaydedildi
          ? `Formunuz yarım kaldı. Tamamlayıp indirin, işyerine imzalatıp kaşeletin.`
          : `Bilgilerinizi sistemde yazın, sistem resmî formu doldursun. İndirip işyerine imzalatın ve kaşeletin, sonra yükleyin.`,
        dugme: { ...formlara, yazi: f.kaydedildi ? "Forma devam et" : "Formu doldur" }, simge: "kalem",
      };
    }
  }
  for (const tur of ["EK-1", "EK-2"] as BelgeTuru[]) {
    const hal = belgeHali(b, tur);
    if (hal.tur === "yok") {
      return {
        baslik: `İmzalı ${tur} formunu yükleyin`,
        metin: `İndirdiğiniz formu yazdırın, işyerine imzalatıp kaşeletin, kendiniz de imzalayıp tarihini yazın ve yükleyin.`,
        dugme: { ...belgelere, yazi: `${tur} yükle` }, simge: "yukle",
      };
    }
    if (hal.tur === "okunamadi") {
      return { baslik: `${tur} okunamadı`, metin: `Yeni ve daha net bir dosya yüklemeniz gerekiyor.`, dugme: { ...belgelere, yazi: "Yeni belge yükle" }, simge: "hata", tur: "hata" };
    }
    if (hal.tur === "hatali") {
      const sorunlar = belgeSorunlari(b, tur);
      return {
        baslik: sorunlar.length === 1 ? `${tur} formunda bir sorun var` : `${tur} formunda ${sorunlar.length} sorun var`,
        metin: sorunlar.length === 1
          ? `${sorunlar[0].mesaj ?? sorunlar[0].aciklama}`
          : `Bakmanız gereken bilgiler: ${[...new Set(sorunlar.flatMap((k) => k.alanlar.length ? k.alanlar.map((x) => x.etiket) : [k.aciklama]))].join(", ")}.`,
        dugme: { ...belgelere, yazi: "Sorunu gör" }, simge: "dikkat", tur: "hata",
      };
    }
  }
  for (const tur of ["EK-1", "EK-2"] as BelgeTuru[]) {
    const hal = belgeHali(b, tur);
    if (hal.tur === "okunuyor") return { baslik: `${tur} okunuyor`, metin: "Birkaç saniye içinde sonuç burada görünecek.", simge: "donen" };
    if (hal.tur === "bekliyor") return { baslik: `${tur} okunmayı bekliyor`, metin: hal.aciklama, simge: "saat" };
  }
  const genel = genelSorunlar(b);
  if (genel.length) return { baslik: "Başvurunuz şu an gönderilemez", metin: genel[0].mesaj ?? genel[0].aciklama, simge: "dikkat", tur: "dikkat" };
  if (b.onay || !b.onay_gerekli) {
    return {
      baslik: "Başvurunuzu gönderin",
      metin: `EK-3'ü onayladınız. Son adım başvurunuzu göndermek.`,
      dugme: { yazi: "EK-3'e git", adres: ADRESLER.ek3 }, simge: "gonder",
    };
  }
  return {
    baslik: "Belgeleriniz tamam",
    metin: `Sıradaki adım EK-3 bilgilerini kontrol edip onaylamak.`,
    dugme: { yazi: "EK-3'ü kontrol et", adres: ADRESLER.ek3 }, simge: "onayListesi",
  };
}

type Adim = { ad: string; aciklama: string; rozet: string; renk: Renk };

function adimlar(b: Basvuru): Adim[] {
  const gunler: Adim = {
    ad: "Staj günleri",
    aciklama: `${gunAyHafta(b.baslangic)} – ${gunAyHafta(b.bitis)}`,
    ...(b.baslangic_sebebi ? { rozet: "Pazartesi dışı", renk: "uyari" as Renk } : { rozet: "Tamam", renk: "tamam" as Renk }),
  };
  const formlar: Adim = {
    ad: "Formlar",
    aciklama: b.formlar.map((f) => f.tur).join(" ve ") + " sistemde doldurulur, indirilip imzalatılır.",
    ...(b.formlar.some((f) => f.yeniden_indirilmeli) ? { rozet: "Yeniden indir", renk: "uyari" as Renk }
      : b.formlar.every((f) => f.indirildi) ? { rozet: "İndirildi", renk: "tamam" as Renk }
        : b.formlar.some((f) => f.kaydedildi) ? { rozet: "Devam ediyor", renk: "bilgi" as Renk }
          : { rozet: "Sırada", renk: "sade" as Renk }),
  };
  const belge = (tur: BelgeTuru): Adim => {
    const h = belgeHali(b, tur);
    return { ad: BELGE_ADI[tur], aciklama: h.aciklama, rozet: h.rozet, renk: h.renk };
  };
  const gitti = !OGRENCIDE.has(b.durum);
  const belgelerTamam = belgeHali(b, "EK-1").tur === "tamam"
    && ["tamam", "gerekmiyor"].includes(belgeHali(b, "EK-2").tur);
  const ek3: Adim = b.onay || gitti
    ? { ad: "EK-3 bilgi onayı", aciklama: "Onayladınız", rozet: "Tamam", renk: "tamam" }
    : belgelerTamam
      ? { ad: "EK-3 bilgi onayı", aciklama: "Bilgileri kontrol edip onaylayın, sonra başvurunuzu gönderin.", rozet: "Onay bekliyor", renk: "uyari" }
      : { ad: "EK-3 bilgi onayı", aciklama: "Belgeler tamamlanınca açılır; onaylayınca başvurunuzu gönderirsiniz.", rozet: "Sırada", renk: "sade" };
  const hocaRozet: Record<string, [string, Renk]> = {
    komisyonda: ["İnceleniyor", "bilgi"],
    duzeltme_istendi: ["Düzeltme istendi", "hata"],
    reddedildi: ["Reddedildi", "hata"],
  };
  const [rozet, renk] = hocaRozet[b.durum] ?? (gitti ? [b.durum_metni, "tamam"] : ["Sırada", "sade"]);
  return [gunler, formlar, belge("EK-1"), belge("EK-2"), ek3,
    { ad: "Komisyon onayı", aciklama: "Gönderdikten sonra komisyon inceler.", rozet, renk: renk as Renk }];
}

/** Telegram bağlama: tek kullanımlık bağlantı açılır, öğrenci Telegram'da Başlat deyince kart kendiliğinden yenilenir. */
function Telegram({ kullanici, degisti }: { kullanici: Kullanici; degisti: (k: Kullanici) => void }) {
  const { bagli, koptu, kullanilabilir } = kullanici.telegram;
  const [bekleyen, setBekleyen] = useState<{ adres: string; bitis: number; dakika: number } | null>(null);
  const [mesaj, setMesaj] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);

  useEffect(() => {
    if (!bekleyen) return;
    const sayac = window.setInterval(async () => {
      if (Date.now() > bekleyen.bitis) {
        setBekleyen(null);
        setHata("Bağlantının süresi doldu. Yeniden deneyin.");
        return;
      }
      try {
        const k = await ben();
        if (!k.telegram.bagli) return;
        setBekleyen(null);
        setMesaj("Telegram bağlandı. Bildirimler Telegram'dan gelecek.");
        degisti(k);
      } catch {
        // geçici bağlantı sorunu: sonraki denemede yeniden bakılır
      }
    }, 3000);
    return () => window.clearInterval(sayac);
  }, [bekleyen, degisti]);

  async function bagla() {
    setHata("");
    setMesaj("");
    setBekle(true);
    // Sekme tıklama anında açılır; cevap beklendikten sonra açılırsa tarayıcı engelleyebilir
    const sekme = window.open("", "_blank");
    try {
      const { baglanti, gecerlilik_dk } = await telegramKodu();
      setBekleyen({ adres: baglanti, bitis: Date.now() + gecerlilik_dk * 60_000, dakika: gecerlilik_dk });
      if (sekme) {
        sekme.opener = null;
        sekme.location.href = baglanti;
      }
    } catch (err) {
      sekme?.close();
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  async function kaldir() {
    setHata("");
    setBekle(true);
    try {
      degisti(await telegramKaldir());
      setMesaj("Telegram bağlantısı kaldırıldı. Bildirimler e-posta adresinize gelecek.");
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <>
      <div aria-live="polite">
        {mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        {koptu && !bagli && !bekleyen && (
          <Kutu renk="uyari" baslik="Telegram bağlantınız kalktı">
            <p>Bota ulaşılamıyor, bot engellenmiş olabilir. Mesajlarınız e-posta adresinize geliyor. Telegram'da botun engelini kaldırıp yeniden bağlayabilirsiniz.</p>
          </Kutu>
        )}
        {bekleyen && (
          <Kutu renk="bilgi" baslik="Telegram'da Başlat'a basın">
            <p>Bağlantı {bekleyen.dakika} dakika geçerlidir. Telegram açılmadıysa <a href={bekleyen.adres} target="_blank" rel="noreferrer">buradan aç</a>.</p>
          </Kutu>
        )}
      </div>
      {bagli ? (
        <button type="button" className="baglanti" disabled={bekle} onClick={() => void kaldir()}>Telegram bağlantısını kaldır</button>
      ) : kullanilabilir && (
        <button type="button" className="ikincil kucuk" disabled={bekle} onClick={() => void bagla()}>Telegram'dan bildirim al</button>
      )}
      <p className="ipucu">
        {bagli
          ? "Telegram'a ulaşılamazsa ya da komisyon Telegram'ı kapatırsa mesajlar e-posta adresinize gider."
          : "Telegram bağlı değilken mesajlar e-posta adresinize gider."}
      </p>
    </>
  );
}

function Telefon({ kullanici, degisti }: { kullanici: Kullanici; degisti: (k: Kullanici) => void }) {
  const [acik, setAcik] = useState(false);
  const [telefon, setTelefon] = useState(kullanici.telefon ?? "");
  const [mesaj, setMesaj] = useState("");
  const [hata, setHata] = useState("");

  async function gonder(e: FormEvent) {
    e.preventDefault();
    setHata("");
    try {
      degisti(await telefonDegistir(telefon));
      setMesaj("Telefon numaranız kaydedildi.");
      setAcik(false);
    } catch (err) {
      setHata((err as Error).message);
    }
  }

  return (
    <section className="kart" aria-labelledby="telefon-baslik">
      <h2 id="telefon-baslik">İletişim</h2>
      <dl className="ozet">
        <div><dt>Cep telefonu</dt><dd className="bolunmez">{kullanici.telefon}</dd></div>
        <div><dt>E-posta</dt><dd className="bolunmez">{kullanici.eposta}</dd></div>
        <div><dt>Öğrenci numarası</dt><dd>{kullanici.ogrenci_no}</dd></div>
        <div><dt>Bildirimler</dt><dd>{kullanici.telegram.bagli ? "Telegram" : "E-posta"}</dd></div>
      </dl>
      <Telegram kullanici={kullanici} degisti={degisti} />
      <div aria-live="polite">{mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}</div>
      {acik ? (
        <form onSubmit={gonder} className="dikey">
          <label>
            Yeni cep telefonu
            <input type="tel" value={telefon} onChange={(e) => setTelefon(e.target.value)} autoComplete="tel" required autoFocus />
          </label>
          {hata && <Kutu renk="hata">{hata}</Kutu>}
          <div className="dugmeler">
            <button type="submit" className="dugme kucuk">Kaydet</button>
            <button type="button" className="ikincil kucuk" onClick={() => { setAcik(false); setHata(""); setTelefon(kullanici.telefon ?? ""); }}>Vazgeç</button>
          </div>
        </form>
      ) : (
        <button type="button" className="baglanti" onClick={() => { setAcik(true); setMesaj(""); }}>Numarayı değiştir</button>
      )}
      <p className="ipucu">Ad soyad ve öğrenci numarası değiştirilemez; düzeltme için komisyon başkanına başvurun.</p>
    </section>
  );
}

/** Son gün geri sayımı: "Son tarih: 15 Temmuz (12 gün kaldı)" */
function SonTarih({ donem }: { donem: Donem | null }) {
  if (!donem?.acik || donem.kalan_gun === null) return null;
  const kalan = donem.kalan_gun === 0 ? "bugün son gün" : `${donem.kalan_gun} gün kaldı`;
  return (
    <span className={donem.kalan_gun <= 7 ? "son-tarih yakin" : "son-tarih"}>
      Son tarih: <b>{gunAyHafta(donem.kapanis)}</b> · {kalan}
    </span>
  );
}

export function AnaSayfa({ kullanici, kullaniciDegisti }: { kullanici: Kullanici; kullaniciDegisti: (k: Kullanici) => void }) {
  const { donem, donemHatasi, basvuru, yukleniyor, hata } = useBasvuru();
  if (yukleniyor) return <Yukleniyor />;

  const is = siradakiIs(basvuru);
  const isyeri = basvuru?.belgeler["EK-1"]?.alanlar?.isyeri_adi?.deger;
  const degisebilir = !!basvuru && OGRENCIDE.has(basvuru.durum);
  const ogrencide = !basvuru || degisebilir;

  return (
    <>
      <SayfaBasi
        baslik="Başvurum"
        sag={basvuru ? <Rozet renk={degisebilir ? "sade" : basvuru.durum === "reddedildi" ? "hata" : "tamam"}>{basvuru.durum_metni}</Rozet> : undefined}
      >
        {basvuru ? `${basvuru.kacinci_staj}. zorunlu staj · ${donem?.yil ?? ""} yaz dönemi` : "Başvurunuzun durumu ve yapmanız gereken işlem."}
      </SayfaBasi>
      {hata && <Kutu renk="hata" baslik="Başvurunuz yüklenemedi">{hata}</Kutu>}
      {donemHatasi && <Kutu renk="uyari" baslik="Başvuru dönemi bilgisi alınamadı">{donemHatasi}</Kutu>}
      {basvuru?.gec_basvuru && (
        <Kutu renk="uyari" baslik="Stajınız geçersiz sayılabilir">
          <p>
            EK-1 staj başlangıcından en az {donem?.en_az_gun_once ?? 10} gün önce yüklenmelidir. Başvurunuzu yine de
            gönderebilirsiniz; başvurunuz komisyona işaretli gider ve kararı komisyon verir.
          </p>
        </Kutu>
      )}
      {donem && !donem.acik && ogrencide && (
        <Kutu renk="uyari" baslik="Başvuru dönemi kapalı">
          <p>
            {donem.acilis
              ? `${donem.yil} yaz stajı başvuruları ${tamTarih(donem.acilis)} – ${tamTarih(donem.kapanis)} arasında alınır.`
              : `${donem.yil} yaz stajı başvurularının açılış tarihi henüz belli değil.`}{" "}
            Başvurunuzu hazırlayabilirsiniz ancak dönem açık değilken gönderemezsiniz.
          </p>
        </Kutu>
      )}
      {!hata && (
        <section className={`siradaki${is.tur && is.tur !== "normal" ? ` ${is.tur}` : ""}`} aria-labelledby="siradaki-baslik">
          <span className="siradaki-karo" aria-hidden="true"><Simge ad={is.simge ?? "isaret"} boyut={26} /></span>
          <div className="siradaki-govde">
            <span className="ust-yazi">Sıradaki işiniz</span>
            <h2 id="siradaki-baslik">{is.baslik}</h2>
            <p>{is.metin}</p>
          </div>
          {(is.dugme || ogrencide) && (
            <div className="siradaki-sag">
              {is.dugme && <DugmeBag href={is.dugme.adres} boyut="buyuk" sagSimge="ileri">{is.dugme.yazi}</DugmeBag>}
              {ogrencide && <SonTarih donem={donem} />}
            </div>
          )}
        </section>
      )}
      {!hata && (
        <Kart baslik="Başvuru adımları" aciklama="Tamamlanan adımlara tıklayarak geri dönebilirsiniz.">
          <AdimCubugu adimlar={ogrenciAdimlari(basvuru)} />
        </Kart>
      )}
      {basvuru && (
        <div className="izgara-2">
          <Kart baslik="Staj bilgileri" sag={degisebilir ? <Bag href={ADRESLER.gunler} className="sessiz kucuk">Değiştir</Bag> : undefined}>
            <dl className="ozet">
              <div><dt>İşyeri</dt><dd>{isyeri ?? "Henüz girilmedi"}</dd></div>
              <div><dt>Staj türü</dt><dd>Yaz stajı, {basvuru.kacinci_staj}. staj</dd></div>
              <div><dt>Başlama ve bitiş</dt><dd>{tamTarih(basvuru.baslangic)} – {tamTarih(basvuru.bitis)}</dd></div>
              <div><dt>Cumartesi</dt><dd>{basvuru.cumartesi ? "Çalışılıyor" : "Çalışılmıyor"}</dd></div>
              {basvuru.son_teslim && (
                <div><dt>Defter ve vlog için son gün</dt><dd>{tamTarihGun(basvuru.son_teslim)}</dd></div>
              )}
            </dl>
          </Kart>
          <Kart baslik="Belgeler ve onaylar">
            <ol className="adimlar">
              {adimlar(basvuru).map((a) => (
                <li key={a.ad}>
                  <div>
                    <div className="ad">{a.ad}</div>
                    <div className="ac">{a.aciklama}</div>
                  </div>
                  <Rozet renk={a.renk}>{a.rozet}</Rozet>
                </li>
              ))}
            </ol>
          </Kart>
        </div>
      )}
      <Telefon kullanici={kullanici} degisti={kullaniciDegisti} />
    </>
  );
}
