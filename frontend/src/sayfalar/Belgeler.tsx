// EK-1 ve EK-2 yükleme. Öğrenci formu Formlar ekranında doldurup indirir, imzalatıp kaşeletip burada yükler.
// Belge yüklenince sunucu belgede yazanları girilen bilgilerle karşılaştırır; ekran okuma bitene kadar kendini
// yeniler. Tutmayan alanda iki yol vardır: yeni belge yüklemek ya da "Formumda doğru yazıyor, yanlış okunmuş"
// demek (komisyona işaretli gider). Sistemden indirilmemiş eski belgelerde (form sürümü yok) eski düzeltme yolu kalır.
import { useId, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import { belgeAdresi, belgeYukle, duzeltmeYap, yanlisOkunmus, type Basvuru, type BelgeBilgisi, type Kontrol } from "../api";
import { gunSaat, okunur } from "../bicim";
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
      <span className="soluk">İmzalı ve kaşeli formu buraya sürükle ya da</span>
      <DosyaSec yazi={`${tur} dosyası seç`} yukle={yukle} ana devre={devre} />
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

/** Sistemde doldurulan formda belgede tutmayan alanlar: "Sistemde: X / Belgede: Y" ve "yanlış okunmuş". */
function Karsilastirma({ basvuru, tur, kontrol, koy, devre }: {
  basvuru: Basvuru; tur: BelgeTuru; kontrol: Kontrol; koy: (b: Basvuru) => void; devre: boolean;
}) {
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const belge = basvuru.belgeler[tur]!;
  const alanlar = kontrol.alanlar.filter((a) => a.belge === tur && belge.alanlar?.[a.alan]?.uyum);
  async function itiraz(alan: string) {
    setHata("");
    setBekle(true);
    try {
      koy(await yanlisOkunmus(basvuru.id, tur, alan));
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }
  return (
    <div className="karsilastirma">
      {alanlar.map((a) => {
        const d = belge.alanlar![a.alan];
        return (
          <div key={a.alan} className="karsilastirma-satiri">
            <div>
              <b>{a.etiket}</b>
              <dl>
                <div><dt>Sistemde:</dt><dd>{d.deger ? okunur(a.alan, d.deger) : "boş"}</dd></div>
                <div>
                  <dt>Belgede:</dt>
                  <dd>{d.uyum === "belirsiz" ? "net okunamadı" : d.belgede ? okunur(a.alan, d.belgede) : "boş"}</dd>
                </div>
              </dl>
            </div>
            {!devre && (
              <button type="button" className="ikincil kucuk" disabled={bekle} onClick={() => itiraz(a.alan)}
                aria-label={`${a.etiket}: formumda doğru yazıyor, yanlış okunmuş`}>
                Formumda doğru yazıyor, yanlış okunmuş
              </button>
            )}
          </div>
        );
      })}
      <p className="ipucu">
        "Yanlış okunmuş" dersen bilgi komisyona işaretli gider; komisyon belgene bakarak karar verir. Sistemdeki bilgi
        yanlışsa <Bag href={ADRESLER.formlar}>Formlar</Bag> ekranında düzeltip formu yeniden indir.
      </p>
      {hata && <p className="hata-yazi" role="alert">{hata}</p>}
    </div>
  );
}

function Sorun({ basvuru, tur, kontrol, yukle, koy, devre }: {
  basvuru: Basvuru; tur: BelgeTuru; kontrol: Kontrol; yukle: Yukleyici; koy: (b: Basvuru) => void; devre: boolean;
}) {
  const [acik, setAcik] = useState(false);
  const alanlar = kontrol.alanlar.filter((a) => a.belge === tur);
  const belge = basvuru.belgeler[tur];
  const dogrulama = !!belge?.dogrulama;
  const baslik = kontrol.no === 58 ? "Yüklediğin belge güncel form değil"
    : alanlar.length ? alanlar.map((a) => a.etiket).join(", ") : kontrol.aciklama;
  // Sistemde doldurulan formda bilgiler belgeden düzeltilmez; yalnızca imza ve kaşe için "formumda var" denir
  const yalnizIsaret = alanlar.length > 0 && alanlar.every((a) => belge?.isaretler?.[a.alan]);
  const duzeltilebilir = kontrol.duzeltilebilir && alanlar.length > 0 && kontrol.sonuc === "ogrenci_duzeltmeli"
    && (!dogrulama || yalnizIsaret) && kontrol.no !== 56;
  const formda = dogrulama && !yalnizIsaret && alanlar.length > 0 && kontrol.no !== 56;
  return (
    <Kutu
      renk="hata"
      baslik={baslik}
      sag={!acik ? (
        <div className="dugmeler">
          <DosyaSec yazi="Yeni belge yükle" yukle={yukle} ana devre={devre} />
          {(kontrol.no === 58 || formda) && !devre && (
            <Bag className="ikincil" href={ADRESLER.formlar}>{kontrol.no === 58 ? "Formu yeniden indir" : "Formlarda düzelt"}</Bag>
          )}
          {duzeltilebilir && (
            <button type="button" className="ikincil" onClick={() => setAcik(true)} disabled={devre}>
              Formumda doğru yazıyor, yanlış okunmuş
            </button>
          )}
        </div>
      ) : undefined}
    >
      {kontrol.no === 56 && dogrulama ? (
        <Karsilastirma basvuru={basvuru} tur={tur} kontrol={kontrol} koy={koy} devre={devre} />
      ) : (
        <p>{kontrol.mesaj ?? kontrol.aciklama}</p>
      )}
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
      const itiraz = belge.dogrulama && belge.alanlar?.[alan]?.itiraz;
      koy(await (itiraz ? yanlisOkunmus(basvuru.id, tur, alan, false) : duzeltmeYap(basvuru.id, tur, alan, null)));
    } catch (e) {
      setHata((e as Error).message);
    }
  }
  const yarisi = Math.ceil((alanlar.length + isaretler.length) / 2);
  const hepsi = [...alanlar, ...isaretler];
  return (
    <>
      {duzeltilen.length > 0 && (
        <Kutu renk="uyari" baslik={belge.dogrulama ? "\"Yanlış okunmuş\" dediğin bilgiler komisyona işaretli gidecek"
          : "Düzelttiğin bilgiler hocana işaretli gidecek"}>
          <ul>
            {duzeltilen.map(([k, a]) => (
              <li key={k}>
                {belge.dogrulama && belge.alanlar?.[k]?.itiraz
                  ? `${a.etiket}: sistemde "${a.deger ? okunur(k, a.deger) : "boş"}", belgede okunan "${a.okunan ? okunur(k, a.okunan) : "net değil"}"`
                  : `${a.etiket}: okunan "${a.okunan || "boş"}", senin yazdığın "${a.deger === "var" ? "Formumda var" : a.deger}"`}{" "}
                {!devre && <button type="button" className="baglanti" onClick={() => geriAl(k)}>Geri al</button>}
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
  // Bu belgenin sistemde doldurulan formu: indirilmiş ve bilgiler o günden beri değişmemiş olmalı
  const form = basvuru.formlar.find((f) => f.belge === tur);
  const formHazir = !!form && form.indirildi && !form.yeniden_indirilmeli;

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
              : "Formlar ekranında doldurup indirdiğin formu yazdır, işyerine imzalatıp kaşelet ve yükle. Taratılmış PDF ya da net bir fotoğraf olabilir."}
          </p>
          {!kilitli && formHazir && <Birakma tur={tur} yukle={yukle} devre={devre} />}
        </>
      )}

      {!kilitli && !formHazir && hal.tur !== "gerekmiyor" && (
        <Kutu renk={form?.yeniden_indirilmeli ? "uyari" : "bilgi"}
          baslik={form?.yeniden_indirilmeli ? "Bilgiler değişti, formu yeniden indirip imzalatman gerekiyor" : `Önce ${form?.tur ?? tur} formunu doldurup indir`}
          sag={<Bag className="dugme" href={ADRESLER.formlar}>{form?.indirildi ? "Formu yeniden indir" : "Formu doldur"}</Bag>}>
          <p>
            {form?.yeniden_indirilmeli
              ? "Formdaki bilgiler indirdiğinden sonra değişti. Güncel formu indirip imzalatarak yükle."
              : "Bilgilerini sistemde yazarsın, sistem resmi formu doldurur. İndirdiğin formu imzalatıp kaşelettikten sonra buraya yüklersin."}
          </p>
        </Kutu>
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

      {belge && hal.tur === "tamam" && !kilitli && formHazir && (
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
        Formlar ekranında doldurup indirdiğin, imzalı ve kaşeli formu yükle. Belge yüklenince sistemde yazdıklarınla
        karşılaştırılır; tutmayan bir şey varsa burada görürsün.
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
        <section className="kart" aria-labelledby="ek2-baslik">
          <div className="kart-basi">
            <h2 id="ek2-baslik">{BELGE_ADI["EK-2"]}</h2>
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
