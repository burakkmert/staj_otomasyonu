// Toplu işlem (taslak 7). Komisyon (başkan ya da üye): EK-3 Excel'i indirir (Onaylandı -> Büroda),
// öğrencinin ıslak imzalı EK-1'ini teslim aldığını işaretler. Staj bürosu: yalnızca onaylanmış
// başvuruları görür, EK-3 Excel'ini indirir, her başvurunun SGK listesi son gününü görür ve
// "SGK girişi yapıldı" işaretler.
import { useCallback, useEffect, useState } from "react";
import {
  ApiHatasi, dosyaIndir, ek3ExcelAdresi, islakEk1Isaretle, sgkIsaretle, topluDurum,
  type Kullanici, type TopluDurum, type TopluSatir,
} from "../../api";
import { gunAy, gunAyHafta, gunSaat, tamTarih } from "../../bicim";
import { BosDurum } from "../../bilesenler/BosDurum";
import { Dugme } from "../../bilesenler/Dugme";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../../ortak";

const TURLER: Record<string, string> = { yaz: "yaz", donem_ici: "dönem içi" };

function DurumRozeti({ s }: { s: TopluSatir }) {
  const renk = s.durum === "stajda" ? "tamam" : s.durum === "buroda" ? "bilgi" : "uyari";
  return <Rozet renk={renk}>{s.durum_metni}</Rozet>;
}

function Liste({ veri, buro, sgk, islak, isleniyor }: {
  veri: TopluDurum; buro: boolean; sgk: (s: TopluSatir) => void; islak: (s: TopluSatir) => void; isleniyor: number | null;
}) {
  if (veri.basvurular.length === 0) {
    return <div className="kart"><BosDurum baslik="Bu dönemde onaylanmış başvuru yok.">Komisyonun onayladığı başvurular burada listelenir.</BosDurum></div>;
  }
  return (
    <section className="kart tablo" aria-labelledby="toplu-liste">
      <div className="kart-basi"><h2 id="toplu-liste">Onaylanan başvurular <span className="soluk">({veri.basvurular.length})</span></h2></div>
      <table className="hoca-tablo">
        <thead>
          <tr>
            <th scope="col">Öğrenci</th>
            <th scope="col">Staj günleri</th>
            <th scope="col">SGK listesi son günü</th>
            <th scope="col">Durum</th>
            <th scope="col">{buro ? "SGK girişi" : "Islak imzalı EK-1"}</th>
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
                <td>
                  <div className="hucre-etiket">SGK listesi son günü</div>
                  <span className="bolunmez">{tamTarih(s.sgk_son_gun)}</span>
                </td>
                <td><div className="hucre-etiket">Durum</div><DurumRozeti s={s} /></td>
                <td>
                  <div className="hucre-etiket">{buro ? "SGK girişi" : "Islak imzalı EK-1"}</div>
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
                  ) : s.islak_ek1 ? (
                    <span>
                      <Rozet renk="tamam">Teslim alındı</Rozet>{" "}
                      <span className="soluk">({s.islak_ek1.kim}, {gunSaat(s.islak_ek1.zaman)})</span>
                    </span>
                  ) : s.islak_isaretlenebilir ? (
                    <button type="button" className="dugme kucuk ikincil" disabled={isleniyor !== null}
                      onClick={() => islak(s)} aria-label={`${ad} için ıslak imzalı EK-1 teslim alındı olarak işaretle`}>
                      {isleniyor === s.id ? "İşaretleniyor…" : "Teslim alındı"}
                    </button>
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

export function TopluIslem({ kullanici }: { kullanici: Kullanici }) {
  const buro = kullanici.rol === "buro";
  const [donemId, setDonemId] = useState<number | undefined>();
  const [veri, setVeri] = useState<TopluDurum | null>(null);
  const [hata, setHata] = useState("");
  const [mesaj, setMesaj] = useState("");
  const [isleniyor, setIsleniyor] = useState<string | null>(null);
  const [sgkIsleniyor, setSgkIsleniyor] = useState<number | null>(null);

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

  async function islak(s: TopluSatir) {
    setSgkIsleniyor(s.id);
    setHata("");
    setMesaj("");
    try {
      await islakEk1Isaretle(s.id, true);
      setMesaj(`${s.ogrenci.ad_soyad ?? "Öğrenci"} için ıslak imzalı EK-1 teslim alındı olarak işaretlendi.`);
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
  const baslik = buro
    ? "Onaylanan başvurular"
    : excelSayisi === 0 ? "Onaylı başvuru yok" : `${excelSayisi} onaylı başvuruyu tamamla`;

  return (
    <>
      <SayfaBasi baslik={baslik} ust={buro ? "Staj bürosu" : "Toplu işlem"} genis>
        {d && (
          <>
            {d.yil} {TURLER[d.staj_turu] ?? d.staj_turu} dönemi.
            {d.kapanis && ` Başvurular ${gunAyHafta(d.kapanis)} kapanıyor.`}
            {buro
              ? " EK-3 listesini indirin; SGK girişini yaptığınız her başvuruyu işaretleyin."
              : " EK-3 listesini indirip büroya iletin; öğrenci ıslak imzalı EK-1'ini getirince listeden işaretleyin."}
          </>
        )}
      </SayfaBasi>

      {veri && veri.donemler.length > 1 && (
        <div className="suzgec">
          <label>
            Dönem
            <select value={veri.donem.id} onChange={(e) => setDonemId(Number(e.target.value))}>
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
                  ? `Onaylanan ${excelSayisi} öğrenci okulun EK-3 dosyasında. SGK girişi için bu dosyayı kullanın.`
                  : `Onaylanan ${excelSayisi} öğrenci okulun EK-3 dosyasına yazılır. Bu dosyayı staj bürosuna iletirsiniz.`}
              </p>
            </div>
            <Dugme simge="indir" onClick={excel} disabled={excelSayisi === 0 || (isleniyor !== null && isleniyor !== "excel")}
              yukleniyor={isleniyor === "excel"}>EK-3 Excel indir</Dugme>
          </li>
        </ol>
      )}

      {veri && <Liste veri={veri} buro={buro} sgk={sgk} islak={islak} isleniyor={sgkIsleniyor} />}
    </>
  );
}
