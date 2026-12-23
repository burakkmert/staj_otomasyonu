// EK-3 onayı. Formlar sistemde doldurulduysa bilgiler girilenden gelir; sarı satır yüklenen belgede o bilginin
// girilenle tutmadığını (ya da net okunamadığını) gösterir: öğrenci yeni belge yükler ya da "yanlış okunmuş" der
// (komisyona işaretli gider). Eski belgelerde (form sistemde doldurulmadıysa) bilgiler belgeden okunur, sarı
// satırı öğrenci formuna bakıp yazar. Onay kutusu ve gönderme sunucuya sorulur.
import { useEffect, useId, useState, type FormEvent } from "react";
import { ApiHatasi, duzeltmeYap, ek3Getir, gonder, onayVer, yanlisOkunmus, type Basvuru, type Ek3, type Ek3Hucresi } from "../api";
import { gunSaat, okunur } from "../bicim";
import { OGRENCIDE } from "../durum";
import { useBasvuru } from "../kancalar";
import { Kutu, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag, git } from "../yonlendirme";

// TC, e-posta, IBAN gibi değerler satır sonunda bölünmez.
const BOLUNMEZ = new Set(["tc_kimlik_no", "eposta", "iban", "vergi_no", "telefon", "yetkili_telefon", "ogrenci_no"]);

function deger(h: Ek3Hucresi, d: string | null): string {
  if (!d) return "";
  if (h.alan === "cumartesi") return okunur(h.alan, d) === "Evet" ? "Dahil" : okunur(h.alan, d) === "Hayır" ? "Dahil değil" : d;
  return okunur(h.alan, d);
}

function Satir({ hucre, basvuruId, koy, kilitli, girilenden }: {
  hucre: Ek3Hucresi; basvuruId: number; koy: (b: Basvuru) => void; kilitli: boolean; girilenden: boolean;
}) {
  const [acik, setAcik] = useState(false);
  const [yeni, setYeni] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const girdi = useId();

  async function kaydet(d: string | null) {
    setHata("");
    setBekle(true);
    try {
      koy(await duzeltmeYap(basvuruId, hucre.belge, hucre.alan, d));
      setAcik(false);
      setYeni("");
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }
  const gonderForm = (e: FormEvent) => { e.preventDefault(); void kaydet(yeni.trim()); };

  async function itiraz(acik: boolean) {
    setHata("");
    setBekle(true);
    try {
      koy(await yanlisOkunmus(basvuruId, hucre.belge, hucre.alan, acik));
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  if (girilenden) {
    const belgede = hucre.okunan ? deger(hucre, hucre.okunan) : "net okunamadı";
    const goster = (
      <span className={BOLUNMEZ.has(hucre.alan) ? "bolunmez" : undefined}>
        {deger(hucre, hucre.deger) || <span className="soluk">Boş</span>}
      </span>
    );
    let not = null;
    let islem = null;
    if (!hucre.belge_hazir) {
      not = <span className="soluk"> · {hucre.belge} yüklenip okununca karşılaştırılır</span>;
    } else if (hucre.sari) {
      not = <span className="sari-not">Yüklediğin {hucre.belge}'de: {belgede}. Yeni belge yükle ya da formunda doğru yazıyorsa "yanlış okunmuş" de.</span>;
      islem = !kilitli && (
        <button type="button" className="ikincil kucuk" disabled={bekle} onClick={() => itiraz(true)}
          aria-label={`${hucre.baslik}: formumda doğru yazıyor, yanlış okunmuş`}>
          Yanlış okunmuş
        </button>
      );
    } else if (hucre.duzeltildi) {
      not = <span className="duzeltildi-not">Belgede okunan: {belgede}. "Yanlış okunmuş" dedin; komisyona işaretli gider.</span>;
      islem = !kilitli && (
        <button type="button" className="baglanti" disabled={bekle} onClick={() => itiraz(false)}
          aria-label={`${hucre.baslik} itirazını geri al`}>
          Geri al
        </button>
      );
    }
    return (
      <tr className={hucre.sari && !kilitli ? "sari" : undefined}>
        <th scope="row">{hucre.baslik}</th>
        <td className="deger">
          {hucre.sari && <span className="sari-not">Sistemde girdiğin:</span>}
          {goster}
          {not}
          {hata && <span className="hata-yazi" role="alert">{hata}</span>}
        </td>
        <td className="islem">{islem}</td>
      </tr>
    );
  }

  const form = (
    <form className="satir-form" onSubmit={gonderForm}>
      <input
        id={girdi}
        type="text"
        aria-label={hucre.baslik}
        value={yeni}
        maxLength={300}
        onChange={(e) => setYeni(e.target.value)}
        required
        autoFocus={!hucre.sari}
      />
      <button type="submit" className="dugme kucuk" disabled={bekle}>Kaydet</button>
      {!hucre.sari && (
        <button type="button" className="ikincil kucuk" onClick={() => { setAcik(false); setHata(""); }}>Vazgeç</button>
      )}
    </form>
  );

  let icerik;
  if (!hucre.belge_hazir) {
    icerik = <span className="soluk">{hucre.belge} okununca dolar</span>;
  } else if (hucre.sari && !kilitli) {
    icerik = (
      <>
        <span className="sari-not">Bu alan net okunamadı, formuna bakıp yaz</span>
        {form}
      </>
    );
  } else if (acik) {
    icerik = form;
  } else {
    icerik = (
      <>
        <span className={BOLUNMEZ.has(hucre.alan) ? "bolunmez" : undefined}>
          {deger(hucre, hucre.deger) || <span className="soluk">Boş</span>}
        </span>
        {hucre.duzeltildi && (
          <span className="duzeltildi-not">
            Okunan: {deger(hucre, hucre.okunan) || "boş"}. Düzelttin, hocana işaretli gider.
          </span>
        )}
      </>
    );
  }

  const islem = !hucre.belge_hazir || kilitli || hucre.sari || acik ? null : hucre.duzeltildi ? (
    <button type="button" className="baglanti" disabled={bekle} onClick={() => kaydet(null)}
      aria-label={`${hucre.baslik} düzeltmesini geri al`}>
      Geri al
    </button>
  ) : (
    <button type="button" className="ikincil kucuk" onClick={() => { setYeni(hucre.gizli ? "" : hucre.deger ?? ""); setAcik(true); }}
      aria-label={`${hucre.baslik} bilgisini düzelt`}>
      Düzelt
    </button>
  );

  return (
    <tr className={hucre.sari && !kilitli ? "sari" : undefined}>
      <th scope="row">{hucre.baslik}</th>
      <td className="deger">
        {icerik}
        {hata && <span className="hata-yazi" role="alert">{hata}</span>}
      </td>
      <td className="islem">{islem}</td>
    </tr>
  );
}

function Tablo({ baslik, hucreler, ...kalan }: {
  baslik: string; hucreler: Ek3Hucresi[]; basvuruId: number; koy: (b: Basvuru) => void; kilitli: boolean; girilenden: boolean;
}) {
  const id = useId();
  return (
    <section className="kart tablo" aria-labelledby={id}>
      <h2 id={id}>{baslik}</h2>
      <table className="ek3">
        <tbody>
          {hucreler.map((h) => <Satir key={h.sutun} hucre={h} {...kalan} />)}
        </tbody>
      </table>
    </section>
  );
}

export function Ek3Onayi() {
  const { basvuru, yukleniyor, hata, koy } = useBasvuru();
  const [ek3, setEk3] = useState<Ek3 | null>(null);
  const [ek3Hatasi, setEk3Hatasi] = useState("");
  const [islemHatasi, setIslemHatasi] = useState("");
  const [engeller, setEngeller] = useState<string[]>([]);
  const [bekle, setBekle] = useState(false);

  // Başvuru her değiştiğinde (düzeltme, onay) EK-3 yeniden alınır.
  useEffect(() => {
    if (!basvuru) return;
    let iptal = false;
    ek3Getir(basvuru.id)
      .then((e) => { if (!iptal) { setEk3(e); setEk3Hatasi(""); } })
      .catch((e: Error) => !iptal && setEk3Hatasi(e.message));
    return () => { iptal = true; };
  }, [basvuru]);

  if (yukleniyor) return <Yukleniyor />;
  if (hata) return <Kutu renk="hata" baslik="Başvurun yüklenemedi">{hata}</Kutu>;
  if (!basvuru) {
    return (
      <Kutu renk="bilgi" baslik="Henüz başvurun yok" sag={<Bag className="dugme" href={ADRESLER.gunler}>Yeni başvuru</Bag>}>
        <p>EK-3 onayı için önce staj günlerini seçip belgelerini yüklemelisin.</p>
      </Kutu>
    );
  }

  const kilitli = !OGRENCIDE.has(basvuru.durum);
  const b = basvuru;

  async function onayla(isaretli: boolean) {
    if (!isaretli || b.onay) return;
    setIslemHatasi("");
    setBekle(true);
    try {
      koy(await onayVer(b.id));
    } catch (e) {
      setIslemHatasi((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  async function gonderTikla() {
    setIslemHatasi("");
    setEngeller([]);
    setBekle(true);
    try {
      koy(await gonder(b.id));
      git(ADRESLER.sonuc);
    } catch (e) {
      setIslemHatasi((e as Error).message);
      const liste = e instanceof ApiHatasi && Array.isArray(e.ayrinti.engeller) ? (e.ayrinti.engeller as string[]) : [];
      setEngeller(liste);
    } finally {
      setBekle(false);
    }
  }

  // Onay kutusu dışındaki engeller (onay kutusunun kendi engeli kutunun yanında anlaşılıyor)
  const digerEngeller = b.engeller.filter((x) => !x.startsWith("EK-3'ü okuyup onay kutusunu"));
  const sariSayisi = ek3?.sari_alanlar.length ?? 0;
  const onaylanabilir = !kilitli && !!ek3?.tamam;

  return (
    <>
      <SayfaBasi baslik="EK-3 formunu kontrol et ve onayla">
        {ek3?.girilenden
          ? "EK-3'ü Formlar ekranında girdiğin bilgilerle doldurduk, SGK girişin bunlarla yapılacak. Sarı satırlarda "
            + "yüklediğin belgede başka bir şey yazıyor ya da net okunamadı. Bilgi yanlışsa Formlar ekranında düzeltip "
            + "formu yeniden indir."
          : "EK-3'ü EK-1 ve EK-2'den okuduğumuz bilgilerle doldurduk, SGK girişin bunlarla yapılacak. Sarı satırları "
            + "net okuyamadık, formuna bakıp sen yaz. Yanlış okunan varsa düzelt, hocan iki halini de görür. EK-1 ya da "
            + "EK-2'nin kendisi yanlışsa yenisini yükle."}
      </SayfaBasi>

      {kilitli && (
        <Kutu renk="uyari" baslik="Başvurun kilitli" sag={<Bag className="ikincil" href={ADRESLER.sonuc}>Başvurunun durumu</Bag>}>
          <p>Başvurunu gönderdin; EK-3 bilgilerini artık değiştiremezsin.</p>
        </Kutu>
      )}
      {ek3Hatasi && <Kutu renk="hata" baslik="EK-3 yüklenemedi">{ek3Hatasi}</Kutu>}
      {ek3 && !ek3.tamam && sariSayisi === 0 && !kilitli && (
        <Kutu renk="bilgi" baslik="EK-3 henüz hazır değil" sag={<Bag className="ikincil" href={ADRESLER.belgeler}>Belgelere git</Bag>}>
          <p>EK-1{ek3.ucretli ? " ve EK-2" : ""} okunup tamamlanınca bu bilgiler dolar ve onaylayabilirsin.</p>
        </Kutu>
      )}

      {!ek3 && !ek3Hatasi ? <Yukleniyor /> : ek3 && (
        <div className="iki-sutun">
          <div className="esit">
            <Tablo baslik="EK-3 öğrenci bilgileri" hucreler={ek3.ogrenci_bilgileri} basvuruId={b.id} koy={koy} kilitli={kilitli}
              girilenden={!!ek3.girilenden} />
          </div>
          <div className="esit">
            {ek3.isletme_bilgileri.length > 0 && (
              <Tablo baslik="EK-3 işletme bilgileri" hucreler={ek3.isletme_bilgileri} basvuruId={b.id} koy={koy} kilitli={kilitli}
                girilenden={!!ek3.girilenden} />
            )}
            {!kilitli && (
              <section className="kart" aria-labelledby="onay-baslik">
                <h2 id="onay-baslik">Onay ve gönderme</h2>
                {sariSayisi > 0 && (
                  <Kutu renk="uyari" baslik={ek3.girilenden ? `${sariSayisi} sarı alan belgeyle tutmuyor` : `${sariSayisi} sarı alan doldurulmadı`}>
                    <p>
                      {ek3.girilenden
                        ? "Yeni belge yükle ya da formunda doğru yazıyorsa sarı satırda \"Yanlış okunmuş\" de; sonra onaylayabilirsin."
                        : "Sarı satırları formuna bakıp doldurmadan onaylayamazsın."}
                    </p>
                  </Kutu>
                )}
                {b.onay_gerekli && (
                  <label className="onay-kutusu">
                    <input
                      type="checkbox"
                      checked={!!b.onay || bekle}
                      disabled={!onaylanabilir || !!b.onay || bekle}
                      onChange={(e) => onayla(e.target.checked)}
                    />
                    <span>
                      EK-3'ü okudum, onayladım
                      <small>
                        {b.onay
                          ? `${gunSaat(b.onay.zaman)} tarihinde onayladın. Sonradan EK-1 ya da EK-2'yi değiştirirsen yeniden onaylaman gerekir.`
                          : "Sonradan EK-1 ya da EK-2'yi değiştirirsen yeniden onaylaman gerekir."}
                      </small>
                    </span>
                  </label>
                )}
                {b.hocaya_isaretli && (
                  <Kutu renk="bilgi" baslik="Başvurun hocana işaretli gidecek">
                    <p>Düzelttiğin bilgiler ya da hocanın bakması gereken maddeler var; hocan bunları ayrıca görür.</p>
                  </Kutu>
                )}
                {(engeller.length > 0 || digerEngeller.length > 0) && (
                  <Kutu renk="hata" baslik="Gönderebilmek için">
                    <ul>{(engeller.length ? engeller : digerEngeller).map((x) => <li key={x}>{x}</li>)}</ul>
                  </Kutu>
                )}
                {islemHatasi && engeller.length === 0 && <Kutu renk="hata">{islemHatasi}</Kutu>}
                <button type="button" className="dugme" disabled={!b.gonderilebilir || bekle} onClick={gonderTikla}>
                  {bekle ? "Gönderiliyor…" : "Başvuruyu gönder"}
                </button>
              </section>
            )}
          </div>
        </div>
      )}
      <div className="alt-cubuk">
        <div className="dugmeler">
          <Bag href={ADRESLER.belgeler}>EK-1 ve EK-2'ye dön</Bag>
          {ek3?.girilenden && !kilitli && <Bag href={ADRESLER.formlar}>Formlardaki bilgileri değiştir</Bag>}
        </div>
      </div>
    </>
  );
}
