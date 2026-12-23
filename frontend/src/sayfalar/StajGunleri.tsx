// Staj günlerini seçme: tür, kaçıncı staj, başlangıç günü, cumartesi. Bitişi ve takvimi sunucu hesaplar.
import { useEffect, useState } from "react";
import { ApiHatasi, basvuruAc, bosFormAdresi, gunleriKaydet, stajGunleri, type StajGunleri as Gunler } from "../api";
import { gunAy, gunAyHafta, gunOku, KISA_GUNLER, kisaGunAy, tamTarih } from "../bicim";
import { OGRENCIDE } from "../durum";
import { useBasvuru } from "../kancalar";
import { Kutu, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, git } from "../yonlendirme";

type Onizleme = { gunler: Gunler | null; hata: string; uygunIlkGun: string | null };

function Takvim({ gunler }: { gunler: Gunler }) {
  const haftalar: Gunler["gunler"][] = [];
  for (let i = 0; i < gunler.gunler.length; i += 7) haftalar.push(gunler.gunler.slice(i, i + 7));
  let oncekiAy = -1;
  return (
    <div className="takvim" role="table" aria-label="Staj takvimi">
      <div className="hafta" role="row">
        {KISA_GUNLER.map((g) => <span key={g} className="gun-adi" role="columnheader">{g}</span>)}
      </div>
      {haftalar.map((hafta) => (
        <div className="hafta" role="row" key={hafta[0].tarih}>
          {hafta.map((g) => {
            const { gun, ay } = kisaGunAy(g.tarih);
            const ayNo = gunOku(g.tarih).getMonth();
            const ilk = oncekiAy !== ayNo;
            oncekiAy = ayNo;
            const sinif = g.tatil && !g.sayilir && g.tarih >= gunler.baslangic && g.tarih <= gunler.bitis ? "tatil"
              : g.tarih === gunler.bitis ? "son" : g.sayilir ? "sayilir" : "";
            const etiket = `${gunAyHafta(g.tarih)}${g.sira ? `, ${g.sira}. iş günü` : g.tatil ? `, ${g.tatil}, sayılmaz` : ", sayılmaz"}`;
            return (
              <div key={g.tarih} className={`gun ${sinif}`} role="cell" aria-label={etiket}>
                <span className="tarih" aria-hidden="true">{gun} <span className={`ay${ilk ? " ilk" : ""}`}>{ay}</span></span>
                <span className="sira" aria-hidden="true">{g.sira ?? (sinif === "tatil" ? "Tatil" : "")}</span>
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}

export function StajGunleri() {
  const { donem, donemHatasi, basvuru, yukleniyor } = useBasvuru();
  const [kacinci, setKacinci] = useState(1);
  const [baslangic, setBaslangic] = useState("");
  const [cumartesi, setCumartesi] = useState(false);
  const [baskaGun, setBaskaGun] = useState(false);
  const [sebep, setSebep] = useState("");
  const [onizleme, setOnizleme] = useState<Onizleme>({ gunler: null, hata: "", uygunIlkGun: null });
  const [kayitHatasi, setKayitHatasi] = useState("");
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hazir, setHazir] = useState(false);

  // Var olan başvurunun seçimleri forma gelir; yoksa ilk uygun pazartesi seçilir.
  useEffect(() => {
    if (yukleniyor || hazir) return;
    if (basvuru) {
      setKacinci(basvuru.kacinci_staj);
      setBaslangic(basvuru.baslangic);
      setCumartesi(basvuru.cumartesi);
      if (!donem?.baslangic_secenekleri.includes(basvuru.baslangic)) setBaskaGun(true);
      if (basvuru.baslangic_sebebi) setSebep(basvuru.baslangic_sebebi);
    } else if (donem?.baslangic_secenekleri.length) {
      setBaslangic(donem.baslangic_secenekleri[0]);
    }
    setHazir(true);
  }, [yukleniyor, hazir, basvuru, donem]);

  // Seçim değişince bitiş ve takvim sunucudan yeniden alınır.
  useEffect(() => {
    if (!baslangic) return;
    let iptal = false;
    stajGunleri(baslangic, cumartesi)
      .then((g) => !iptal && setOnizleme({ gunler: g, hata: "", uygunIlkGun: null }))
      .catch((e: ApiHatasi) => {
        if (iptal) return;
        const uygun = typeof e.ayrinti?.uygun_ilk_gun === "string" ? e.ayrinti.uygun_ilk_gun : null;
        setOnizleme({ gunler: null, hata: e.message, uygunIlkGun: uygun });
      });
    return () => { iptal = true; };
  }, [baslangic, cumartesi]);

  if (yukleniyor || !hazir) return <Yukleniyor />;

  const kilitli = basvuru !== null && !OGRENCIDE.has(basvuru.durum);
  const sebepGerekli = onizleme.gunler?.sebep_gerekli ?? false;
  // EK-1 staj başlangıcından en az N gün önce yüklenmeli; bugün yüklense bile geç kalıyorsa uyarılır
  const kalanGun = baslangic && donem ? Math.round((gunOku(baslangic).getTime() - gunOku(donem.bugun).getTime()) / 86400000) : null;
  const gecBasvuru = !kilitli && donem !== null && kalanGun !== null && kalanGun < donem.en_az_gun_once;
  const tatiller = onizleme.gunler?.gunler.filter((g) => g.tatil && !g.sayilir && g.tarih >= onizleme.gunler!.baslangic && g.tarih <= onizleme.gunler!.bitis) ?? [];
  const yazTuru = donem?.staj_turleri ?? [{ tur: "yaz", acik: true }];

  async function kaydet() {
    setKayitHatasi("");
    setKaydediliyor(true);
    if (sebepGerekli && !sebep.trim()) {
      setKayitHatasi("Staj pazartesi başlamıyor. Sebebini yazmanız gerekiyor; kararı komisyon verir.");
      setKaydediliyor(false);
      return;
    }
    const secim = { kacinci_staj: kacinci, baslangic, cumartesi, baslangic_sebebi: sebepGerekli ? sebep.trim() : null };
    try {
      if (basvuru) await gunleriKaydet(basvuru.id, secim);
      else await basvuruAc(secim);
      git(ADRESLER.belgeler);
    } catch (e) {
      setKayitHatasi((e as Error).message);
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <>
      <SayfaBasi baslik="Staj günlerinizi seçin" ust="Adım 1 / 7">
        Başlangıç gününü seçin; bitiş gününü sistem hesaplar ve formlarınıza kendisi yazar.
      </SayfaBasi>
      {donemHatasi && <Kutu renk="hata" baslik="Staj günleri seçilemiyor">{donemHatasi}</Kutu>}
      {kilitli && (
        <Kutu renk="uyari" baslik="Başvurunuz kilitli">
          <p>Başvurunuzu gönderdiniz; staj günlerini artık değiştiremezsiniz. Değişiklik gerekiyorsa komisyonla görüşün.</p>
        </Kutu>
      )}
      {donem && !donem.acik && !kilitli && (
        <Kutu renk="uyari" baslik="Başvuru dönemi kapalı">
          <p>Günlerinizi seçip belgelerinizi hazırlayabilirsiniz ancak dönem açık değilken başvurunuzu gönderemezsiniz.</p>
        </Kutu>
      )}
      <div className="iki-sutun">
        <section className="kart esit" aria-labelledby="secim-baslik">
          <h2 id="secim-baslik">Staj seçimi</h2>
          <div className="secim-ikili">
            <label>
              Staj türü
              <select value="yaz" disabled={kilitli} onChange={() => undefined}>
                {yazTuru.map((t) => (
                  <option key={t.tur} value={t.tur} disabled={!t.acik}>
                    {t.tur === "yaz" ? "Yaz stajı" : "Dönem içi staj (henüz açık değil)"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Kaçıncı stajınız
              <select value={kacinci} disabled={kilitli} onChange={(e) => setKacinci(Number(e.target.value))}>
                {Array.from({ length: donem?.zorunlu_staj_sayisi ?? 2 }, (_, i) => (
                  <option key={i + 1} value={i + 1}>{i + 1}. staj</option>
                ))}
              </select>
            </label>
          </div>

          <fieldset disabled={kilitli}>
            <legend>Başlangıç günü</legend>
            {donem && donem.baslangic_secenekleri.length > 0 ? (
              <div className="gun-secenekleri">
                {donem.baslangic_secenekleri.map((g) => (
                  <button
                    key={g}
                    type="button"
                    aria-pressed={!baskaGun && baslangic === g}
                    onClick={() => { setBaskaGun(false); setBaslangic(g); }}
                  >
                    {gunAy(g)}
                  </button>
                ))}
              </div>
            ) : (
              <p className="ipucu">Bu dönem için seçilebilecek pazartesi bulunamadı.</p>
            )}
            <p className="ipucu">Yaz stajı pazartesi başlar. Başka bir iş günü seçerseniz sebebini yazarsınız; kararı komisyon verir.</p>
            {!baskaGun ? (
              <button type="button" className="ikincil" onClick={() => setBaskaGun(true)}>Başka bir gün seç</button>
            ) : (
              <div className="dikey">
                <label>
                  İstediğiniz başlangıç günü
                  <input
                    type="date"
                    value={baslangic}
                    min={donem?.en_erken_baslangic ?? undefined}
                    onChange={(e) => e.target.value && setBaslangic(e.target.value)}
                  />
                </label>
                {sebepGerekli && (
                  <>
                    <Kutu renk="uyari" baslik="Staj pazartesi başlamıyor">
                      <p>Sebebini yazmanız gerekiyor. Komisyon başvurunuzu incelerken sebebini görür ve karar verir.</p>
                    </Kutu>
                    <label>
                      Pazartesi başlamama sebebi (zorunlu)
                      <textarea value={sebep} maxLength={500} required aria-required="true"
                        onChange={(e) => setSebep(e.target.value)} />
                    </label>
                  </>
                )}
                {donem && donem.baslangic_secenekleri.length > 0 && (
                  <button
                    type="button"
                    className="baglanti"
                    onClick={() => { setBaskaGun(false); setBaslangic(donem.baslangic_secenekleri[0]); }}
                  >
                    Vazgeç, pazartesi seç
                  </button>
                )}
              </div>
            )}
          </fieldset>

          <label className="onay-kutusu">
            <input type="checkbox" checked={cumartesi} disabled={kilitli} onChange={(e) => setCumartesi(e.target.checked)} />
            <span>
              İşyerim cumartesi de çalışıyor
              <small>İşaretlerseniz cumartesiler de iş günü sayılır.</small>
            </span>
          </label>
        </section>

        <section className="kart esit" aria-labelledby="son-gun-baslik" aria-live="polite">
          {onizleme.hata ? (
            <Kutu
              renk="hata"
              baslik="Bu gün seçilemez"
              sag={onizleme.uygunIlkGun && !kilitli ? (
                <button type="button" className="ikincil" onClick={() => { setBaskaGun(!donem?.baslangic_secenekleri.includes(onizleme.uygunIlkGun!)); setBaslangic(onizleme.uygunIlkGun!); }}>
                  {gunAy(onizleme.uygunIlkGun)} seç
                </button>
              ) : undefined}
            >
              <p>{onizleme.hata}</p>
            </Kutu>
          ) : onizleme.gunler ? (
            <>
              <div>
                <div id="son-gun-baslik" className="son-gun-baslik">Stajınızın son günü</div>
                <div className="son-gun">{gunAyHafta(onizleme.gunler.bitis)}</div>
                <div className="soluk">{tamTarih(onizleme.gunler.baslangic)} başlangıç</div>
              </div>
              <Takvim gunler={onizleme.gunler} />
              <p className="ipucu">
                Büyük sayılar stajın kaçıncı iş günü olduğunu gösterir.
                {tatiller.length > 0 && ` ${tatiller.map((t) => `${gunAy(t.tarih)} (${t.tatil})`).join(", ")} resmi tatil olduğu için sayılmadı.`}
              </p>
            </>
          ) : (
            <h2 id="son-gun-baslik" className="son-gun-baslik">Başlangıç gününü seçtiğinizde bitiş günü burada görünür.</h2>
          )}
          {gecBasvuru && onizleme.gunler && (
            <Kutu renk="uyari" baslik="Stajınız geçersiz sayılabilir">
              <p>
                EK-1 staj başlangıcından en az {donem!.en_az_gun_once} gün önce yüklenmelidir. Başvurunuzu yine de
                gönderebilirsiniz; başvurunuz komisyona işaretli gider ve kararı komisyon verir.
              </p>
            </Kutu>
          )}
          {kayitHatasi && <Kutu renk="hata" baslik="Kaydedilemedi">{kayitHatasi}</Kutu>}
          <div className="dugmeler">
            {!kilitli && (
              <button type="button" className="dugme" disabled={!onizleme.gunler || kaydediliyor} onClick={kaydet}>
                {kaydediliyor ? "Kaydediliyor…" : "Günleri kaydet"}
              </button>
            )}
            <a className="ikincil" href={bosFormAdresi("EK-1")} download>Boş EK-1 formunu indir</a>
          </div>
        </section>
      </div>
    </>
  );
}
