// Yönetim paneli (taslak 8). Yalnızca komisyon başkanı açar.
// Her değişiklik önce önizlenir: kaç başvurunun etkileneceği üst çubukta yazar; "Kaydet" ile uygulanır.
// Hiçbir şey silinmez, kapatılır. Son değişiklikler geçmişte durur ve geri alınabilir.
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import {
  ApiHatasi, geriAl, geriAlOnizle, maddeEkle, panelGetir, panelKaydet, panelOnizle,
  type FormSurumu, type Onizleme, type Panel, type PanelDegisikligi,
} from "../../api";
import { gunSaat } from "../../bicim";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../../ortak";
import { Duyurular } from "./Duyurular";
import { EpostaDenemesi } from "./EpostaDenemesi";
import { OgrenciGirisi } from "./OgrenciGirisi";
import { PersonelEpostalari } from "./PersonelEpostalari";
import { YapayZekaBilgisi } from "./YapayZekaBilgisi";

const TURLER: Record<string, string> = { yaz: "yaz", donem_ici: "dönem içi" };

type Bekleyen = { degisiklik?: PanelDegisikligi; gecmisId?: number; onizleme: Onizleme };

function Anahtar({ etiket, aciklama, acik, kilitli, degisti }: {
  etiket: string; aciklama?: string; acik: boolean; kilitli?: boolean; degisti: (acik: boolean) => void;
}) {
  return (
    <label className="anahtar-satiri">
      <span>
        <span className="anahtar-ad">{etiket}</span>
        {aciklama && <span className="soluk anahtar-aciklama">{aciklama}</span>}
      </span>
      <input type="checkbox" role="switch" className="anahtar" checked={acik} disabled={kilitli}
        onChange={(e) => degisti(e.target.checked)} />
    </label>
  );
}

/** Değeri girip Enter'a basınca ya da alandan çıkınca değişiklik önizlenir. */
function Girdi({ etiket, deger, tur = "text", birim, degisti, ...ek }: {
  etiket: string; deger: string; tur?: string; birim?: string; degisti: (yeni: string) => void;
  inputMode?: "numeric" | "decimal"; ["aria-describedby"]?: string;
}) {
  const gonder = (yeni: string) => { if (yeni !== deger) degisti(yeni); };
  return (
    <label className="panel-girdi">
      {etiket}
      <span className="birimli">
        <input type={tur} defaultValue={deger} {...ek}
          onBlur={(e) => gonder(e.target.value)}
          onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => { if (e.key === "Enter") gonder(e.currentTarget.value); }} />
        {birim && <span className="soluk">{birim}</span>}
      </span>
    </label>
  );
}

function FormDuzenle({ form, onizle }: { form: FormSurumu; onizle: (deger: FormSurumu) => void }) {
  const [taslak, setTaslak] = useState<FormSurumu>(form);
  const ek1 = form.form === "EK-1";
  const surumler = taslak.gecerli_surumler ?? [];
  const alan = (ad: keyof FormSurumu, deger: string) => setTaslak({ ...taslak, [ad]: deger || null });
  const surumDegis = (i: number, ad: "revizyon_no" | "revizyon_tarihi", deger: string) =>
    setTaslak({ ...taslak, gecerli_surumler: surumler.map((s, j) => (j === i ? { ...s, [ad]: deger || null } : s)) });
  const kimlik = `form-${form.form}`;
  return (
    <fieldset className="form-surumu">
      <legend>{form.form}</legend>
      <div className="panel-izgara">
        <label className="panel-girdi">Doküman no
          <input value={taslak.dokuman_no ?? ""} onChange={(e) => alan("dokuman_no", e.target.value)} />
        </label>
        <label className="panel-girdi">Güncel revizyon no
          <input value={taslak.revizyon_no ?? ""} onChange={(e) => alan("revizyon_no", e.target.value)} />
        </label>
        <label className="panel-girdi">Güncel revizyon tarihi
          <input type="date" value={taslak.revizyon_tarihi ?? ""} onChange={(e) => alan("revizyon_tarihi", e.target.value)} />
        </label>
        {ek1 && (
          <>
            <label className="panel-girdi">İlk yayın tarihi
              <input type="date" value={taslak.ilk_yayin_tarihi ?? ""} onChange={(e) => alan("ilk_yayin_tarihi", e.target.value)} />
            </label>
            <label className="panel-girdi">Sayfa no
              <input value={taslak.sayfa_no ?? ""} onChange={(e) => alan("sayfa_no", e.target.value)} />
            </label>
          </>
        )}
      </div>
      {ek1 && (
        <div className="gecerli-surumler">
          <p id={`${kimlik}-ipucu`} className="ipucu">
            Başlık kutusu bu sürümlerden birine uyan EK-1 geçerlidir. Revizyon tarihi boş olan sürümde tarih kutusu boş kalır.
          </p>
          <ul>
            {surumler.map((s, i) => (
              <li key={i}>
                <label className="panel-girdi">{i + 1}. sürüm revizyon no
                  <input value={s.revizyon_no} onChange={(e) => surumDegis(i, "revizyon_no", e.target.value)} />
                </label>
                <label className="panel-girdi">Revizyon tarihi
                  <input type="date" value={s.revizyon_tarihi ?? ""} onChange={(e) => surumDegis(i, "revizyon_tarihi", e.target.value)} />
                </label>
                <button type="button" className="dugme ikincil kucuk" disabled={surumler.length === 1}
                  onClick={() => setTaslak({ ...taslak, gecerli_surumler: surumler.filter((_, j) => j !== i) })}
                  aria-label={`${i + 1}. sürümü geçerlilerden çıkar`}>Çıkar</button>
              </li>
            ))}
          </ul>
          <button type="button" className="dugme ikincil kucuk"
            onClick={() => setTaslak({ ...taslak, gecerli_surumler: [...surumler, { revizyon_no: "", revizyon_tarihi: null }] })}>
            Sürüm ekle
          </button>
        </div>
      )}
      <div className="dugmeler">
        <button type="button" className="dugme ikincil" onClick={() => onizle(taslak)}>{form.form} sürümünü kaydet…</button>
      </div>
    </fieldset>
  );
}

function YeniMadde({ ekle }: { ekle: (belge: string, aciklama: string) => Promise<void> }) {
  const [belge, setBelge] = useState("EK-1");
  const [aciklama, setAciklama] = useState("");
  const [gonderiliyor, setGonderiliyor] = useState(false);
  async function gonder(e: FormEvent) {
    e.preventDefault();
    setGonderiliyor(true);
    try {
      await ekle(belge, aciklama);
      setAciklama("");
    } finally {
      setGonderiliyor(false);
    }
  }
  return (
    <form className="yeni-madde" onSubmit={gonder}>
      <h3>Yeni kontrol ekle</h3>
      <p className="ipucu" id="yeni-madde-ipucu">Eklediğin kontrole sistem bakmaz; her başvuruda hoca elle bakar. Silinmez, gerekirse kapatılır.</p>
      <div className="panel-izgara">
        <label className="panel-girdi">Belge
          <input value={belge} maxLength={50} onChange={(e) => setBelge(e.target.value)} required />
        </label>
        <label className="panel-girdi genis">Kontrol
          <input value={aciklama} maxLength={300} onChange={(e) => setAciklama(e.target.value)} required
            aria-describedby="yeni-madde-ipucu" />
        </label>
      </div>
      <button type="submit" className="dugme ikincil" disabled={gonderiliyor}>{gonderiliyor ? "Ekleniyor…" : "Kontrolü ekle"}</button>
    </form>
  );
}

export function YonetimPaneli() {
  const [donemId, setDonemId] = useState<number | undefined>();
  const [panel, setPanel] = useState<Panel | null>(null);
  const [hata, setHata] = useState("");
  const [mesaj, setMesaj] = useState("");
  const [bekleyen, setBekleyen] = useState<Bekleyen | null>(null);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [kontrollerAcik, setKontrollerAcik] = useState(false);
  const [sifirla, setSifirla] = useState(0);        // Vazgeç'te girdileri eski değere döndürür
  const kaydetDugmesi = useRef<HTMLButtonElement>(null);

  const yenile = useCallback(async () => {
    try {
      setPanel(await panelGetir(donemId));
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, [donemId]);

  useEffect(() => { void yenile(); }, [yenile]);
  useEffect(() => { if (bekleyen) kaydetDugmesi.current?.focus(); }, [bekleyen]);

  async function onizle(degisiklik: PanelDegisikligi) {
    if (!panel) return;
    setMesaj("");
    setHata("");
    try {
      const o = await panelOnizle(panel.donem.id, degisiklik);
      if (o.degisiklik_yok) { setBekleyen(null); return; }
      setBekleyen({ degisiklik, onizleme: o });
    } catch (e) {
      setBekleyen(null);
      setSifirla((s) => s + 1);
      setHata(e instanceof ApiHatasi ? e.message : "Değişiklik denenemedi.");
    }
  }

  async function geriAlmayiOnizle(gecmisId: number) {
    setMesaj("");
    setHata("");
    try {
      setBekleyen({ gecmisId, onizleme: await geriAlOnizle(gecmisId) });
    } catch (e) {
      setHata((e as Error).message);
    }
  }

  function vazgec() {
    setBekleyen(null);
    setSifirla((s) => s + 1);
  }

  async function kaydet() {
    if (!panel || !bekleyen) return;
    setKaydediliyor(true);
    try {
      const sonuc = bekleyen.gecmisId !== undefined
        ? await geriAl(bekleyen.gecmisId)
        : await panelKaydet(panel.donem.id, bekleyen.degisiklik!);
      setMesaj(`${bekleyen.onizleme.etiket} kaydedildi. ${sonuc.etkilenen ? `${sonuc.etkilenen} başvurunun durumu değişti.` : "Hiçbir başvurunun durumu değişmedi."}`);
      setBekleyen(null);
      await yenile();
      setSifirla((s) => s + 1);
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setKaydediliyor(false);
    }
  }

  async function yeniMaddeEkle(belge: string, aciklama: string) {
    if (!panel) return;
    setHata("");
    try {
      const sonuc = await maddeEkle(panel.donem.id, belge, aciklama);
      setMesaj(`${sonuc.no} numaralı kontrol eklendi; hoca elle bakar.`);
      await yenile();
    } catch (e) {
      setHata((e as Error).message);
      throw e;
    }
  }

  if (!panel && !hata) return <Yukleniyor />;
  if (!panel) return <Kutu renk="hata" baslik="Panel açılamadı">{hata}</Kutu>;

  const d = panel.donem;
  const bekleyenDeger = (tur: string, anahtar: string) =>
    bekleyen?.degisiklik?.tur === tur && bekleyen.degisiklik.anahtar === anahtar ? bekleyen.degisiklik.deger : undefined;
  const acikMi = (tur: string, anahtar: string, simdiki: boolean) => {
    const b = bekleyenDeger(tur, anahtar) as { acik: boolean } | undefined;
    return b ? b.acik : simdiki;
  };
  const butunleme = panel.takvim.find((t) => t.olay === "bahar_butunlemesi");
  const asgari = panel.sayilar.find((s) => s.ad === "net_asgari_ucret");
  const sabitSayisi = panel.maddeler.filter((m) => m.sabit).length;

  return (
    <>
      <SayfaBasi baslik="Yönetim paneli" ust="Komisyon" genis>
        Değişiklikler {d.yil} {TURLER[d.staj_turu] ?? d.staj_turu} dönemindeki bütün öğrencilere uygulanır. Önceki dönemler etkilenmez.
      </SayfaBasi>

      {panel.donemler.length > 1 && (
        <div className="suzgec">
          <label>Dönem
            <select value={d.id} onChange={(e) => { setBekleyen(null); setDonemId(Number(e.target.value)); }}>
              {panel.donemler.map((x) => <option key={x.id} value={x.id}>{x.yil} {TURLER[x.staj_turu] ?? x.staj_turu}</option>)}
            </select>
          </label>
        </div>
      )}

      <div aria-live="polite">
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        {mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}
      </div>

      {bekleyen && (
        <div className="kaydet-cubugu" role="region" aria-label="Kaydedilmemiş değişiklik"
          onKeyDown={(e) => { if (e.key === "Escape") vazgec(); }}>
          <div role="status">
            <div className="baslik">
              {bekleyen.gecmisId !== undefined ? "Geri al: " : ""}{bekleyen.onizleme.etiket}: {bekleyen.onizleme.eski} → {bekleyen.onizleme.yeni}
            </div>
            <p>{bekleyen.onizleme.metin}</p>
          </div>
          <div className="dugmeler">
            <button ref={kaydetDugmesi} type="button" className="dugme" onClick={kaydet} disabled={kaydediliyor}>
              {kaydediliyor ? "Kaydediliyor…" : "Kaydet"}
            </button>
            <button type="button" className="dugme ikincil" onClick={vazgec} disabled={kaydediliyor}>Vazgeç</button>
          </div>
        </div>
      )}

      <div className="panel-izgara-genis" key={sifirla}>
        <section className="kart" aria-labelledby="p-sartlar">
          <h2 id="p-sartlar">İstenen belgeler ve şartlar</h2>
          <div className="anahtarlar">
            {panel.sartlar.map((s) => (
              <Anahtar key={s.ad} etiket={s.etiket} aciklama={s.aciklama} acik={acikMi("ayar", s.ad, s.acik)}
                degisti={(acik) => onizle({ tur: "ayar", anahtar: s.ad, deger: { acik } })} />
            ))}
          </div>
        </section>

        <div className="panel-sutun">
          <section className="kart" aria-labelledby="p-donem">
            <h2 id="p-donem">Başvuru dönemi</h2>
            <div className="panel-izgara">
              <Girdi etiket="Açılış" tur="date" deger={d.acilis ?? ""}
                degisti={(v) => onizle({ tur: "donem", anahtar: "acilis", deger: v })} />
              <Girdi etiket="Kapanış" tur="date" deger={d.kapanis ?? ""}
                degisti={(v) => onizle({ tur: "donem", anahtar: "kapanis", deger: v })} />
              <Girdi etiket="Bütünlemenin son günü" tur="date" deger={butunleme?.bitis ?? ""}
                degisti={(v) => onizle({ tur: "takvim", anahtar: "bahar_butunlemesi",
                  deger: { baslangic: butunleme?.baslangic ?? v, bitis: v } })} />
            </div>
            <p className="ipucu">{panel.oneri.metin}</p>
          </section>

          <section className="kart" aria-labelledby="p-sayilar">
            <h2 id="p-sayilar">Sayılar</h2>
            <div className="panel-izgara">
              {panel.sayilar.slice(0, 5).map((s) => (
                <Girdi key={s.ad} etiket={s.etiket} birim={s.birim} deger={s.deger == null ? "" : String(s.deger)}
                  inputMode={s.ad === "net_asgari_ucret" ? "decimal" : "numeric"}
                  aria-describedby={s.ad === "net_asgari_ucret" && asgari?.deger == null ? "asgari-ipucu" : undefined}
                  degisti={(v) => onizle({ tur: "ayar", anahtar: s.ad, deger: { deger: v } })} />
              ))}
            </div>
            {asgari?.deger == null && (
              <p id="asgari-ipucu" className="ipucu">Net asgari ücret girilmedi. Girilene kadar ücretli stajlar size işaretli düşer.</p>
            )}
            <details>
              <summary>Diğer sayılar</summary>
              <div className="panel-izgara">
                {panel.sayilar.slice(5).map((s) => (
                  <Girdi key={s.ad} etiket={s.etiket} birim={s.birim} deger={s.deger == null ? "" : String(s.deger)}
                    inputMode="numeric" degisti={(v) => onizle({ tur: "ayar", anahtar: s.ad, deger: { deger: v } })} />
                ))}
              </div>
            </details>
          </section>

          <section className="kart" aria-labelledby="p-kontroller">
            <h2 id="p-kontroller">Kontroller</h2>
            <p>
              {panel.maddeler.length} kontrolün {panel.kapatilabilir}'i açılıp kapatılabilir.
              {sabitSayisi > 0 && " Pazartesi ve bütünleme kuralları sabittir."}
            </p>
            <button type="button" className="dugme ikincil" aria-expanded={kontrollerAcik} aria-controls="kontrol-listesi"
              onClick={() => setKontrollerAcik(!kontrollerAcik)}>
              {kontrollerAcik ? "Kontrolleri gizle" : "Kontrolleri aç"}
            </button>
          </section>
        </div>
      </div>

      {kontrollerAcik && (
        <section className="kart" id="kontrol-listesi" aria-labelledby="p-liste">
          <h2 id="p-liste">Kontrol listesi</h2>
          <ul className="maddeler panel-maddeler">
            {panel.maddeler.map((m) => (
              <li key={m.no}>
                <span className="madde-no">{m.no}</span>
                <div>
                  <Anahtar etiket={m.aciklama} acik={acikMi("madde", String(m.no), m.acik)} kilitli={m.sabit}
                    aciklama={[m.belge, m.karar_veren].join(" · ")}
                    degisti={(acik) => onizle({ tur: m.eklenen ? "madde_ekle" : "madde", anahtar: String(m.no), deger: { acik } })} />
                  <div className="etiket-listesi">
                    {m.sabit && <Rozet renk="bilgi">Sabit kural, kapatılamaz</Rozet>}
                    {m.eklenen && <Rozet renk="bilgi">Hoca elle bakar</Rozet>}
                    {m.sartla_durdu && <Rozet renk="uyari">{m.sartla_durdu} kapalı olduğu için duruyor</Rozet>}
                  </div>
                </div>
              </li>
            ))}
          </ul>
          <YeniMadde ekle={yeniMaddeEkle} />
        </section>
      )}

      <section className="kart" aria-labelledby="p-takvim">
        <h2 id="p-takvim">Takvim ve formlar</h2>
        <p className="ipucu">{d.akademik_yil} akademik yılı. Tarih hesabı ve 19, 20 numaralı kontroller bu takvime bakar.</p>
        <div className="panel-izgara" key={`takvim-${sifirla}`}>
          {panel.takvim_olaylari.map((o) => {
            const t = panel.takvim.find((x) => x.olay === o.olay);
            return (
              <fieldset key={o.olay} className="takvim-olayi">
                <legend>{o.etiket}</legend>
                <Girdi etiket="Başlangıç" tur="date" deger={t?.baslangic ?? ""}
                  degisti={(v) => onizle({ tur: "takvim", anahtar: o.olay, deger: { baslangic: v, bitis: t?.bitis ?? v } })} />
                <Girdi etiket="Bitiş" tur="date" deger={t?.bitis ?? ""}
                  degisti={(v) => onizle({ tur: "takvim", anahtar: o.olay, deger: { baslangic: t?.baslangic ?? v, bitis: v } })} />
              </fieldset>
            );
          })}
        </div>
        <h3>Form sürümleri</h3>
        <p className="ipucu">Okuma ve 1. kontrol formun sağ üstündeki başlık kutusunu bu değerlerle karşılaştırır.</p>
        {panel.formlar.map((f) => (
          <FormDuzenle key={`${f.form}-${sifirla}`} form={f}
            onizle={(deger) => onizle({ tur: "ayar", anahtar: `form_surumleri:${f.form}`, deger })} />
        ))}
      </section>

      <Duyurular />

      <OgrenciGirisi />

      <PersonelEpostalari />

      <EpostaDenemesi />

      <YapayZekaBilgisi />

      <section className="kart tablo" aria-labelledby="p-gecmis">
        <div className="kart-basi"><h2 id="p-gecmis">Son değişiklikler</h2></div>
        {panel.gecmis.length === 0 ? (
          <p className="soluk tablo-aciklama">Bu dönemde henüz değişiklik yapılmadı.</p>
        ) : (
          <table className="hoca-tablo">
            <thead>
              <tr>
                <th scope="col">Ayar</th><th scope="col">Eski</th><th scope="col">Yeni</th>
                <th scope="col">Kim, ne zaman</th><th scope="col"><span className="gorunmez">İşlem</span></th>
              </tr>
            </thead>
            <tbody>
              {panel.gecmis.map((g) => (
                <tr key={g.id}>
                  <th scope="row"><div className="hucre-etiket">Ayar</div>{g.etiket}{g.geri_alma && <span className="soluk"> (geri alma)</span>}</th>
                  <td><div className="hucre-etiket">Eski</div>{g.eski}</td>
                  <td><div className="hucre-etiket">Yeni</div>{g.yeni}</td>
                  <td>
                    <div className="hucre-etiket">Kim, ne zaman</div>
                    {g.kim ?? "Sistem"}, {gunSaat(g.zaman)}
                    {g.etkilenen > 0 && <div className="soluk">{g.etkilenen} başvuru etkilendi</div>}
                  </td>
                  <td className="islem">
                    <button type="button" className="dugme ikincil kucuk" onClick={() => geriAlmayiOnizle(g.id)}
                      aria-label={`${g.etiket} değişikliğini geri al`}>Geri al</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
