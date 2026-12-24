// Hoca: başvurular (taslak 5). Dikkat isteyen başvurular üstte ve ayrı; rutin bakılacaklar altta.
// Durum sekmesine, öğrenciye ve döneme göre süzülür.
import { useCallback, useEffect, useState } from "react";
import {
  denetimRaporuAdresi, dosyaIndir, hocaBasvurulari, type HocaListesi, type HocaSatiri, type Kullanici,
} from "../../api";
import { gunAy, gunAyHafta, tamTarih } from "../../bicim";
import { BosDurum } from "../../bilesenler/BosDurum";
import { Dugme, DugmeBag } from "../../bilesenler/Dugme";
import { Simge, type SimgeAdi } from "../../bilesenler/Simge";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../../ortak";
import { incelemeAdresi } from "../../yonlendirme";

const TURLER: Record<string, string> = { yaz: "yaz", donem_ici: "dönem içi" };

function Satir({ b }: { b: HocaSatiri }) {
  const ad = b.ogrenci.ad_soyad ?? "Adı yok";
  return (
    <tr className={b.isaretli ? "dikkatli" : undefined}>
      <th scope="row">
        <div className="hucre-etiket">Öğrenci</div>
        {ad}
        <div className="soluk">{b.ogrenci.ogrenci_no}</div>
        {/* Bilgi, engel değil: öğrenci yalnızca kişisel e-postasıyla girdi */}
        {!b.ogrenci.okul_dogrulandi && <div><Rozet renk="sade">Okul e-postası doğrulanmadı</Rozet></div>}
      </th>
      <td>
        <div className="hucre-etiket">Staj günleri</div>
        <span className="bolunmez">{gunAy(b.baslangic)}</span> – <span className="bolunmez">{gunAy(b.bitis)}</span>
        <div className="soluk">{b.kacinci_staj}. {TURLER[b.donem.staj_turu] ?? b.donem.staj_turu} stajı</div>
      </td>
      <td>
        <div className="hucre-etiket">İşyeri</div>
        {b.isyeri ?? <span className="soluk">Okunmadı</span>}
      </td>
      <td>
        <div className="hucre-etiket">Dikkat edilecek</div>
        {b.dikkat.length > 0 ? (
          <ul className="etiket-listesi">
            {b.dikkat.map((d) => <li key={d}><Rozet renk="uyari">{d}</Rozet></li>)}
          </ul>
        ) : b.rutin.length > 0 ? (
          <span className="soluk">Yalnızca rutin bakış: {b.rutin.length} madde</span>
        ) : (
          <span className="soluk">Sorun bulunmadı</span>
        )}
        {b.dikkat.length === 0 && <div className="soluk kucuk-yazi">{b.durum_metni}</div>}
      </td>
      <td className="islem">
        <DugmeBag tur={b.isaretli ? "birincil" : "ikincil"} boyut="kucuk" href={incelemeAdresi(b.id)} aria-label={`${ad} başvurusunu incele`} sagSimge="sag">İncele</DugmeBag>
      </td>
    </tr>
  );
}

function Tablo({ baslik, satirlar, aciklama }: { baslik: string; satirlar: HocaSatiri[]; aciklama: string }) {
  if (satirlar.length === 0) return null;
  const id = `tablo-${baslik.replace(/\s+/g, "-").toLowerCase()}`;
  return (
    <section className="kart tablo" aria-labelledby={id}>
      <div className="kart-basi">
        <h2 id={id}>{baslik} <span className="soluk">({satirlar.length})</span></h2>
      </div>
      <p className="ipucu tablo-aciklama">{aciklama}</p>
      <table className="hoca-tablo">
        <thead>
          <tr>
            <th scope="col">Öğrenci</th>
            <th scope="col">Staj günleri</th>
            <th scope="col">İşyeri</th>
            <th scope="col">Dikkat edilecek</th>
            <th scope="col"><span className="gorunmez">İşlem</span></th>
          </tr>
        </thead>
        <tbody>
          {satirlar.map((b) => <Satir key={b.id} b={b} />)}
        </tbody>
      </table>
    </section>
  );
}

function SayiKarti({ simge, sayi, yazi, dikkat }: { simge: SimgeAdi; sayi: number; yazi: string; dikkat?: boolean }) {
  return (
    <div className={`sayi-karti${dikkat ? " dikkat" : ""}`} role="listitem">
      <span className="siradaki-karo" aria-hidden="true">
        <Simge ad={simge} boyut={22} />
      </span>
      <div><b>{sayi}</b><span>{yazi}</span></div>
    </div>
  );
}

export function HocaBasvurular({ kullanici }: { kullanici: Kullanici }) {
  const [sekme, setSekme] = useState("bekleyen");
  const [ogrenci, setOgrenci] = useState("");
  const [aranan, setAranan] = useState("");
  const [donemId, setDonemId] = useState("");
  const [liste, setListe] = useState<HocaListesi | null>(null);
  const [hata, setHata] = useState("");
  const [raporHatasi, setRaporHatasi] = useState("");
  const [raporIniyor, setRaporIniyor] = useState(false);

  // Arama kutusuna yazmayı bırakınca (0,3 sn) süzülür.
  useEffect(() => {
    const z = window.setTimeout(() => setAranan(ogrenci), 300);
    return () => window.clearTimeout(z);
  }, [ogrenci]);

  const yenile = useCallback(async () => {
    try {
      setListe(await hocaBasvurulari({ sekme, ogrenci: aranan, donem_id: donemId }));
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, [sekme, aranan, donemId]);

  useEffect(() => { void yenile(); }, [yenile]);

  async function raporIndir(id?: number) {
    setRaporIniyor(true);
    setRaporHatasi("");
    try {
      await dosyaIndir(denetimRaporuAdresi(id), "denetim_raporu.xlsx");
    } catch (e) {
      setRaporHatasi((e as Error).message);
    } finally {
      setRaporIniyor(false);
    }
  }

  if (!liste && !hata) return <Yukleniyor />;

  const bugun = new Date().toLocaleDateString("sv-SE");

  const bekleyen = liste?.sekmeler.find((s) => s.ad === "bekleyen")?.sayi ?? 0;
  const donem = liste?.donemler.find((d) => String(d.id) === donemId) ?? liste?.donemler[0];
  const dikkatli = liste?.basvurular.filter((b) => b.isaretli) ?? [];
  const rutin = liste?.basvurular.filter((b) => !b.isaretli) ?? [];

  return (
    <>
      <SayfaBasi baslik="Başvurular" genis>
        {bekleyen === 0 ? "Bekleyen başvuru yok." : `${bekleyen} başvuru incelemenizi bekliyor.`}
        {donem && ` ${donem.yil} ${TURLER[donem.staj_turu] ?? donem.staj_turu} dönemi`}
        {donem?.kapanis && `; başvurular ${gunAyHafta(donem.kapanis)} kapanıyor.`}
      </SayfaBasi>

      {liste && (
        <div className="sayilar" role="list" aria-label="Özet">
          <SayiKarti simge="gelen" sayi={bekleyen} yazi="Bekleyen" />
          <SayiKarti simge="dikkat" sayi={dikkatli.length} yazi="Dikkat isteyen" dikkat={dikkatli.length > 0} />
          <SayiKarti simge="takvim" sayi={liste.basvurular.filter((b) => b.gonderim_zamani?.slice(0, 10) === bugun).length} yazi="Bugün gelen" />
        </div>
      )}

      {hata && <Kutu renk="hata" baslik="Başvurular yüklenemedi">{hata}</Kutu>}
      {!liste?.karar_verebilir && liste && (
        <Kutu renk="bilgi">
          {kullanici.rol_metni} olarak başvuruları görebilirsiniz. Belgeyi açmak, onay, düzeltme, ret ve geç başvuru istisnası
          komisyon başkanındadır.
        </Kutu>
      )}

      {liste && (
        <>
          <div className="suzgec">
            <label className="suzgec-arama">
              Öğrenci ara
              <input type="search" placeholder="Ad ya da öğrenci no" value={ogrenci}
                onChange={(e) => setOgrenci(e.target.value)} />
            </label>
            <label>
              Dönem
              <select value={donemId} onChange={(e) => setDonemId(e.target.value)}>
                <option value="">Bütün dönemler</option>
                {liste.donemler.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.yil} {TURLER[d.staj_turu] ?? d.staj_turu}{d.acilis && d.kapanis ? ` (${tamTarih(d.acilis)} – ${tamTarih(d.kapanis)})` : ""}
                  </option>
                ))}
              </select>
            </label>
            {liste.karar_verebilir && (
              <Dugme tur="ikincil" simge="tablo" yukleniyor={raporIniyor} onClick={() => raporIndir(donem?.id)}>
                {`Denetim raporu (Excel)${donem ? `: ${donem.yil}` : ""}`}
              </Dugme>
            )}
          </div>
          {raporHatasi && <Kutu renk="hata">{raporHatasi}</Kutu>}

          <div className="sekmeler" role="group" aria-label="Başvuru durumu">
            {[...liste.sekmeler, { ad: "hepsi", metin: "Hepsi", sayi: liste.sekmeler.reduce((t, s) => t + s.sayi, 0) }].map((s) => (
              <button key={s.ad} type="button" aria-pressed={sekme === s.ad} onClick={() => setSekme(s.ad)}>
                {s.metin} <span className="sayi">{s.sayi}</span>
              </button>
            ))}
          </div>

          <div aria-live="polite">
            {liste.basvurular.length === 0 && (
              <div className="kart">
                <BosDurum baslik="Bu süzgeçle eşleşen başvuru yok.">
                  Başka bir durum sekmesi seçin ya da aramayı temizleyin.
                </BosDurum>
              </div>
            )}
          </div>
          <Tablo baslik="Dikkat isteyenler" satirlar={dikkatli}
            aciklama="Öğrencinin düzelttiği bilgi, net görülemeyen kaşe ya da imza, yurt dışı stajı, pazartesi dışı başlangıç ya da geç başvuru gibi bu başvuruya özgü konular." />
          <Tablo baslik="Rutin bakılacaklar" satirlar={rutin}
            aciklama="Yalnızca her başvuruda bakılan maddeler var (ör. 10. madde: işyerinin alanı)." />
        </>
      )}
    </>
  );
}
