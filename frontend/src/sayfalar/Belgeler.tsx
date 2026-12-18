// EK-1 ve EK-2 yükleme. Belge yüklenince sunucu okur; ekran okuma bitene kadar kendini yeniler.
// Her alan hatasında iki yol vardır: yeni belge yüklemek ya da "yanlış okunmuş" deyip doğrusunu yazmak.
import { useId, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import { belgeAdresi, belgeYukle, bosFormAdresi, duzeltmeYap, type Basvuru, type BelgeBilgisi, type Kontrol } from "../api";
import { gunSaat, tamTarih } from "../bicim";
import { BELGE_ADI, belgeHali, belgeSorunlari, genelSorunlar, OGRENCIDE, type BelgeTuru } from "../durum";
import { useBasvuru } from "../kancalar";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

const KABUL = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";
const UYGUN = /\.(pdf|jpe?g|png)$/i;

// Okunduktan sonra özet olarak gösterilen alanlar (varsa)
const OZET_ALANLAR: Record<BelgeTuru, string[]> = {
  "EK-1": ["ad_soyad", "tc_kimlik_no", "isyeri_adi", "staj_baslama", "staj_bitis", "cumartesi", "ucret_aliyor_mu"],
  "EK-2": ["firma_adi", "vergi_no", "ucret", "iban"],
};
const BOLUNMEZ = new Set(["tc_kimlik_no", "eposta", "isyeri_eposta", "yetkili_eposta", "iban", "vergi_no"]);
// Komisyonun dolduracağı yer öğrenciye gösterilmez.
const GIZLI = new Set(["komisyon_onayi"]);
const TARIH_ALANLARI = new Set(["staj_baslama", "staj_bitis", "dogum_tarihi", "ogrenci_onay_tarihi"]);

/** Okunan değeri öğrencinin anlayacağı biçimde yazar: tarih, Evet/Hayır, Var/Yok. */
function okunur(alan: string, deger: string): string {
  if (TARIH_ALANLARI.has(alan) && /^\d{4}-\d{2}-\d{2}$/.test(deger)) return tamTarih(deger);
  const kucuk = deger.trim().toLocaleLowerCase("tr");
  if (kucuk === "e") return "Evet";
  if (kucuk === "h") return "Hayır";
  if (kucuk === "var") return "Var";
  if (kucuk === "yok") return "Yok";
  return deger;
}

type Yukleyici = (dosya: File) => Promise<void>;

/** Dosya seçme düğmesi. Görünen düğme bir label; içindeki gizli girdi klavyeyle de seçilir. */
function DosyaSec({ yazi, yukle, ana = false, devre = false }: { yazi: string; yukle: Yukleyici; ana?: boolean; devre?: boolean }) {
  function sec(e: ChangeEvent<HTMLInputElement>) {
    const dosya = e.target.files?.[0];
    e.target.value = "";
    if (dosya) void yukle(dosya);
  }
  return (
    <label className={`${ana ? "dugme" : "ikincil"} dosya-sec`} aria-disabled={devre || undefined}>
      {yazi}
      <input type="file" accept={KABUL} onChange={sec} disabled={devre} />
    </label>
  );
}

function Birakma({ tur, yukle, devre }: { tur: BelgeTuru; yukle: Yukleyici; devre: boolean }) {
  const [uzerinde, setUzerinde] = useState(false);
  function birak(e: DragEvent) {
    e.preventDefault();
    setUzerinde(false);
    const dosya = e.dataTransfer.files?.[0];
    if (dosya && !devre) void yukle(dosya);
  }
  return (
    <div
      className={`birakma${uzerinde ? " uzerinde" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setUzerinde(true); }}
      onDragLeave={() => setUzerinde(false)}
      onDrop={birak}
    >
      <span className="soluk">Dosyayı buraya sürükle ya da</span>
      <DosyaSec yazi={`${tur} dosyası seç`} yukle={yukle} ana devre={devre} />
      <a className="ikincil" href={bosFormAdresi(tur)} download>Boş formu indir</a>
    </div>
  );
}

/** "Yanlış okunmuş": öğrenci formundaki doğru değeri yazar; imza ve kaşe için "formumda var" der. */
function YanlisOkunmus({ basvuru, tur, kontrol, koy, kapat }: {
  basvuru: Basvuru; tur: BelgeTuru; kontrol: Kontrol; koy: (b: Basvuru) => void; kapat: () => void;
}) {
  const belge = basvuru.belgeler[tur]!;
  const alanlar = kontrol.alanlar.filter((a) => a.belge === tur);
  const [degerler, setDegerler] = useState<Record<string, string>>({});
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const kimlik = useId();

  async function kaydet(alan: string, deger: string) {
    setHata("");
    setBekle(true);
    try {
      koy(await duzeltmeYap(basvuru.id, tur, alan, deger));
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <div className="duzeltme">
      <p>
        Formunda doğru yazıyorsa okuma hatalıdır. Doğrusunu yaz; bu bilgi <b>hocana işaretli gider</b> ve
        hocan yüklediğin belgeye bakarak kontrol eder.
      </p>
      {alanlar.map((a) => {
        const isaret = belge.isaretler?.[a.alan];
        const okunan = isaret?.okunan ?? belge.alanlar?.[a.alan]?.okunan ?? null;
        if (isaret) {
          return (
            <div key={a.alan} className="dikey">
              <div><b>{a.etiket}</b> <span className="okunan">· okunan: {okunan ? okunur(a.alan, okunan) : "yok"}</span></div>
              <div className="dugmeler">
                <button type="button" className="dugme kucuk" disabled={bekle} onClick={() => kaydet(a.alan, "var")}>
                  Formumda var
                </button>
              </div>
            </div>
          );
        }
        const girdi = `${kimlik}-${a.alan}`;
        const gonder = (e: FormEvent) => { e.preventDefault(); void kaydet(a.alan, degerler[a.alan] ?? ""); };
        return (
          <form key={a.alan} onSubmit={gonder} className="dikey">
            <label htmlFor={girdi}>
              {a.etiket}: formunda yazan
              <span className="okunan">Okunan: {okunan ? okunur(a.alan, okunan) : "boş"}</span>
            </label>
            <div className="dugmeler">
              <input
                id={girdi}
                type="text"
                className="genis-girdi"
                maxLength={300}
                autoFocus={a === alanlar[0]}
                value={degerler[a.alan] ?? ""}
                onChange={(e) => setDegerler({ ...degerler, [a.alan]: e.target.value })}
                required
              />
              <button type="submit" className="dugme kucuk" disabled={bekle}>Kaydet</button>
            </div>
          </form>
        );
      })}
      {hata && <Kutu renk="hata">{hata}</Kutu>}
      <button type="button" className="baglanti" onClick={kapat}>Vazgeç</button>
    </div>
  );
}

function Sorun({ basvuru, tur, kontrol, yukle, koy, devre }: {
  basvuru: Basvuru; tur: BelgeTuru; kontrol: Kontrol; yukle: Yukleyici; koy: (b: Basvuru) => void; devre: boolean;
}) {
  const [acik, setAcik] = useState(false);
  const alanlar = kontrol.alanlar.filter((a) => a.belge === tur);
  const baslik = alanlar.length ? alanlar.map((a) => a.etiket).join(", ") : kontrol.aciklama;
  const duzeltilebilir = kontrol.duzeltilebilir && alanlar.length > 0 && kontrol.sonuc === "ogrenci_duzeltmeli";
  return (
    <Kutu
      renk="hata"
      baslik={baslik}
      sag={!acik ? (
        <div className="dugmeler">
          <DosyaSec yazi="Yeni belge yükle" yukle={yukle} ana devre={devre} />
          {duzeltilebilir && (
            <button type="button" className="ikincil" onClick={() => setAcik(true)} disabled={devre}>
              Formumda doğru yazıyor, yanlış okunmuş
            </button>
          )}
        </div>
      ) : undefined}
    >
      <p>{kontrol.mesaj ?? kontrol.aciklama}</p>
      {alanlar.some((a) => a.alan === "staj_baslama" || a.alan === "staj_bitis") && !devre && (
        <Bag href={ADRESLER.gunler}>Staj günlerini değiştir</Bag>
      )}
      {acik && <YanlisOkunmus basvuru={basvuru} tur={tur} kontrol={kontrol} koy={koy} kapat={() => setAcik(false)} />}
    </Kutu>
  );
}

function OkunanBilgiler({ basvuru, tur, belge, koy, devre }: {
  basvuru: Basvuru; tur: BelgeTuru; belge: BelgeBilgisi; koy: (b: Basvuru) => void; devre: boolean;
}) {
  const [hata, setHata] = useState("");
  const alanlar = OZET_ALANLAR[tur].filter((k) => belge.alanlar?.[k]).map((k) => [k, belge.alanlar![k]] as const);
  const isaretler = Object.entries(belge.isaretler ?? {}).filter(([k]) => !GIZLI.has(k));
  const duzeltilen = [...Object.entries(belge.alanlar ?? {}), ...isaretler].filter(([, a]) => a.duzeltildi);
  const satir = ([k, a]: readonly [string, { etiket: string; deger: string | null; duzeltildi: boolean }]) => (
    <div key={k}>
      <dt>{a.etiket}</dt>
      <dd className={BOLUNMEZ.has(k) ? "bolunmez" : undefined}>
        {a.deger ? okunur(k, a.deger) : <span className="soluk">Boş</span>}
        {a.duzeltildi && <span className="rozet uyari kenar">Düzelttin</span>}
      </dd>
    </div>
  );
  async function geriAl(alan: string) {
    setHata("");
    try {
      koy(await duzeltmeYap(basvuru.id, tur, alan, null));
    } catch (e) {
      setHata((e as Error).message);
    }
  }
  const yarisi = Math.ceil((alanlar.length + isaretler.length) / 2);
  const hepsi = [...alanlar, ...isaretler];
  return (
    <>
      {duzeltilen.length > 0 && (
        <Kutu renk="uyari" baslik="Düzelttiğin bilgiler hocana işaretli gidecek">
          <ul>
            {duzeltilen.map(([k, a]) => (
              <li key={k}>
                {a.etiket}: okunan "{a.okunan || "boş"}", senin yazdığın "{a.deger === "var" ? "Formumda var" : a.deger}"{" "}
                {!devre && <button type="button" className="baglanti" onClick={() => geriAl(k)}>Düzeltmeyi geri al</button>}
              </li>
            ))}
          </ul>
          {hata && <p className="hata-yazi">{hata}</p>}
        </Kutu>
      )}
      {hepsi.length > 0 && (
        <div className="alanlar">
          <dl>{hepsi.slice(0, yarisi).map(satir)}</dl>
          <dl>{hepsi.slice(yarisi).map(satir)}</dl>
        </div>
      )}
    </>
  );
}

function BelgeKarti({ basvuru, tur, koy, yenile, kilitli }: {
  basvuru: Basvuru; tur: BelgeTuru; koy: (b: Basvuru) => void; yenile: () => Promise<void>; kilitli: boolean;
}) {
  const [yukleniyor, setYukleniyor] = useState(false);
  const [hata, setHata] = useState("");
  const hal = belgeHali(basvuru, tur);
  const belge = basvuru.belgeler[tur];
  const baslikId = useId();
  const devre = kilitli || yukleniyor;

  async function yukle(dosya: File) {
    setHata("");
    if (!UYGUN.test(dosya.name)) {
      setHata("Bu dosya türü yüklenemez. Yalnızca PDF, JPG ya da PNG yükleyebilirsin.");
      return;
    }
    setYukleniyor(true);
    try {
      await belgeYukle(basvuru.id, tur, dosya);
      await yenile();
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setYukleniyor(false);
    }
  }

  return (
    <section className="kart" aria-labelledby={baslikId}>
      <div className="kart-basi">
        <h2 id={baslikId}>{BELGE_ADI[tur]}</h2>
        <Rozet renk={hal.renk}>{yukleniyor ? "Yükleniyor" : hal.rozet}</Rozet>
      </div>

      {hata && <Kutu renk="hata" baslik="Dosya yüklenemedi">{hata}</Kutu>}
      {yukleniyor && <Kutu renk="bilgi">Dosyan gönderiliyor…</Kutu>}

      {hal.tur === "gerekmiyor" && <p className="soluk">{hal.aciklama}</p>}

      {hal.tur === "yok" && (
        <>
          <p className="soluk">
            {tur === "EK-2"
              ? "EK-1'de ücret aldığını yazdığın için bu form da gerekiyor."
              : "Boş formu indir, staj günlerini yaz, işyerine imzalatıp yükle. PDF ya da net bir fotoğraf olabilir."}
          </p>
          {!kilitli && <Birakma tur={tur} yukle={yukle} devre={devre} />}
        </>
      )}

      {hal.tur === "okunuyor" && (
        <Kutu renk="bilgi" baslik="Belgen okunuyor">
          <p>Birkaç saniye içinde sonuç burada görünecek; sayfayı yenilemene gerek yok.</p>
        </Kutu>
      )}

      {hal.tur === "bekliyor" && (
        <Kutu renk="bilgi" baslik="Okuma bekliyor">
          <p>{hal.aciklama}</p>
          {belge?.sonraki_deneme && <p className="ipucu">Sonraki deneme: {gunSaat(belge.sonraki_deneme)}</p>}
        </Kutu>
      )}

      {hal.tur === "okunamadi" && (
        <Kutu renk="hata" baslik="Belge okunamadı" sag={!kilitli ? <DosyaSec yazi="Yeni belge yükle" yukle={yukle} ana devre={devre} /> : undefined}>
          {belge?.okunamama_nedenleri?.length ? (
            <ul>{belge.okunamama_nedenleri.map((n) => <li key={n}>{n}</li>)}</ul>
          ) : (
            <p>Belge okunamadı.</p>
          )}
          <p>Formun tamamı görünecek şekilde, net ve düz bir tarama ya da fotoğraf yükle.</p>
        </Kutu>
      )}

      {hal.tur === "hatali" && belgeSorunlari(basvuru, tur).map((k) => (
        <Sorun key={k.no} basvuru={basvuru} tur={tur} kontrol={k} yukle={yukle} koy={koy} devre={devre} />
      ))}

      {belge && belge.okuma_durumu === "okundu" && belge.okunabildi && (
        <OkunanBilgiler basvuru={basvuru} tur={tur} belge={belge} koy={koy} devre={kilitli} />
      )}

      {belge && (
        <div className="belge-alti">
          <span>{belge.ad ?? tur}, {gunSaat(belge.yukleme)}</span>
          <a href={belgeAdresi(belge.id)} target="_blank" rel="noopener">Yüklediğin belgeyi aç</a>
        </div>
      )}

      {belge && hal.tur === "tamam" && !kilitli && (
        <div className="dugmeler">
          <DosyaSec yazi="Başka bir dosya yükle" yukle={yukle} devre={devre} />
        </div>
      )}
    </section>
  );
}

export function Belgeler() {
  const { basvuru, yukleniyor, hata, yenile, koy } = useBasvuru();
  if (yukleniyor) return <Yukleniyor />;
  if (hata) return <Kutu renk="hata" baslik="Başvurun yüklenemedi">{hata}</Kutu>;
  if (!basvuru) {
    return (
      <>
        <SayfaBasi baslik="EK-1 ve EK-2 formlarını yükle" />
        <Kutu renk="bilgi" baslik="Önce staj günlerini seç" sag={<Bag className="dugme" href={ADRESLER.gunler}>Staj günlerini seç</Bag>}>
          <p>Belge yükleyebilmek için önce başvurunu başlatman gerekiyor.</p>
        </Kutu>
      </>
    );
  }
  const kilitli = !OGRENCIDE.has(basvuru.durum);
  const genel = genelSorunlar(basvuru);
  const ek2Goster = basvuru.ek2_gerekli || basvuru.belgeler["EK-2"] !== null;

  return (
    <>
      <SayfaBasi baslik="EK-1 ve EK-2 formlarını yükle">
        PDF ya da net çekilmiş bir fotoğraf yükleyebilirsin. Belge yüklenince okunur, eksik varsa burada görürsün.
      </SayfaBasi>
      {kilitli && (
        <Kutu renk="uyari" baslik="Başvurun kilitli">
          <p>Başvurunu gönderdin; belgeleri artık değiştiremezsin.</p>
        </Kutu>
      )}
      {genel.map((k) => (
        <Kutu key={k.no} renk="uyari" baslik="Başvurun şu an gönderilemez">
          <p>{k.mesaj ?? k.aciklama}</p>
        </Kutu>
      ))}
      <BelgeKarti basvuru={basvuru} tur="EK-1" koy={koy} yenile={yenile} kilitli={kilitli} />
      {ek2Goster ? (
        <BelgeKarti basvuru={basvuru} tur="EK-2" koy={koy} yenile={yenile} kilitli={kilitli} />
      ) : (
        <section className="kart">
          <div className="kart-basi">
            <h2>{BELGE_ADI["EK-2"]}</h2>
            <Rozet renk="sade">{belgeHali(basvuru, "EK-2").rozet}</Rozet>
          </div>
          <p className="soluk">{belgeHali(basvuru, "EK-2").aciklama}</p>
        </section>
      )}
      <div className="alt-cubuk">
        <p className="soluk">EK-1 ve EK-2 tamamlanınca EK-3 onayı açılır.</p>
        <Bag className="ikincil" href={ADRESLER.anaSayfa}>Ana sayfaya dön</Bag>
      </div>
    </>
  );
}
