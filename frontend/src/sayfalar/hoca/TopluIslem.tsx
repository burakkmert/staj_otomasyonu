// Toplu işlem (taslak 7). Komisyon başkanı: EK-3 Excel'i indirir (Onaylandı -> Büroda), imzalanacak
// EK-1'leri tek PDF indirir, imzalı taramayı yükler, dağılımı görüp öğrencilere dağıtır.
// Staj bürosu: yalnızca onaylanmış başvuruları görür, EK-3 Excel'ini indirir, "SGK girişi yapıldı" işaretler.
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiHatasi, dosyaIndir, ek1PdfAdresi, ek3ExcelAdresi, sgkIsaretle, taramaAdresi, taramaDagit, taramaYukle,
  topluDurum, type Dagilim, type Kullanici, type TopluDurum, type TopluSatir,
} from "../../api";
import { gunAy, gunAyHafta, gunSaat } from "../../bicim";
import { Kutu, Rozet, Yukleniyor } from "../../ortak";

const TURLER: Record<string, string> = { yaz: "yaz", donem_ici: "dönem içi" };

function DurumRozeti({ s }: { s: TopluSatir }) {
  const renk = s.durum === "stajda" ? "tamam" : s.durum === "buroda" ? "bilgi" : "uyari";
  return <Rozet renk={renk}>{s.durum_metni}</Rozet>;
}

function Liste({ veri, buro, sgk, isleniyor }: {
  veri: TopluDurum; buro: boolean; sgk: (s: TopluSatir) => void; isleniyor: number | null;
}) {
  if (veri.basvurular.length === 0) {
    return <p className="kart soluk">Bu dönemde onaylanmış başvuru yok.</p>;
  }
  return (
    <section className="kart tablo" aria-labelledby="toplu-liste">
      <div className="kart-basi"><h2 id="toplu-liste">Onaylanan başvurular <span className="soluk">({veri.basvurular.length})</span></h2></div>
      <table className="hoca-tablo">
        <thead>
          <tr>
            <th scope="col">Öğrenci</th>
            <th scope="col">Staj günleri</th>
            <th scope="col">Durum</th>
            <th scope="col">{buro ? "SGK girişi" : "İmzalı EK-1"}</th>
          </tr>
        </thead>
        <tbody>
          {veri.basvurular.map((s) => {
            const ad = s.ogrenci.ad_soyad ?? "Adı yok";
            return (
              <tr key={s.id}>
                <th scope="row">
                  <div className="hucre-etiket">Öğrenci</div>
                  {ad}
                  <div className="soluk">{s.ogrenci.ogrenci_no}</div>
                </th>
                <td>
                  <div className="hucre-etiket">Staj günleri</div>
                  <span className="bolunmez">{gunAy(s.baslangic)}</span> – <span className="bolunmez">{gunAy(s.bitis)}</span>
                </td>
                <td><div className="hucre-etiket">Durum</div><DurumRozeti s={s} /></td>
                <td>
                  <div className="hucre-etiket">{buro ? "SGK girişi" : "İmzalı EK-1"}</div>
                  {buro ? (
                    s.sgk ? (
                      <span>Yapıldı <span className="soluk">({s.sgk.kim}, {gunSaat(s.sgk.zaman)})</span></span>
                    ) : s.sgk_isaretlenebilir ? (
                      <button type="button" className="dugme kucuk" disabled={isleniyor !== null}
                        onClick={() => sgk(s)} aria-label={`${ad} için SGK girişi yapıldı olarak işaretle`}>
                        {isleniyor === s.id ? "İşaretleniyor…" : "SGK girişi yapıldı"}
                      </button>
                    ) : (
                      <span className="soluk">Liste büroya iletilince işaretlenir</span>
                    )
                  ) : s.imzali_ek1 ? (
                    <Rozet renk="tamam">Dağıtıldı</Rozet>
                  ) : (
                    <span className="soluk">Bekliyor</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

function DagilimTablosu({ dagilim, dagit, vazgec, dagitiliyor }: {
  dagilim: Dagilim; dagit: () => void; vazgec: () => void; dagitiliyor: boolean;
}) {
  const baslik = useRef<HTMLHeadingElement>(null);
  useEffect(() => baslik.current?.focus(), []);
  return (
    <section className="kart tablo" aria-labelledby="dagilim-baslik">
      <div className="kart-basi"><h2 id="dagilim-baslik" ref={baslik} tabIndex={-1}>Sayfaların dağılımı</h2></div>
      <p className="ipucu tablo-aciklama">
        Taramada {dagilim.toplam_sayfa} sayfa var; yazdırılan dosyayla aynı. Sayfalar aşağıdaki gibi ayrılacak.
        Dağıtmadan önce bütün sayfalara bakıp komisyon imzasını kontrol et.
      </p>
      <table className="hoca-tablo">
        <thead>
          <tr><th scope="col">Öğrenci</th><th scope="col">Taramadaki sayfa</th><th scope="col">İmzalı EK-1</th></tr>
        </thead>
        <tbody>
          {dagilim.dagilim.map((d) => (
            <tr key={d.basvuru_id}>
              <th scope="row">
                <div className="hucre-etiket">Öğrenci</div>
                {d.ad_soyad}<div className="soluk">{d.ogrenci_no}</div>
              </th>
              <td>
                <div className="hucre-etiket">Taramadaki sayfa</div>
                {d.ilk_sayfa === d.son_sayfa ? `${d.ilk_sayfa}. sayfa` : `${d.ilk_sayfa}-${d.son_sayfa}. sayfalar`}
              </td>
              <td><div className="hucre-etiket">İmzalı EK-1</div><Rozet renk="tamam">Eşleşti</Rozet></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="dugmeler sag-dugmeler">
        <a className="dugme ikincil" href={taramaAdresi(dagilim.tarama_id)} target="_blank" rel="noopener">
          {dagilim.toplam_sayfa} sayfanın hepsini göster
        </a>
        <button type="button" className="dugme ikincil" onClick={vazgec} disabled={dagitiliyor}>Vazgeç</button>
        <button type="button" className="dugme" onClick={dagit} disabled={dagitiliyor}>
          {dagitiliyor ? "Dağıtılıyor…" : "Öğrencilere dağıt"}
        </button>
      </div>
    </section>
  );
}

export function TopluIslem({ kullanici }: { kullanici: Kullanici }) {
  const buro = kullanici.rol === "buro";
  const [donemId, setDonemId] = useState<number | undefined>();
  const [veri, setVeri] = useState<TopluDurum | null>(null);
  const [hata, setHata] = useState("");
  const [mesaj, setMesaj] = useState("");
  const [isleniyor, setIsleniyor] = useState<string | null>(null);
  const [sgkIsleniyor, setSgkIsleniyor] = useState<number | null>(null);
  const [dagilim, setDagilim] = useState<Dagilim | null>(null);
  const dosyaGirdisi = useRef<HTMLInputElement>(null);

  const yenile = useCallback(async () => {
    try {
      setVeri(await topluDurum(donemId));
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, [donemId]);

  useEffect(() => { void yenile(); }, [yenile]);

  async function calistir(ad: string, is: () => Promise<string | void>) {
    setIsleniyor(ad);
    setHata("");
    setMesaj("");
    try {
      const sonuc = await is();
      if (sonuc) setMesaj(sonuc);
      await yenile();
    } catch (e) {
      setHata(e instanceof ApiHatasi ? e.message : "Bir hata oluştu.");
    } finally {
      setIsleniyor(null);
    }
  }

  const excel = () => calistir("excel", async () => {
    await dosyaIndir(ek3ExcelAdresi(veri?.donem.id), "EK-3.xlsx");
    return buro
      ? "EK-3 Excel listesi indirildi."
      : "EK-3 Excel listesi indirildi. Listedeki başvurular \"Büroda\" durumuna geçti; dosyayı staj bürosuna ilet.";
  });

  const pdf = () => calistir("pdf", async () => {
    await dosyaIndir(ek1PdfAdresi(veri?.donem.id), "EK-1.pdf");
    return "EK-1 formları tek PDF olarak indirildi. Sırayı bozmadan imzala ve aynı sırayla tara.";
  });

  const yukle = (dosya: File) => calistir("tarama", async () => {
    setDagilim(null);
    setDagilim(await taramaYukle(veri!.donem.id, dosya));
  });

  const dagit = () => calistir("dagit", async () => {
    const sonuc = await taramaDagit(dagilim!.tarama_id);
    setDagilim(null);
    return `${sonuc.dagitilan} öğrencinin imzalı EK-1'i başvurusuna eklendi.`;
  });

  async function sgk(s: TopluSatir) {
    setSgkIsleniyor(s.id);
    setHata("");
    setMesaj("");
    try {
      await sgkIsaretle(s.id);
      setMesaj(`${s.ogrenci.ad_soyad ?? "Öğrenci"} için SGK girişi kaydedildi; başvuru "Stajda" durumuna geçti.`);
      await yenile();
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setSgkIsleniyor(null);
    }
  }

  if (!veri && !hata) return <Yukleniyor />;

  const d = veri?.donem;
  const excelSayisi = veri?.excel_sayisi ?? 0;
  const imzalanacak = veri?.imzalanacak_sayisi ?? 0;
  const baslik = buro
    ? "Onaylanan başvurular"
    : excelSayisi === 0 ? "Onaylı başvuru yok" : `${excelSayisi} onaylı başvuruyu tamamla`;

  return (
    <>
      <div className="sayfa-basi genis-bas">
        <h1>{baslik}</h1>
        {d && (
          <p>
            {d.yil} {TURLER[d.staj_turu] ?? d.staj_turu} dönemi.
            {d.kapanis && ` Başvurular ${gunAyHafta(d.kapanis)} kapanıyor.`}
            {buro
              ? " EK-3 listesini indir; SGK girişini yaptığın her başvuruyu işaretle."
              : " Aşağıdaki üç işi sırayla yap, kalanını sistem halleder."}
          </p>
        )}
      </div>

      {veri && veri.donemler.length > 1 && (
        <div className="suzgec">
          <label>
            Dönem
            <select value={veri.donem.id} onChange={(e) => { setDagilim(null); setDonemId(Number(e.target.value)); }}>
              {veri.donemler.map((x) => (
                <option key={x.id} value={x.id}>{x.yil} {TURLER[x.staj_turu] ?? x.staj_turu}</option>
              ))}
            </select>
          </label>
        </div>
      )}

      <div aria-live="polite">
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        {mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}
      </div>

      {veri && (
        <ol className="adimlar-listesi">
          <li className="kart adim-karti">
            <span className="adim-no" aria-hidden="true">1</span>
            <div>
              <h2>EK-3 Excel listesini al</h2>
              <p>
                {buro
                  ? `Onaylanan ${excelSayisi} öğrenci okulun EK-3 dosyasında. SGK girişi için bu dosyayı kullan.`
                  : `Onaylanan ${excelSayisi} öğrenci okulun EK-3 dosyasına yazılır. Bu dosyayı staj bürosuna iletirsin.`}
              </p>
            </div>
            <button type="button" className="dugme" onClick={excel} disabled={excelSayisi === 0 || isleniyor !== null}>
              {isleniyor === "excel" ? "Hazırlanıyor…" : "EK-3 Excel indir"}
            </button>
          </li>
          {!buro && (
            <>
              <li className="kart adim-karti">
                <span className="adim-no" aria-hidden="true">2</span>
                <div>
                  <h2>EK-1 formlarını yazdırıp imzala</h2>
                  <p>
                    Formlar tek PDF olarak iner. Sırayı bozmadan komisyon bölümünü imzala.
                    {veri.son_yazdirma && ` Son indirme: ${gunSaat(veri.son_yazdirma.zaman)}, ${veri.son_yazdirma.form} form, ${veri.son_yazdirma.sayfa} sayfa.`}
                  </p>
                </div>
                <button type="button" className="dugme" onClick={pdf} disabled={imzalanacak === 0 || isleniyor !== null}>
                  {isleniyor === "pdf" ? "Hazırlanıyor…" : imzalanacak === 0 ? "İmzalanacak form yok" : `${imzalanacak} EK-1 formunu indir`}
                </button>
              </li>
              <li className="kart adim-karti">
                <span className="adim-no" aria-hidden="true">3</span>
                <div>
                  <h2>İmzalı formları geri yükle</h2>
                  <p>Hepsini tek PDF olarak tara. Sistem sayfaları öğrencilere ayırır, göndermeden önce sana gösterir.</p>
                </div>
                <div>
                  <input ref={dosyaGirdisi} id="imzali-tarama" className="gorunmez" type="file" accept=".pdf,application/pdf"
                    onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void yukle(f); }} />
                  <button type="button" className="dugme ikincil" onClick={() => dosyaGirdisi.current?.click()}
                    disabled={!veri.son_yazdirma || isleniyor !== null}
                    aria-describedby={!veri.son_yazdirma ? "tarama-ipucu" : undefined}>
                    {isleniyor === "tarama" ? "Yükleniyor…" : "İmzalı taramayı yükle"}
                  </button>
                  {!veri.son_yazdirma && <p id="tarama-ipucu" className="ipucu">Önce 2. adımdaki formları indir.</p>}
                </div>
              </li>
            </>
          )}
        </ol>
      )}

      {dagilim && (
        <DagilimTablosu dagilim={dagilim} dagit={dagit} vazgec={() => setDagilim(null)} dagitiliyor={isleniyor === "dagit"} />
      )}

      {veri && <Liste veri={veri} buro={buro} sgk={sgk} isleniyor={sgkIsleniyor} />}
    </>
  );
}
