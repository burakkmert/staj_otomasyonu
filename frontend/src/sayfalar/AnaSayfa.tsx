// Öğrencinin ana sayfası: sıradaki iş, başvurunun beş adımı, staj özeti, telefon.
import { useState, type FormEvent, type ReactNode } from "react";
import { telefonDegistir, type Basvuru, type Donem, type Kullanici } from "../api";
import { gunAyHafta, gunSaat, tamTarih, tamTarihGun } from "../bicim";
import { BELGE_ADI, bekleyenIzin, belgeHali, belgeSorunlari, genelSorunlar, OGRENCIDE, reddedilenIzin, type BelgeTuru, type Renk } from "../durum";
import { useBasvuru } from "../kancalar";
import { Kutu, Rozet, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

type Is = { baslik: string; metin: ReactNode; dugme?: { yazi: string; adres: string } };

function kapanisCumlesi(donem: Donem | null): string {
  if (!donem) return "";
  if (donem.acik && donem.kalan_gun !== null) {
    const kalan = donem.kalan_gun === 0 ? "bugün son gün" : `${donem.kalan_gun} günün var`;
    return ` Başvurular ${gunAyHafta(donem.kapanis)} kapanıyor, ${kalan}.`;
  }
  return "";
}

/** Öğrencinin şimdi yapması gereken tek iş. */
function siradakiIs(b: Basvuru | null, donem: Donem | null): Is {
  const kapanis = kapanisCumlesi(donem);
  if (!b) {
    return {
      baslik: "Staj başvurunu başlat",
      metin: `Önce staj günlerini seç; bitiş gününü sistem hesaplar.${kapanis}`,
      dugme: { yazi: "Yeni başvuru", adres: ADRESLER.gunler },
    };
  }
  if (!OGRENCIDE.has(b.durum)) {
    return {
      baslik: b.siradaki_adim ?? `Başvurun: ${b.durum_metni}`,
      metin: b.gonderim_zamani
        ? `Başvurunu ${gunSaat(b.gonderim_zamani)} tarihinde gönderdin. Artık değişiklik yapamazsın.`
        : "Başvurun hocanda. Artık değişiklik yapamazsın.",
      dugme: { yazi: "Başvurunun durumu", adres: ADRESLER.sonuc },
    };
  }
  const belgelere = { yazi: "Belgelere git", adres: ADRESLER.belgeler };
  for (const tur of ["EK-1", "EK-2"] as BelgeTuru[]) {
    const hal = belgeHali(b, tur);
    if (hal.tur === "yok") {
      return {
        baslik: `${tur} formunu yükle`,
        metin: tur === "EK-1"
          ? `Boş formu indir, staj günlerini yaz, işyerine imzalatıp yükle.${kapanis}`
          : `EK-1'de ücret aldığın yazıyor; EK-2 ücret formunu da yüklemen gerekiyor.${kapanis}`,
        dugme: { ...belgelere, yazi: `${tur} yükle` },
      };
    }
    if (hal.tur === "okunamadi") {
      return { baslik: `${tur} okunamadı`, metin: `Yeni ve daha net bir dosya yüklemen gerekiyor.${kapanis}`, dugme: { ...belgelere, yazi: "Yeni belge yükle" } };
    }
    if (hal.tur === "hatali") {
      const sorunlar = belgeSorunlari(b, tur);
      return {
        baslik: sorunlar.length === 1 ? `${tur} formunda bir sorun var` : `${tur} formunda ${sorunlar.length} sorun var`,
        metin: sorunlar.length === 1
          ? `${sorunlar[0].mesaj ?? sorunlar[0].aciklama}${kapanis}`
          : `Bakman gereken bilgiler: ${[...new Set(sorunlar.flatMap((k) => k.alanlar.length ? k.alanlar.map((x) => x.etiket) : [k.aciklama]))].join(", ")}.${kapanis}`,
        dugme: { ...belgelere, yazi: "Sorunu gör" },
      };
    }
  }
  for (const tur of ["EK-1", "EK-2"] as BelgeTuru[]) {
    const hal = belgeHali(b, tur);
    if (hal.tur === "okunuyor") return { baslik: `${tur} okunuyor`, metin: "Birkaç saniye içinde sonuç burada görünecek." };
    if (hal.tur === "bekliyor") return { baslik: `${tur} okunmayı bekliyor`, metin: hal.aciklama };
  }
  if (reddedilenIzin(b)) {
    return {
      baslik: "Seçtiğin gün için izin verilmedi",
      metin: "Pazartesi başlayan bir gün seç ya da hocanla görüş.",
      dugme: { yazi: "Staj günlerini değiştir", adres: ADRESLER.gunler },
    };
  }
  if (bekleyenIzin(b)) {
    return {
      baslik: "Hocanın iznini bekliyorsun",
      metin: `Stajın ${gunAyHafta(b.baslangic)} başlıyor. Pazartesi dışı gün için hocana izin isteği gitti; cevap gelince burada görürsün.`,
    };
  }
  const genel = genelSorunlar(b);
  if (genel.length) return { baslik: "Başvurun şu an gönderilemez", metin: genel[0].mesaj ?? genel[0].aciklama };
  if (b.onay || !b.onay_gerekli) {
    return {
      baslik: "Başvurunu gönder",
      metin: `EK-3'ü onayladın. Son adım başvurunu göndermek.${kapanis}`,
      dugme: { yazi: "EK-3'e git", adres: ADRESLER.ek3 },
    };
  }
  return {
    baslik: "Belgelerin tamam",
    metin: `Sıradaki adım EK-3 bilgilerini kontrol edip onaylamak.${kapanis}`,
    dugme: { yazi: "EK-3'ü kontrol et", adres: ADRESLER.ek3 },
  };
}

type Adim = { ad: string; aciklama: string; rozet: string; renk: Renk };

function adimlar(b: Basvuru): Adim[] {
  const izin = bekleyenIzin(b);
  const red = reddedilenIzin(b);
  const gunler: Adim = {
    ad: "Staj günleri",
    aciklama: `${gunAyHafta(b.baslangic)} – ${gunAyHafta(b.bitis)}`,
    ...(red ? { rozet: "İzin verilmedi", renk: "hata" as Renk }
      : izin ? { rozet: "İzin bekleniyor", renk: "uyari" as Renk }
      : { rozet: "Tamam", renk: "tamam" as Renk }),
  };
  const belge = (tur: BelgeTuru): Adim => {
    const h = belgeHali(b, tur);
    return { ad: BELGE_ADI[tur], aciklama: h.aciklama, rozet: h.rozet, renk: h.renk };
  };
  const gitti = !OGRENCIDE.has(b.durum);
  const belgelerTamam = belgeHali(b, "EK-1").tur === "tamam"
    && ["tamam", "gerekmiyor"].includes(belgeHali(b, "EK-2").tur);
  const ek3: Adim = b.onay || gitti
    ? { ad: "EK-3 bilgi onayı", aciklama: "Onayladın", rozet: "Tamam", renk: "tamam" }
    : belgelerTamam
      ? { ad: "EK-3 bilgi onayı", aciklama: "Bilgileri kontrol edip onayla, sonra başvurunu gönder.", rozet: "Onay bekliyor", renk: "uyari" }
      : { ad: "EK-3 bilgi onayı", aciklama: "Belgeler tamamlanınca açılır; onaylayınca başvurunu gönderirsin.", rozet: "Sırada", renk: "sade" };
  const hocaRozet: Record<string, [string, Renk]> = {
    komisyonda: ["İnceleniyor", "bilgi"],
    duzeltme_istendi: ["Düzeltme istendi", "hata"],
    reddedildi: ["Reddedildi", "hata"],
  };
  const [rozet, renk] = hocaRozet[b.durum] ?? (gitti ? [b.durum_metni, "tamam"] : ["Sırada", "sade"]);
  return [gunler, belge("EK-1"), belge("EK-2"), ek3,
    { ad: "Hoca onayı", aciklama: "Gönderdikten sonra hocan inceler.", rozet, renk: renk as Renk }];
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
      setMesaj("Telefon numaran kaydedildi.");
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
      </dl>
      {mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}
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
      <p className="ipucu">Ad soyad ve öğrenci numarası değiştirilemez; düzeltme için komisyon başkanına başvur.</p>
    </section>
  );
}

export function AnaSayfa({ kullanici, kullaniciDegisti }: { kullanici: Kullanici; kullaniciDegisti: (k: Kullanici) => void }) {
  const { donem, donemHatasi, basvuru, yukleniyor, hata } = useBasvuru();
  if (yukleniyor) return <Yukleniyor />;

  const is = siradakiIs(basvuru, donem);
  const isyeri = basvuru?.belgeler["EK-1"]?.alanlar?.isyeri_adi?.deger;
  const degisebilir = basvuru && OGRENCIDE.has(basvuru.durum);

  return (
    <>
      {hata && <Kutu renk="hata" baslik="Başvurun yüklenemedi">{hata}</Kutu>}
      {donemHatasi && <Kutu renk="uyari" baslik="Başvuru dönemi bilgisi alınamadı">{donemHatasi}</Kutu>}
      {donem && !donem.acik && (
        <Kutu renk="uyari" baslik="Başvuru dönemi kapalı">
          <p>
            {donem.acilis
              ? `${donem.yil} yaz stajı başvuruları ${tamTarih(donem.acilis)} – ${tamTarih(donem.kapanis)} arasında alınır.`
              : `${donem.yil} yaz stajı başvurularının açılış tarihi henüz belli değil.`}{" "}
            Başvurunu hazırlayabilirsin ama dönem açık değilken gönderemezsin.
          </p>
        </Kutu>
      )}
      {!hata && (
        <section className="siradaki" aria-labelledby="siradaki-baslik">
          <div>
            <h1 id="siradaki-baslik">{is.baslik}</h1>
            <p>{is.metin}</p>
          </div>
          {is.dugme && <Bag className="dugme" href={is.dugme.adres}>{is.dugme.yazi}</Bag>}
        </section>
      )}
      {basvuru && (
        <div className="iki-sutun">
          <section className="kart genis" aria-labelledby="adimlar-baslik">
            <h2 id="adimlar-baslik">Başvurun</h2>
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
          </section>
          <aside className="dar">
            <section className="kart" aria-labelledby="staj-baslik">
              <h2 id="staj-baslik">Stajın</h2>
              <dl className="ozet">
                <div><dt>Tür</dt><dd>Yaz stajı, {basvuru.kacinci_staj}. staj</dd></div>
                {isyeri && <div><dt>İşyeri</dt><dd>{isyeri}</dd></div>}
                <div><dt>Başlama ve bitiş</dt><dd>{tamTarih(basvuru.baslangic)} – {tamTarih(basvuru.bitis)}</dd></div>
                <div><dt>Cumartesi</dt><dd>{basvuru.cumartesi ? "Çalışılıyor" : "Çalışılmıyor"}</dd></div>
                <div><dt>Durum</dt><dd>{basvuru.durum_metni}</dd></div>
                {basvuru.son_teslim && (
                  <div><dt>Defter ve vlog için son gün</dt><dd>{tamTarihGun(basvuru.son_teslim)}</dd></div>
                )}
              </dl>
              {degisebilir && <Bag href={ADRESLER.gunler}>Staj günlerini değiştir</Bag>}
            </section>
            <Telefon kullanici={kullanici} degisti={kullaniciDegisti} />
          </aside>
        </div>
      )}
      {!basvuru && !hata && <Telefon kullanici={kullanici} degisti={kullaniciDegisti} />}
    </>
  );
}
