// Formlar: öğrenci EK-1'i (dönem içinde EK-1A) ve ücret alıyorsa EK-2'yi burada doldurur. Alanlar resmi
// formdaki bölüm sırasıyla durur; hesaptan ve staj günlerinden gelenler kilitlidir. Yazılanlar biraz
// bekleyince kendiliğinden kaydedilir (taslak), sunucu her alanı denetler; hatalı alan varken form
// indirilemez. İndirilen PDF resmi şablonun doldurulmuş hâlidir: öğrenci imzalatıp kaşeletip yükler.
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { formGetir, formIndir, formKaydet, type Basvuru, type FormAlani, type FormEkrani, type FormOzeti } from "../api";
import { gunAyHafta, okunur } from "../bicim";
import { OGRENCIDE } from "../durum";
import { useBasvuru } from "../kancalar";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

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
      {!alan.zorunlu && !alan.kilitli && <span className="ipucu"> (boş bırakılabilir)</span>}
    </span>
  );
  const alti = (
    <>
      {(alan.not || alan.kaynak) && (
        <span id={notId} className="ipucu">{alan.kilitli ? alan.kaynak : alan.not}</span>
      )}
      {hataVar && <span id={hataId} className="hata-yazi">{hata}</span>}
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

function FormKarti({ basvuru, ozet, kilitli, degisti }: {
  basvuru: Basvuru; ozet: FormOzeti; kilitli: boolean; degisti: () => Promise<void>;
}) {
  const tur = ozet.tur;
  const [ekran, setEkran] = useState<FormEkrani | null>(null);
  const [degerler, setDegerler] = useState<Record<string, string>>({});
  const [dokunulan, setDokunulan] = useState<Set<string>>(new Set());
  const [hepsiniGoster, setHepsiniGoster] = useState(false);
  const [kayit, setKayit] = useState<"" | "bekliyor" | "kaydediliyor" | "kaydedildi">("");
  const [hata, setHata] = useState("");
  const [indiriliyor, setIndiriliyor] = useState(false);
  const [indirildi, setIndirildi] = useState(false);
  const zamanlayici = useRef<number>(undefined);
  const sira = useRef(0);
  const sonDegerler = useRef<Record<string, string>>({});
  // Fare basılıyken bir alandan çıkılırsa (başka bir alana tıklanırken) hata yazısı tıklama bitince
  // gösterilir: yazı hemen çıksa sayfa kayar, tıklama hedefini ıskalar.
  const basili = useRef(false);
  const bekleyenler = useRef<string[]>([]);
  const baslikId = useId();
  const nedenId = useId();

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
    let iptal = false;
    formGetir(basvuru.id, tur)
      .then((e) => {
        if (iptal) return;
        setEkran(e);
        const ilk = Object.fromEntries(e.alanlar.map((a) => [a.anahtar, a.deger ?? ""]));
        setDegerler(ilk);
        sonDegerler.current = ilk;
      })
      .catch((e: Error) => !iptal && setHata(e.message));
    return () => { iptal = true; window.clearTimeout(zamanlayici.current); };
  }, [basvuru.id, tur]);

  const kaydet = useCallback(async () => {
    window.clearTimeout(zamanlayici.current);
    if (!ekran) return;
    const benim = ++sira.current;
    const yazilan = Object.fromEntries(ekran.alanlar.filter((a) => !a.kilitli)
      .map((a) => [a.anahtar, sonDegerler.current[a.anahtar] ?? ""]));
    setKayit("kaydediliyor");
    try {
      const yeni = await formKaydet(basvuru.id, tur, yazilan);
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
  }, [basvuru.id, ekran, tur, degisti]);

  function degis(anahtar: string, deger: string) {
    const yeni = { ...sonDegerler.current, [anahtar]: deger };
    sonDegerler.current = yeni;
    setDegerler(yeni);
    setIndirildi(false);
    setKayit("bekliyor");
    window.clearTimeout(zamanlayici.current);
    zamanlayici.current = window.setTimeout(() => void kaydet(), BEKLEME_MS);
  }

  function ayril(anahtar: string) {
    if (basili.current) bekleyenler.current.push(anahtar);
    else setDokunulan((d) => (d.has(anahtar) ? d : new Set(d).add(anahtar)));
    if (kayit === "bekliyor") void kaydet();
  }

  async function indir() {
    if (!ekran) return;
    setHepsiniGoster(true);
    if (!ekran.indirilebilir) return;
    setHata("");
    setIndiriliyor(true);
    try {
      await formIndir(basvuru.id, tur, ekran.dosya_adi);
      setEkran(await formGetir(basvuru.id, tur));
      setIndirildi(true);
      await degisti();
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setIndiriliyor(false);
    }
  }

  if (!ekran) {
    return (
      <section className="kart" aria-labelledby={baslikId}>
        <h2 id={baslikId}>{tur}</h2>
        {hata ? <Kutu renk="hata" baslik="Form açılamadı">{hata}</Kutu> : <Yukleniyor />}
      </section>
    );
  }

  const bolumler = [...new Set(ekran.alanlar.map((a) => a.bolum))];
  // Sunucunun denetlediği değerler: alanın değeri bundan farklıysa (yazılıyor) eski hata gösterilmez
  const kayitli = Object.fromEntries(ekran.alanlar.map((a) => [a.anahtar, a.deger ?? ""]));
  const hatalar = ekran.hatalar;
  const hataSayisi = Object.keys(hatalar).length;
  const etiketler = ekran.alanlar.filter((a) => hatalar[a.anahtar]).map((a) => `${a.etiket} (${a.bolum.toLocaleLowerCase("tr")})`);
  const yuklendi = basvuru.belgeler[ozet.belge] !== null;
  const bekliyor = kayit === "bekliyor" || kayit === "kaydediliyor";
  const indirilebilir = ekran.indirilebilir && !bekliyor;
  const guncel = ekran.guncel_surum !== null && !ekran.yeniden_indirilmeli;

  let rozet: [string, "tamam" | "hata" | "uyari" | "bilgi" | "sade"];
  if (ekran.yeniden_indirilmeli) rozet = ["Yeniden indirilmeli", "uyari"];
  else if (guncel) rozet = ["İndirildi", "tamam"];
  else if (!ekran.kaydedildi) rozet = ["Doldurulmadı", "sade"];
  else if (hataSayisi) rozet = ["Eksik ya da hatalı", "hata"];
  else rozet = ["İndirilmeye hazır", "bilgi"];

  return (
    <section className="kart" aria-labelledby={baslikId}>
      <div className="kart-basi">
        <h2 id={baslikId}>{tur} {ekran.ad}</h2>
        <Rozet renk={rozet[1]}>{rozet[0]}</Rozet>
      </div>

      {ekran.yeniden_indirilmeli && (
        <Kutu renk="uyari" baslik="Bilgiler değişti, formu yeniden indirip imzalatman gerekiyor">
          <p>
            {yuklendi
              ? `Daha önce yüklediğin ${ozet.belge} artık geçersiz sayılır ve EK-3 onayın sıfırlandı. `
              : "Daha önce indirdiğin form artık geçersiz. "}
            Güncel formu indir, yeniden imzalatıp kaşelet ve yükle.
          </p>
        </Kutu>
      )}

      <div className="form-govde">
        {bolumler.map((bolum) => (
          <fieldset key={bolum} className="form-bolumu">
            <legend>{bolum}</legend>
            <div className="form-alanlari">
              {ekran.alanlar.filter((a) => a.bolum === bolum).map((a) => (
                <Alan
                  key={a.anahtar}
                  alan={a}
                  deger={degerler[a.anahtar] ?? ""}
                  hata={hatalar[a.anahtar]}
                  goster={(hepsiniGoster || dokunulan.has(a.anahtar) || !!degerler[a.anahtar])
                    && (degerler[a.anahtar] ?? "").trim() === kayitli[a.anahtar].trim()}
                  kilitli={kilitli}
                  degis={(d) => degis(a.anahtar, d)}
                  ayril={() => ayril(a.anahtar)}
                />
              ))}
            </div>
          </fieldset>
        ))}
      </div>

      {hata && <Kutu renk="hata">{hata}</Kutu>}

      <div className="indirme">
        <p className="ipucu" role="status" aria-live="polite">
          {kayit === "kaydediliyor" ? "Kaydediliyor…" : kayit === "bekliyor" ? "Değişiklik kaydedilecek…"
            : kayit === "kaydedildi" ? "Kaydedildi. Sonra kaldığın yerden devam edebilirsin." : ""}
        </p>
        {!indirilebilir && !bekliyor && (
          <p id={nedenId} className={hepsiniGoster ? "hata-yazi" : "ipucu"}>
            {hataSayisi
              ? `İndirebilmek için ${hataSayisi === 1 ? "şu alanı" : `şu ${hataSayisi} alanı`} düzelt ya da doldur: ${etiketler.join(", ")}.`
              : "Formu doldurunca indirebilirsin."}
          </p>
        )}
        <div className="dugmeler">
          <button
            type="button"
            className="dugme"
            aria-disabled={!indirilebilir || indiriliyor || undefined}
            aria-describedby={!indirilebilir ? nedenId : undefined}
            onClick={indir}
          >
            {indiriliyor ? "Hazırlanıyor…" : `${ekiyle(tur)} indir`}
          </button>
          {guncel && <Bag className="ikincil" href={ADRESLER.belgeler}>İmzalı formu yükle</Bag>}
        </div>
        {indirildi && (
          <Kutu renk="tamam" baslik={`${ekran.dosya_adi} indirildi`}>
            <p>
              Yazdır; işyerine imzalatıp kaşelet, kendin de imzalayıp tarihini yaz. Taratıp ya da net bir fotoğrafını
              çekip Belgeler ekranından yükle.
            </p>
          </Kutu>
        )}
      </div>
    </section>
  );
}

export function Formlar() {
  const { donem, basvuru, yukleniyor, hata, yenile } = useBasvuru();
  if (yukleniyor) return <Yukleniyor />;
  if (hata) return <Kutu renk="hata" baslik="Başvurun yüklenemedi">{hata}</Kutu>;
  if (!basvuru) {
    return (
      <>
        <SayfaBasi baslik="Formlarını doldur" />
        <Kutu renk="bilgi" baslik="Önce staj günlerini seç" sag={<Bag className="dugme" href={ADRESLER.gunler}>Staj günlerini seç</Bag>}>
          <p>Formdaki staj tarihlerini sistem staj günlerinden hesaplar; önce başvurunu başlat.</p>
        </Kutu>
      </>
    );
  }
  const kilitli = !OGRENCIDE.has(basvuru.durum);
  return (
    <>
      <SayfaBasi baslik="Formlarını doldur ve indir">
        Bilgileri burada yaz; sistem resmi formu doldurur. İndirdiğin formu yazdır, işyerine imzalatıp kaşelet,
        sonra Belgeler ekranından yükle. Yüklediğin belge burada yazdıklarınla karşılaştırılır.
      </SayfaBasi>

      {kilitli && (
        <Kutu renk="uyari" baslik="Başvurun kilitli">
          <p>Başvurunu gönderdin; form bilgilerini artık değiştiremezsin. Formu yine de indirebilirsin.</p>
        </Kutu>
      )}

      <section className="kart" aria-labelledby="staj-ozeti">
        <div className="kart-basi">
          <h2 id="staj-ozeti">Staj tarihlerin</h2>
          {!kilitli && <Bag className="ikincil kucuk" href={ADRESLER.gunler}>Staj günlerini değiştir</Bag>}
        </div>
        <p>
          {gunAyHafta(basvuru.baslangic)} – {gunAyHafta(basvuru.bitis)}
          {basvuru.cumartesi ? ", cumartesiler dahil" : ", cumartesiler hariç"}. Bitiş gününü ve gün sayısını sistem
          hesaplayıp forma yazar.
        </p>
        {basvuru.baslangic_sebebi && (
          <Kutu renk="uyari" baslik="Staj pazartesi dışında başlıyor">
            <p>Yazdığın sebep: {basvuru.baslangic_sebebi}</p>
            <p>Başvurun komisyona işaretli gider; kararı komisyon verir.</p>
          </Kutu>
        )}
        {basvuru.gec_basvuru && (
          <Kutu renk="uyari" baslik="Stajınız geçersiz sayılabilir">
            <p>
              EK-1 staj başlangıcından en az {donem?.en_az_gun_once ?? 10} gün önce yüklenmeli. Başvurunu yine de
              gönderebilirsin; başvurun komisyona işaretli gider ve kararı komisyon verir.
            </p>
          </Kutu>
        )}
      </section>

      {basvuru.formlar.map((f) => (
        <FormKarti key={f.tur} basvuru={basvuru} ozet={f} kilitli={kilitli} degisti={yenile} />
      ))}
      {basvuru.formlar.length === 1 && (
        <p className="ipucu">EK-1'de "Ücret alıyor mu?" sorusuna "Evet" dersen EK-2 ücret formu da burada açılır.</p>
      )}

      <div className="alt-cubuk">
        <p className="soluk">Formları indirdikten sonra imzalatıp kaşelet, sonra yükle.</p>
        <Bag className="ikincil" href={ADRESLER.belgeler}>Belgelere git</Bag>
      </div>
    </>
  );
}
