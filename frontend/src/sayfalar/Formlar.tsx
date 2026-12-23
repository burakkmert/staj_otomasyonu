// Formlar: öğrenci EK-1'i (dönem içinde EK-1A) ve ücret alıyorsa EK-2'yi burada doldurur. Ekran resmi
// formun bölümlerine ayrılır: solda bölümler, sağda o an doldurulan tek bölüm, altta "Formları indir".
// Hesaptan ve staj günlerinden gelen alanlar kilitlidir. Yazılanlar biraz bekleyince kendiliğinden kaydedilir
// (taslak), sunucu her alanı denetler; hatalı alan varken form indirilemez. İndirilen PDF resmi şablonun
// doldurulmuş hâlidir: öğrenci imzalatıp kaşeletip yükler.
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { formGetir, formIndir, formKaydet, type Basvuru, type FormAlani, type FormEkrani, type FormOzeti } from "../api";
import { suankiAdim } from "../adimlar";
import { Dugme, DugmeBag } from "../bilesenler/Dugme";
import { Kart } from "../bilesenler/Kart";
import { Simge } from "../bilesenler/Simge";
import { useTost } from "../bilesenler/Tost";
import { Uyari } from "../bilesenler/Uyari";
import { gunAyHafta, okunur } from "../bicim";
import { OGRENCIDE } from "../durum";
import { useBasvuru } from "../kancalar";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER } from "../yonlendirme";

const GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
const BEKLEME_MS = 700;

/** "EK-1'i", "EK-1A'yı", "EK-2'yi" */
const ekiyle = (tur: string) => `${tur}'${tur === "EK-1" ? "i" : tur === "EK-1A" ? "yı" : "yi"}`;

const GIRDI_TURU: Record<string, { type: string; inputMode?: "numeric" | "tel" | "email" | "decimal"; autoComplete?: string }> = {
  tarih: { type: "date" },
  eposta: { type: "email", inputMode: "email" },
  telefon: { type: "tel", inputMode: "tel" },
  cep: { type: "tel", inputMode: "tel", autoComplete: "tel" },
  sayi: { type: "text", inputMode: "numeric" },
  tc: { type: "text", inputMode: "numeric" },
  vergi: { type: "text", inputMode: "numeric" },
  sgk: { type: "text", inputMode: "numeric" },
  tutar: { type: "text", inputMode: "decimal" },
};

/** Kilitli alanın ekranda görünen hâli */
function kilitliDeger(a: FormAlani): string {
  if (!a.deger) return "—";
  if (a.tur === "tarih") return okunur("staj_baslama", a.deger);
  if (a.tur === "eh") return okunur(a.anahtar, a.deger);
  return a.deger;
}

function Alan({ alan, deger, hata, goster, kilitli, degis, ayril }: {
  alan: FormAlani; deger: string; hata?: string; goster: boolean; kilitli: boolean;
  degis: (deger: string) => void; ayril: () => void;
}) {
  const id = useId();
  const notId = `${id}-not`;
  const hataId = `${id}-hata`;
  const hataVar = goster && !!hata;
  const tarif = [alan.not || alan.kaynak ? notId : "", hataVar ? hataId : ""].filter(Boolean).join(" ") || undefined;
  const etiket = (
    <span>
      {alan.etiket}
      {!alan.zorunlu && !alan.kilitli && <span className="istege"> (boş bırakılabilir)</span>}
    </span>
  );
  const alti = (
    <>
      {(alan.not || alan.kaynak) && (
        <span id={notId} className="ipucu">{alan.kilitli ? alan.kaynak : alan.not}</span>
      )}
      {hataVar && <span id={hataId} className="hata-yazi"><Simge ad="hata" boyut={16} /><span>{hata}</span></span>}
    </>
  );

  if (alan.kilitli || kilitli) {
    return (
      <div className="form-alani">
        <label htmlFor={id}>{alan.etiket}</label>
        <input id={id} type="text" readOnly value={alan.kilitli ? kilitliDeger(alan) : (alan.tur === "eh" ? okunur(alan.anahtar, deger) : deger)}
          className="kilitli-girdi" aria-describedby={tarif} />
        {alti}
      </div>
    );
  }

  if (alan.tur === "eh") {
    return (
      <fieldset className="form-alani" aria-describedby={tarif} aria-invalid={hataVar || undefined}>
        <legend>{etiket}</legend>
        <div className="secenekler">
          {[["E", "Evet"], ["H", "Hayır"]].map(([d, yazi]) => (
            <label key={d} className="secenek">
              <input type="radio" name={id} value={d} checked={deger === d}
                onChange={() => degis(d)} onBlur={ayril} />
              {yazi}
            </label>
          ))}
        </div>
        {alti}
      </fieldset>
    );
  }

  if (alan.tur === "gunler") {
    const secili = new Set(deger.split(",").map((g) => g.trim()).filter(Boolean));
    const sec = (gun: string, acik: boolean) => {
      const yeni = new Set(secili);
      if (acik) yeni.add(gun); else yeni.delete(gun);
      degis(GUNLER.filter((g) => yeni.has(g)).join(", "));
    };
    return (
      <fieldset className="form-alani genis" aria-describedby={tarif} aria-invalid={hataVar || undefined}>
        <legend>{etiket}</legend>
        <div className="secenekler">
          {GUNLER.map((g) => (
            <label key={g} className="secenek">
              <input type="checkbox" checked={secili.has(g)} onChange={(e) => sec(g, e.target.checked)} onBlur={ayril} />
              {g}
            </label>
          ))}
        </div>
        {alti}
      </fieldset>
    );
  }

  const tur = GIRDI_TURU[alan.tur] ?? { type: "text" };
  const uzun = ["onceki_stajlar", "firma_adresi", "isyeri_adi", "muhendis_alani"].includes(alan.anahtar);
  return (
    <div className={`form-alani${uzun ? " genis" : ""}`}>
      <label htmlFor={id}>{etiket}</label>
      <input
        id={id}
        type={tur.type}
        inputMode={tur.inputMode}
        autoComplete={tur.autoComplete ?? "off"}
        maxLength={alan.tur === "tc" ? 11 : 200}
        value={deger}
        onChange={(e) => degis(e.target.value)}
        onBlur={ayril}
        aria-invalid={hataVar || undefined}
        aria-required={alan.zorunlu || undefined}
        aria-describedby={tarif}
      />
      {alti}
    </div>
  );
}

type KayitHali = "" | "bekliyor" | "kaydediliyor" | "kaydedildi";

/** Bir formun ekrandaki durumu: sunucudan gelen form, yazılan değerler, kayıt ve indirme. */
type FormDurumu = {
  ozet: FormOzeti;
  ekran: FormEkrani | null;
  degerler: Record<string, string>;
  kayit: KayitHali;
  hata: string;
  indiriliyor: boolean;
  hepsiniGoster: boolean;
  /** Alanın hatası gösterilsin mi (dokunuldu ya da dolu, ve yazılan değer sunucuya ulaştı) */
  goster: (a: FormAlani) => boolean;
  degis: (anahtar: string, deger: string) => void;
  ayril: (anahtar: string) => void;
  indir: () => Promise<boolean>;
};

function useFormDurumu(basvuru: Basvuru | null, ozet: FormOzeti | null, degisti: () => Promise<void>): FormDurumu | null {
  const tur = ozet?.tur;
  const basvuruId = basvuru?.id;
  const [ekran, setEkran] = useState<FormEkrani | null>(null);
  const [degerler, setDegerler] = useState<Record<string, string>>({});
  const [dokunulan, setDokunulan] = useState<Set<string>>(new Set());
  const [hepsiniGoster, setHepsiniGoster] = useState(false);
  const [kayit, setKayit] = useState<KayitHali>("");
  const [hata, setHata] = useState("");
  const [indiriliyor, setIndiriliyor] = useState(false);
  const zamanlayici = useRef<number>(undefined);
  const sira = useRef(0);
  const sonDegerler = useRef<Record<string, string>>({});
  // Fare basılıyken bir alandan çıkılırsa (başka bir alana tıklanırken) hata yazısı tıklama bitince
  // gösterilir: yazı hemen çıksa sayfa kayar, tıklama hedefini ıskalar.
  const basili = useRef(false);
  const bekleyenler = useRef<string[]>([]);

  useEffect(() => {
    const bas = () => { basili.current = true; };
    const birak = () => {
      basili.current = false;
      window.setTimeout(() => {
        const liste = bekleyenler.current;
        bekleyenler.current = [];
        if (liste.length) setDokunulan((d) => new Set([...d, ...liste]));
      }, 0);
    };
    window.addEventListener("pointerdown", bas, true);
    window.addEventListener("pointerup", birak, true);
    window.addEventListener("pointercancel", birak, true);
    return () => {
      window.removeEventListener("pointerdown", bas, true);
      window.removeEventListener("pointerup", birak, true);
      window.removeEventListener("pointercancel", birak, true);
    };
  }, []);

  useEffect(() => {
    if (!basvuruId || !tur) { setEkran(null); return; }
    let iptal = false;
    formGetir(basvuruId, tur)
      .then((e) => {
        if (iptal) return;
        setEkran(e);
        const ilk = Object.fromEntries(e.alanlar.map((a) => [a.anahtar, a.deger ?? ""]));
        setDegerler(ilk);
        sonDegerler.current = ilk;
      })
      .catch((e: Error) => !iptal && setHata(e.message));
    return () => { iptal = true; window.clearTimeout(zamanlayici.current); };
  }, [basvuruId, tur]);

  const kaydet = useCallback(async () => {
    window.clearTimeout(zamanlayici.current);
    if (!ekran || !basvuruId || !tur) return;
    const benim = ++sira.current;
    const yazilan = Object.fromEntries(ekran.alanlar.filter((a) => !a.kilitli)
      .map((a) => [a.anahtar, sonDegerler.current[a.anahtar] ?? ""]));
    setKayit("kaydediliyor");
    try {
      const yeni = await formKaydet(basvuruId, tur, yazilan);
      if (benim !== sira.current) return;          // arada yeni bir kayıt başladı
      setEkran(yeni);
      setHata("");
      setKayit("kaydedildi");
      await degisti();
    } catch (e) {
      if (benim === sira.current) {
        setHata((e as Error).message);
        setKayit("");
      }
    }
  }, [basvuruId, ekran, tur, degisti]);

  if (!ozet || !basvuruId || !tur) return null;

  function degis(anahtar: string, deger: string) {
    const yeni = { ...sonDegerler.current, [anahtar]: deger };
    sonDegerler.current = yeni;
    setDegerler(yeni);
    setKayit("bekliyor");
    window.clearTimeout(zamanlayici.current);
    zamanlayici.current = window.setTimeout(() => void kaydet(), BEKLEME_MS);
  }

  function ayril(anahtar: string) {
    if (basili.current) bekleyenler.current.push(anahtar);
    else setDokunulan((d) => (d.has(anahtar) ? d : new Set(d).add(anahtar)));
    if (kayit === "bekliyor") void kaydet();
  }

  /** İndirir; form indirilemiyorsa bütün hataları gösterir ve false döner. */
  async function indir(): Promise<boolean> {
    if (!ekran || !basvuruId || !tur) return false;
    setHepsiniGoster(true);
    if (!ekran.indirilebilir) return false;
    setHata("");
    setIndiriliyor(true);
    try {
      await formIndir(basvuruId, tur, ekran.dosya_adi);
      setEkran(await formGetir(basvuruId, tur));
      await degisti();
      return true;
    } catch (e) {
      setHata((e as Error).message);
      return false;
    } finally {
      setIndiriliyor(false);
    }
  }

  // Sunucunun denetlediği değerler: alanın değeri bundan farklıysa (yazılıyor) eski hata gösterilmez
  const kayitli = Object.fromEntries((ekran?.alanlar ?? []).map((a) => [a.anahtar, a.deger ?? ""]));
  const goster = (a: FormAlani) => (hepsiniGoster || dokunulan.has(a.anahtar) || !!degerler[a.anahtar])
    && (degerler[a.anahtar] ?? "").trim() === (kayitli[a.anahtar] ?? "").trim();

  return { ozet, ekran, degerler, kayit, hata, indiriliyor, hepsiniGoster, goster, degis, ayril, indir };
}

type Bolum = { anahtar: string; ad: string; form: FormDurumu; alanlar: FormAlani[] };

/** Bölümün durumu: sol menüde ve bölüm kartının başında görünür. */
function bolumDurumu(b: Bolum) {
  const yazilan = b.alanlar.filter((a) => !a.kilitli);
  const hatalar = b.form.ekran?.hatalar ?? {};
  const dolu = (a: FormAlani) => !!(b.form.degerler[a.anahtar] ?? "").trim();
  const tamam = yazilan.filter((a) => !hatalar[a.anahtar] && (dolu(a) || !a.zorunlu)).length;
  const duzeltilecek = yazilan.filter((a) => hatalar[a.anahtar] && (dolu(a) || b.form.hepsiniGoster)).length;
  const baslanmadi = yazilan.length > 0 && !yazilan.some(dolu);
  return { toplam: yazilan.length, tamam, duzeltilecek, baslanmadi };
}

function BolumMenusu({ bolumler, aktif, sec }: { bolumler: Bolum[]; aktif: string; sec: (anahtar: string) => void }) {
  const formlar = [...new Set(bolumler.map((b) => b.form))];
  return (
    <nav className="bolum-menusu" aria-label="Form bölümleri">
      {formlar.map((f) => (
        <div key={f.ozet.tur}>
          <h2>{f.ozet.tur} {f.ekran?.ad}</h2>
          <ol>
            {bolumler.filter((b) => b.form === f).map((b) => {
              const d = bolumDurumu(b);
              const hali = d.duzeltilecek ? "hata" : d.tamam === d.toplam ? "tamam" : "";
              const alt = d.duzeltilecek ? `${d.duzeltilecek} alan düzeltilecek`
                : d.tamam === d.toplam ? "Tamam" : d.baslanmadi ? "Henüz başlanmadı" : `${d.tamam} / ${d.toplam} alan tamam`;
              const sira = bolumler.indexOf(b) + 1;
              return (
                <li key={b.anahtar}>
                  <button type="button" className="bolum-dugme" aria-current={b.anahtar === aktif ? "step" : undefined} onClick={() => sec(b.anahtar)}>
                    <span className={`bolum-rozet ${hali}`} aria-hidden="true">
                      {hali === "tamam" ? <Simge ad="isaret" boyut={14} kalinlik={3} /> : hali === "hata" ? "!" : sira}
                    </span>
                    <span>
                      {b.ad}
                      <small className={hali}>{alt}</small>
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
      ))}
    </nav>
  );
}

function BolumKarti({ bolum, onceki, sonraki, kilitli, git }: {
  bolum: Bolum; onceki?: Bolum; sonraki?: Bolum; kilitli: boolean; git: (anahtar: string) => void;
}) {
  const baslikId = useId();
  const f = bolum.form;
  const d = bolumDurumu(bolum);
  const hatalar = f.ekran?.hatalar ?? {};
  return (
    <section className="kart form-bolum-kart" aria-labelledby={baslikId}>
      <div className="kart-basi">
        <div className="kart-basi-yazi">
          <span className="ust-yazi">{f.ozet.tur} {f.ekran?.ad}</span>
          <h2 id={`${baslikId}-ad`}>{bolum.ad}</h2>
        </div>
        {d.toplam > 0 && (
          <div className="bolum-ilerleme">
            <span>{d.tamam} / {d.toplam} alan tamam</span>
            <div className="ilerleme" aria-hidden="true"><span style={{ width: `${Math.round((d.tamam / d.toplam) * 100)}%` }} /></div>
          </div>
        )}
      </div>
      <fieldset className="form-bolumu" aria-labelledby={`${baslikId}-ad`}>
        <span id={baslikId} className="gorunmez">{bolum.ad}</span>
        <div className="form-alanlari">
          {bolum.alanlar.map((a) => (
            <Alan
              key={a.anahtar}
              alan={a}
              deger={f.degerler[a.anahtar] ?? ""}
              hata={hatalar[a.anahtar]}
              goster={f.goster(a)}
              kilitli={kilitli}
              degis={(v) => f.degis(a.anahtar, v)}
              ayril={() => f.ayril(a.anahtar)}
            />
          ))}
        </div>
      </fieldset>
      {f.hata && <Kutu renk="hata">{f.hata}</Kutu>}
      {(onceki || sonraki) && (
        <div className="bolum-gezinti">
          {onceki ? <Dugme tur="ikincil" simge="geri" onClick={() => git(onceki.anahtar)}>Önceki: {onceki.ad}</Dugme> : <span />}
          {sonraki && <Dugme sagSimge="ileri" onClick={() => git(sonraki.anahtar)}>Sonraki: {sonraki.ad}</Dugme>}
        </div>
      )}
    </section>
  );
}

/** "Formları indir": her form için indirme kartı ve sonra yapılacaklar. */
function IndirmeKarti({ formlar, basvuru, hataliyaGit }: { formlar: FormDurumu[]; basvuru: Basvuru; hataliyaGit: (f: FormDurumu) => void }) {
  const tost = useTost();
  const hazir = formlar.every((f) => f.ekran?.indirilebilir);
  const duzeltme = formlar.reduce((t, f) => t + Object.keys(f.ekran?.hatalar ?? {}).length, 0);
  return (
    <Kart
      baslik="Formları indir"
      aciklama={hazir ? "Formlarınız indirilmeye hazır." : "Bütün alanlar doğru doldurulduğunda indirme açılır."}
      sag={duzeltme ? <Rozet renk="hata">{duzeltme === 1 ? "1 alan eksik ya da hatalı" : `${duzeltme} alan eksik ya da hatalı`}</Rozet> : undefined}
    >
      <div className="indirme-kartlari">
        {formlar.map((f) => <FormIndirme key={f.ozet.tur} f={f} basvuru={basvuru} tost={tost} hataliyaGit={() => hataliyaGit(f)} />)}
      </div>
      <div className="dikey">
        <h3>Sonra ne yapacağım?</h3>
        <ol className="sonraki-adimlar">
          <li><b>Formu yazdırın</b><span>İndirdiğiniz PDF'i A4 kâğıda yazdırın.</span></li>
          <li><b>İmzalatıp kaşeletin</b><span>İşyerindeki yetkiliye imzalatın ve kaşe bastırın.</span></li>
          <li><b>İmzalayıp tarih yazın</b><span>Öğrenci imzası ve tarih bölümünü siz doldurun.</span></li>
          <li><b>Taratıp yükleyin</b><span>Belgeler ekranından PDF ya da net bir fotoğraf olarak yükleyin.</span></li>
        </ol>
      </div>
    </Kart>
  );
}

function FormIndirme({ f, basvuru, tost, hataliyaGit }: {
  f: FormDurumu; basvuru: Basvuru; tost: ReturnType<typeof useTost>; hataliyaGit: () => void;
}) {
  const nedenId = useId();
  const ekran = f.ekran;
  if (!ekran) {
    return <div className="indirme-karti">{f.hata ? <Kutu renk="hata" baslik="Form açılamadı">{f.hata}</Kutu> : <Yukleniyor />}</div>;
  }
  const hatalar = ekran.hatalar;
  const hataSayisi = Object.keys(hatalar).length;
  const etiketler = ekran.alanlar.filter((a) => hatalar[a.anahtar]).map((a) => `${a.etiket} (${a.bolum.toLocaleLowerCase("tr")})`);
  const bekliyor = f.kayit === "bekliyor" || f.kayit === "kaydediliyor";
  const indirilebilir = ekran.indirilebilir && !bekliyor;
  const guncel = ekran.guncel_surum !== null && !ekran.yeniden_indirilmeli;
  const yuklendi = basvuru.belgeler[f.ozet.belge] !== null;

  let rozet: [string, "tamam" | "hata" | "uyari" | "bilgi" | "sade"];
  if (ekran.yeniden_indirilmeli) rozet = ["Yeniden indirilmeli", "uyari"];
  else if (guncel) rozet = ["İndirildi", "tamam"];
  else if (!ekran.kaydedildi) rozet = ["Doldurulmadı", "sade"];
  else if (hataSayisi) rozet = ["Eksik ya da hatalı", "hata"];
  else rozet = ["İndirilmeye hazır", "bilgi"];

  async function indir() {
    const oldu = await f.indir();
    if (oldu) tost(`${ekran!.dosya_adi} indirildi.`);
    else if (hataSayisi) hataliyaGit();
  }

  return (
    <div className="dikey">
      <div className="indirme-karti">
        <span className="pdf-karo" aria-hidden="true">PDF</span>
        <div>
          <b>{f.ozet.tur} {ekran.ad}</b>
          <span><Rozet renk={rozet[1]}>{rozet[0]}</Rozet></span>
        </div>
      </div>
      {ekran.yeniden_indirilmeli && (
        <Kutu renk="uyari" baslik="Bilgiler değişti; formu yeniden indirip imzalatmanız gerekiyor">
          <p>
            {yuklendi
              ? `Daha önce yüklediğiniz ${f.ozet.belge} artık geçersiz sayılır ve EK-3 onayınız sıfırlandı. `
              : "Daha önce indirdiğiniz form artık geçersiz. "}
            Güncel formu indirin, yeniden imzalatıp kaşeletin ve yükleyin.
          </p>
        </Kutu>
      )}
      {!indirilebilir && !bekliyor && (
        <p id={nedenId} className={f.hepsiniGoster ? "hata-yazi" : "ipucu"}>
          {hataSayisi
            ? `İndirebilmek için ${hataSayisi === 1 ? "şu alanı" : `şu ${hataSayisi} alanı`} düzeltin ya da doldurun: ${etiketler.join(", ")}.`
            : "Formu doldurduğunuzda indirebilirsiniz."}
        </p>
      )}
      <div className="dugmeler">
        <button
          type="button"
          className="dugme"
          aria-disabled={!indirilebilir || f.indiriliyor || undefined}
          aria-describedby={!indirilebilir ? nedenId : undefined}
          aria-busy={f.indiriliyor || undefined}
          onClick={() => void indir()}
        >
          <Simge ad={f.indiriliyor ? "donen" : "indir"} className={f.indiriliyor ? "donuyor" : undefined} />
          {f.indiriliyor ? "Hazırlanıyor…" : `${ekiyle(f.ozet.tur)} indir`}
        </button>
        {guncel && <DugmeBag tur="ikincil" href={ADRESLER.belgeler} sagSimge="ileri">İmzalı formu yükle</DugmeBag>}
      </div>
    </div>
  );
}

function TaslakDurumu({ formlar }: { formlar: FormDurumu[] }) {
  const kayitlar = formlar.map((f) => f.kayit);
  const hata = formlar.some((f) => f.hata);
  const hali = kayitlar.includes("kaydediliyor") ? "kaydediliyor" : kayitlar.includes("bekliyor") ? "bekliyor"
    : kayitlar.includes("kaydedildi") ? "kaydedildi" : "";
  return (
    <p className={`taslak-durumu${hali === "kaydedildi" ? "" : hata ? " hata" : " bekliyor"}`} role="status" aria-live="polite">
      {hali === "kaydediliyor" ? <><Simge ad="donen" boyut={16} className="donuyor" />Kaydediliyor…</>
        : hali === "bekliyor" ? <><Simge ad="kalem" boyut={16} />Değişiklik kaydedilecek…</>
        : hali === "kaydedildi" ? <><Simge ad="tamam" boyut={16} />Taslak kaydedildi. Sonra kaldığınız yerden devam edebilirsiniz.</>
        : ""}
    </p>
  );
}

export function Formlar() {
  const { donem, basvuru, yukleniyor, hata, yenile } = useBasvuru();
  const f0 = useFormDurumu(basvuru, basvuru?.formlar[0] ?? null, yenile);
  const f1 = useFormDurumu(basvuru, basvuru?.formlar[1] ?? null, yenile);
  const [aktif, setAktif] = useState("");

  if (yukleniyor) return <Yukleniyor />;
  if (hata) return <Kutu renk="hata" baslik="Başvurunuz yüklenemedi">{hata}</Kutu>;
  if (!basvuru) {
    return (
      <>
        <SayfaBasi baslik="Staj bilgileri" ust="Adım 1 / 7" />
        <Kutu renk="bilgi" baslik="Önce staj günlerinizi seçin" sag={<DugmeBag href={ADRESLER.gunler}>Staj günlerini seç</DugmeBag>}>
          <p>Formdaki staj tarihlerini sistem staj günlerinden hesaplar; önce başvurunuzu başlatın.</p>
        </Kutu>
      </>
    );
  }
  const kilitli = !OGRENCIDE.has(basvuru.durum);
  const formlar = [f0, f1].filter((f): f is FormDurumu => !!f);
  const bolumler: Bolum[] = formlar.flatMap((f) => {
    const alanlar = f.ekran?.alanlar ?? [];
    return [...new Set(alanlar.map((a) => a.bolum))]
      .map((ad) => ({ anahtar: `${f.ozet.tur}:${ad}`, ad, form: f, alanlar: alanlar.filter((a) => a.bolum === ad) }));
  });
  const secili = bolumler.find((b) => b.anahtar === aktif) ?? bolumler[0];
  const i = secili ? bolumler.indexOf(secili) : -1;

  function git(anahtar: string) {
    setAktif(anahtar);
    document.getElementById("icerik")?.scrollTo?.({ top: 0 });
  }
  function hataliyaGit(f: FormDurumu) {
    const hatalar = f.ekran?.hatalar ?? {};
    const ilk = bolumler.find((b) => b.form === f && b.alanlar.some((a) => hatalar[a.anahtar]));
    if (ilk) setAktif(ilk.anahtar);
  }

  return (
    <>
      <SayfaBasi
        baslik="Staj bilgileri"
        ust={`Adım ${Math.min(suankiAdim(basvuru), 2)} / 7`}
        sag={<TaslakDurumu formlar={formlar} />}
      >
        Bilgileri bir kez girin; {basvuru.formlar.map((f) => f.tur).join(" ve ")} {basvuru.formlar.length === 1 ? "formunuz" : "formlarınız"} bu bilgilerle hazırlanır.
      </SayfaBasi>

      {kilitli && (
        <Kutu renk="uyari" baslik="Başvurunuz kilitli">
          <p>Başvurunuzu gönderdiniz; form bilgilerini artık değiştiremezsiniz. Formu yine de indirebilirsiniz.</p>
        </Kutu>
      )}

      <Uyari tur="bilgi" sessiz simge="takvim" baslik="Staj tarihleriniz"
        sag={!kilitli ? <DugmeBag tur="ikincil" boyut="kucuk" href={ADRESLER.gunler}>Staj günlerini değiştir</DugmeBag> : undefined}>
        <p>
          {gunAyHafta(basvuru.baslangic)} – {gunAyHafta(basvuru.bitis)}
          {basvuru.cumartesi ? ", cumartesiler dahil" : ", cumartesiler hariç"}. Bitiş gününü ve gün sayısını sistem
          hesaplayıp forma yazar.
        </p>
      </Uyari>
      {basvuru.baslangic_sebebi && (
        <Kutu renk="uyari" baslik="Staj pazartesi dışında başlıyor">
          <p>Yazdığınız sebep: {basvuru.baslangic_sebebi}</p>
          <p>Başvurunuz komisyona işaretli gider; kararı komisyon verir.</p>
        </Kutu>
      )}
      {basvuru.gec_basvuru && (
        <Kutu renk="uyari" baslik="Stajınız geçersiz sayılabilir">
          <p>
            EK-1 staj başlangıcından en az {donem?.en_az_gun_once ?? 10} gün önce yüklenmelidir. Başvurunuzu yine de
            gönderebilirsiniz; başvurunuz komisyona işaretli gider ve kararı komisyon verir.
          </p>
        </Kutu>
      )}

      {!secili ? (
        formlar.some((f) => f.hata) ? <Kutu renk="hata" baslik="Form açılamadı">{formlar.find((f) => f.hata)?.hata}</Kutu> : <Yukleniyor />
      ) : (
        <div className="form-duzeni">
          <BolumMenusu bolumler={bolumler} aktif={secili.anahtar} sec={git} />
          <div className="dikey-genis">
            <BolumKarti key={secili.anahtar} bolum={secili} onceki={bolumler[i - 1]} sonraki={bolumler[i + 1]} kilitli={kilitli} git={git} />
            {basvuru.formlar.length === 1 && (
              <p className="ipucu">EK-1'de "Ücret alıyor mu?" sorusuna "Evet" derseniz EK-2 ücret formu da burada açılır.</p>
            )}
            <IndirmeKarti formlar={formlar} basvuru={basvuru} hataliyaGit={hataliyaGit} />
          </div>
        </div>
      )}
    </>
  );
}
