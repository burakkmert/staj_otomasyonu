// Hoca: başvuru inceleme (taslak 6). Solda belge, sağda okunan bilgiler ve kontrol sonuçları.
// Telefonda belge ve bilgiler alt alta. Karar (onayla / düzeltme iste / reddet) komisyonda (başkan ya da
// üye; birinin kararı yeterli); düzeltme ve ret için gerekçe zorunlu. "İncelemeye aldım" başvuruyu kilitler
// (öğrenci geri çekemez). İptal ve tarih değişikliği taleplerine komisyon karar verir; danışman tamamlanan
// stajı "OBS'ye işlendi" diye işaretler. Her geçiş kim, ne zaman, neden bilgisiyle altta listelenir.
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import {
  basvuruIncele, belgeAdresi, gecIstisnaTani, incelemeyeAl, kararVer, obsIsaretle, talepKarari,
  type DenetimMaddesi, type Inceleme as IncelemeVerisi, type Karar, type Kontrol, type Talep,
} from "../../api";
import { gunAy, gunSaat, okunur, tamTarih } from "../../bicim";
import { BELGE_ADI, type BelgeTuru, type Renk } from "../../durum";
import { BosDurum } from "../../bilesenler/BosDurum";
import { Dugme, DugmeBag } from "../../bilesenler/Dugme";
import { OnayPenceresi } from "../../bilesenler/OnayPenceresi";
import { useTost } from "../../bilesenler/Tost";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../../ortak";
import { ADRESLER } from "../../yonlendirme";
import { StajSonuInceleme } from "./StajSonuInceleme";

const SONUC: Record<Kontrol["sonuc"], [string, Renk]> = {
  gecti: ["Geçti", "tamam"],
  ogrenci_duzeltmeli: ["Öğrenci düzeltmeli", "hata"],
  hocaya_duser: ["Size düşüyor", "uyari"],
  durur: ["Durdu", "hata"],
};

const DURUM_RENGI: Record<string, Renk> = {
  komisyonda: "bilgi", onaylandi: "tamam", duzeltme_istendi: "uyari", reddedildi: "hata",
};

/** Geç başvuru (EK-1 staj başlangıcından 10 günden az önce yüklendi): başkan istisna tanıyabilir.
 *  Öğrenci istisnayı görmez; istisna işlem kaydına yazılır. */
function GecBasvuru({ veri, degisti }: { veri: IncelemeVerisi; degisti: (v: IncelemeVerisi) => void }) {
  const [not, setNot] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  if (!veri.gec_basvuru && !veri.gec_istisna) return null;

  async function tani(e: FormEvent) {
    e.preventDefault();
    setBekle(true);
    setHata("");
    try {
      degisti(await gecIstisnaTani(veri.id, not.trim() || null));
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  if (veri.gec_istisna) {
    return (
      <Kutu renk="tamam" baslik="Geç başvuruya istisna tanındı">
        {veri.gec_istisna.veren} · {gunSaat(veri.gec_istisna.zaman)}
        {veri.gec_istisna.not && <div>Not: “{veri.gec_istisna.not}”</div>}
      </Kutu>
    );
  }
  return (
    <Kutu renk="uyari" baslik="Geç başvuru">
      <p>EK-1 staj başlangıcından en az 10 gün önce yüklenmedi. Öğrenciye “Stajınız geçersiz sayılabilir” uyarısı gösterildi.</p>
      {veri.istisna_taninabilir && (
        <form className="duzeltme" onSubmit={tani} noValidate>
          <label>
            Not (isteğe bağlı, öğrenci görmez)
            <textarea rows={2} maxLength={1000} value={not} onChange={(e) => setNot(e.target.value)} />
          </label>
          {hata && <Kutu renk="hata">{hata}</Kutu>}
          <div className="dugmeler">
            <button type="submit" className="dugme kucuk" disabled={bekle}>İstisna tanı</button>
          </div>
        </form>
      )}
    </Kutu>
  );
}

function Belge({ tur, veri }: { tur: BelgeTuru; veri: IncelemeVerisi }) {
  const belge = veri.belgeler[tur];
  if (!belge) return null;
  const adres = belgeAdresi(belge.id);
  const id = `belge-${tur}`;
  return (
    <section className="kart belge-kart" aria-labelledby={id}>
      <div className="kart-basi">
        <h2 id={id}>{BELGE_ADI[tur]}</h2>
        {veri.belge_acabilir && <a href={adres} target="_blank" rel="noopener">Yeni sekmede aç</a>}
      </div>
      {veri.belge_acabilir ? (
        belge.mime_turu === "application/pdf" ? (
          <iframe className="belge-gorunum" src={adres} title={`Öğrencinin yüklediği ${BELGE_ADI[tur]}`} />
        ) : (
          <img className="belge-gorunum" src={adres} alt={`Öğrencinin yüklediği ${BELGE_ADI[tur]}`} />
        )
      ) : (
        <Kutu renk="bilgi">Belgeyi yalnızca komisyon başkanı açabilir. Okunan bilgiler sağdaki sekmelerde.</Kutu>
      )}
      <div className="soluk">{belge.ad} · {gunSaat(belge.yukleme)} yüklendi</div>
    </section>
  );
}

/** Düzeltme ya da ret: gerekçe zorunlu, onay penceresinde yazılır; öğrenci gerekçeyi görür. */
function KararPenceresi({ veri, karar, vazgec, bitti }: {
  veri: IncelemeVerisi; karar: Exclude<Karar, "onayla"> | null; vazgec: () => void; bitti: (v: IncelemeVerisi) => void;
}) {
  const [metin, setMetin] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const kutu = useRef<HTMLTextAreaElement>(null);
  const ret = karar === "reddet";

  useEffect(() => { setMetin(""); setHata(""); }, [karar]);

  async function gonder() {
    if (!karar) return;
    if (!metin.trim()) {
      setHata(ret ? "Ret nedenini yazın; öğrenci bunu görecek." : "Öğrencinin neyi düzelteceğini yazın.");
      kutu.current?.focus();
      return;
    }
    setBekle(true);
    setHata("");
    try {
      bitti(await kararVer(veri.id, karar, metin.trim()));
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <OnayPenceresi
      acik={!!karar}
      baslik={ret ? "Başvuruyu reddet" : "Düzeltme iste"}
      onayYazisi="Öğrenciye gönder"
      tehlikeli={ret}
      yukleniyor={bekle}
      onOnay={() => void gonder()}
      onVazgec={vazgec}
    >
      <p>{ret ? "Ret kararı öğrenciye bildirilir; gerekçenizi görür." : "Başvuru öğrenciye geri döner; yazdığınız notu görür ve düzeltip yeniden gönderir."}</p>
      <label>
        {ret ? "Ret nedeni (zorunlu)" : "Öğrenci neyi düzeltsin? (zorunlu)"}
        <textarea ref={kutu} rows={4} maxLength={2000} value={metin} onChange={(e) => setMetin(e.target.value)} autoFocus
          aria-invalid={!!hata || undefined} aria-describedby={hata ? "karar-hata" : undefined} />
      </label>
      {hata && <p id="karar-hata" className="hata-yazi" role="alert">{hata}</p>}
    </OnayPenceresi>
  );
}

/** Komisyon "İncelemeye aldım" der: başvuru kilitlenir, öğrenci geri çekemez. */
function IncelemeKilidi({ veri, degisti }: { veri: IncelemeVerisi; degisti: (v: IncelemeVerisi) => void }) {
  const [hata, setHata] = useState("");
  if (veri.inceleme_kilidi) {
    return (
      <p className="soluk kucuk-yazi">
        İncelemeye alındı: {veri.inceleme_kilidi.kim} · {gunSaat(veri.inceleme_kilidi.zaman)}. Öğrenci artık geri çekemez.
      </p>
    );
  }
  if (!veri.incelemeye_alinabilir) return null;
  async function al() {
    setHata("");
    try {
      degisti(await incelemeyeAl(veri.id));
    } catch (e) {
      setHata((e as Error).message);
    }
  }
  return (
    <div className="dugmeler">
      <Dugme tur="ikincil" boyut="kucuk" simge="kilit" onClick={() => void al()}>İncelemeye aldım</Dugme>
      <span className="soluk kucuk-yazi">Öğrenci, siz incelemeye alana kadar başvurusunu geri çekebilir.</span>
      {hata && <Kutu renk="hata">{hata}</Kutu>}
    </div>
  );
}

function TalepSatiri({ t, veri, degisti }: { t: Talep; veri: IncelemeVerisi; degisti: (v: IncelemeVerisi) => void }) {
  const [not, setNot] = useState("");
  const [hata, setHata] = useState("");
  async function karar(k: "kabul" | "ret") {
    setHata("");
    try {
      degisti(await talepKarari(t.id, k, not.trim() || null));
    } catch (e) {
      setHata((e as Error).message);
    }
  }
  return (
    <li>
      <div className="soluk kucuk-yazi">{gunSaat(t.olusturma)}</div>
      <div>
        <b>{t.tur_metni}</b>
        {t.yeni_baslangic && ` · yeni başlangıç ${tamTarih(t.yeni_baslangic)}`}{" "}
        <Rozet renk={t.durum === "kabul" ? "tamam" : t.durum === "ret" ? "hata" : "uyari"}>{t.durum_metni}</Rozet>
      </div>
      <div>Öğrencinin sebebi: “{t.sebep}”</div>
      {t.karar_notu && <div className="soluk">Not: {t.karar_notu}</div>}
      {t.karar_veren && <div className="soluk kucuk-yazi">{t.karar_veren}{t.karar_zamani && ` · ${gunSaat(t.karar_zamani)}`}</div>}
      {t.durum === "bekliyor" && veri.talep_karari_verebilir && (
        <div className="dikey">
          <label>
            Not (ret için zorunlu, öğrenci görür)
            <textarea rows={2} maxLength={1000} value={not} onChange={(e) => setNot(e.target.value)} />
          </label>
          {hata && <Kutu renk="hata">{hata}</Kutu>}
          <div className="dugmeler">
            <button type="button" className="dugme kucuk" onClick={() => void karar("kabul")}>Talebi kabul et</button>
            <button type="button" className="ikincil kucuk" onClick={() => void karar("ret")}>Talebi reddet</button>
          </div>
        </div>
      )}
    </li>
  );
}

function Talepler({ veri, degisti }: { veri: IncelemeVerisi; degisti: (v: IncelemeVerisi) => void }) {
  if (veri.talepler.length === 0) return null;
  return (
    <section className="kart" aria-labelledby="talepler-baslik">
      <h2 id="talepler-baslik">İptal ve tarih değişikliği talepleri</h2>
      <ol className="gecmis">
        {[...veri.talepler].reverse().map((t) => <TalepSatiri key={t.id} t={t} veri={veri} degisti={degisti} />)}
      </ol>
    </section>
  );
}

/** Danışman: tamamlanan staj OBS'ye işlendi mi. */
function Obs({ veri, degisti }: { veri: IncelemeVerisi; degisti: (v: IncelemeVerisi) => void }) {
  const [hata, setHata] = useState("");
  if (!veri.obs && !veri.obs_isaretlenebilir) return null;
  async function isaretle() {
    setHata("");
    try {
      degisti(await obsIsaretle(veri.id));
    } catch (e) {
      setHata((e as Error).message);
    }
  }
  return (
    <section className="kart" aria-labelledby="obs-baslik">
      <h2 id="obs-baslik">OBS</h2>
      {veri.staj_sonucu?.sonuc === "basarili" && (
        <p><b>Staj başarılı</b>: {veri.staj_sonucu.kabul_gun} iş günü kabul edildi.</p>
      )}
      {veri.obs ? (
        <p>OBS'ye işlendi: {veri.obs.kim} · {gunSaat(veri.obs.zaman)}</p>
      ) : (
        <>
          {hata && <Kutu renk="hata">{hata}</Kutu>}
          <button type="button" className="dugme kucuk" onClick={() => void isaretle()}>OBS'ye işlendi</button>
        </>
      )}
    </section>
  );
}

const GECMIS_ADLARI: Record<string, string> = {
  gec_istisna: "Geç başvuruya istisna", incelemeye_alindi: "İncelemeye alındı", geri_cekildi: "Öğrenci geri çekti",
  talep: "Öğrencinin talebi", talep_karari: "Talep kararı", obs_islendi: "OBS'ye işlendi",
};

/** Altta yapışık karar çubuğu: incelemeye alma, onay, düzeltme ve ret. */
function KararCubugu({ veri, degisti }: { veri: IncelemeVerisi; degisti: (v: IncelemeVerisi) => void }) {
  const [form, setForm] = useState<Exclude<Karar, "onayla"> | null>(null);
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const tost = useTost();

  function bitti(v: IncelemeVerisi, mesaj: string) {
    setForm(null);
    tost(mesaj);
    degisti(v);
  }

  async function onayla() {
    setBekle(true);
    setHata("");
    try {
      bitti(await kararVer(veri.id, "onayla", null), "Başvuru onaylandı.");
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  const kilitGoster = !!veri.inceleme_kilidi || veri.incelemeye_alinabilir;
  if (!veri.karar_verebilir && !kilitGoster) return null;

  return (
    <section className="karar-cubugu" aria-labelledby="karar-baslik">
      <h2 id="karar-baslik" className="gorunmez">Kararınız</h2>
      <div className="dikey" style={{ flex: "1 1 260px", gap: 6 }}>
        <IncelemeKilidi veri={veri} degisti={degisti} />
        {!veri.karar_verebilir && (
          <p className="soluk kucuk-yazi">
            {veri.belge_acabilir
              ? `Bu başvuru "${veri.durum_metni}" durumunda; yalnızca komisyondaki başvuruya karar verilir.`
              : "Kararı komisyon verir."}
          </p>
        )}
        {hata && <Kutu renk="hata">{hata}</Kutu>}
      </div>
      {veri.karar_verebilir && (
        <div className="dugmeler">
          <Dugme tur="ikincil" simge="kalem" onClick={() => setForm("duzeltme")}>Düzeltme iste</Dugme>
          <Dugme tur="sessiz" simge="carpi" onClick={() => setForm("reddet")}>Reddet</Dugme>
          <Dugme simge="tamam" yukleniyor={bekle} onClick={onayla}>Onayla</Dugme>
        </div>
      )}
      <KararPenceresi veri={veri} karar={form} vazgec={() => setForm(null)}
        bitti={(v) => bitti(v, form === "reddet" ? "Başvuru reddedildi." : "Düzeltme istendi; öğrenci gerekçenizi görecek.")} />
    </section>
  );
}

/** Sistemde doldurulan formda belgede girilenle tutmayan, net okunamayan ya da elle değiştirilmiş alanlar. */
function Tutmayanlar({ veri }: { veri: IncelemeVerisi }) {
  const satirlar = (["EK-1", "EK-2"] as BelgeTuru[]).flatMap((tur) => {
    const b = veri.belgeler[tur];
    if (!b?.dogrulama) return [];
    return Object.entries(b.alanlar ?? {})
      .filter(([, a]) => a.uyum === "farkli" || a.uyum === "belirsiz" || a.elle === "evet" || a.elle === "emin_degil")
      .map(([alan, a]) => ({ tur, alan, a }));
  });
  if (satirlar.length === 0) return null;
  return (
    <section className="kart vurgulu" aria-labelledby="tutmayan-baslik">
      <h2 id="tutmayan-baslik">Belgede girilen bilgilerle tutmayanlar</h2>
      {satirlar.map(({ tur, alan, a }) => (
        <div key={`${tur}-${alan}`} className="karsilastir">
          <h3>
            {tur}: {a.etiket}{" "}
            {a.elle === "evet" && <Rozet renk="hata">Elle değiştirilmiş</Rozet>}
            {a.elle === "emin_degil" && <Rozet renk="uyari">Elle değiştirilmiş olabilir</Rozet>}
            {a.itiraz && <Rozet renk="uyari">Öğrenci: yanlış okunmuş</Rozet>}
          </h3>
          <dl>
            <div><dt>Sistemde girilen</dt><dd>{a.deger ? okunur(alan, a.deger) : "Boş"}</dd></div>
            <div>
              <dt>Belgede</dt>
              <dd>{a.uyum === "belirsiz" ? "Net okunamadı" : a.uyum === "farkli" ? (a.belgede ? okunur(alan, a.belgede) : "Boş") : "Aynı"}</dd>
            </div>
          </dl>
        </div>
      ))}
      <p className="ipucu">Belgede ne yazdığına bakın. Elle değiştirilmiş ya da üstü çizilmiş alan her zaman size işaretli gelir.</p>
    </section>
  );
}

function Duzeltilenler({ veri }: { veri: IncelemeVerisi }) {
  // "Yanlış okunmuş" itirazları yukarıdaki karşılaştırmada görünür
  const liste = veri.duzeltilen_bilgiler.filter((d) => !veri.belgeler[d.belge as BelgeTuru]?.alanlar?.[d.alan]?.itiraz);
  if (liste.length === 0) return null;
  const etiket = (tur: string, alan: string) => {
    const b = veri.belgeler[tur as BelgeTuru];
    return b?.alanlar?.[alan]?.etiket ?? b?.isaretler?.[alan]?.etiket ?? alan;
  };
  return (
    <section className="kart vurgulu" aria-labelledby="duzeltilen-baslik">
      <h2 id="duzeltilen-baslik">Öğrencinin düzelttiği bilgiler</h2>
      {liste.map((d) => (
        <div key={`${d.belge}-${d.alan}`} className="karsilastir">
          <h3>{d.belge}: {etiket(d.belge, d.alan)}</h3>
          <dl>
            <div><dt>Formdan okunan</dt><dd>{d.okunan ? okunur(d.alan, d.okunan) : "Boş"}</dd></div>
            <div><dt>Öğrencinin yazdığı</dt><dd>{d.duzeltilen === "var" ? "Formumda var" : d.duzeltilen ? okunur(d.alan, d.duzeltilen) : "Boş"}</dd></div>
          </dl>
        </div>
      ))}
      <p className="ipucu">Formda ne yazdığına belgeden bakın; form öğrencinin yazdığını tutmuyorsa düzeltme isteyin.</p>
    </section>
  );
}

function Maddeler({ baslik, kontroller, aciklama, renk }: { baslik: string; kontroller: Kontrol[]; aciklama?: string; renk?: Renk }) {
  if (kontroller.length === 0) return null;
  const id = `madde-${baslik.replace(/\s+/g, "-").toLowerCase()}`;
  return (
    <section className="kart" aria-labelledby={id}>
      <h2 id={id}>{baslik}</h2>
      {aciklama && <p className="ipucu">{aciklama}</p>}
      <ul className="maddeler">
        {kontroller.map((k) => (
          <li key={k.no}>
            <span className="madde-no">{k.no}.</span>
            <div>
              <div>{k.mesaj ?? k.aciklama}</div>
              {k.mesaj && <div className="soluk kucuk-yazi">{k.aciklama}</div>}
            </div>
            {renk && <Rozet renk={renk}>{SONUC[k.sonuc][0]}</Rozet>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Bilgiler({ veri }: { veri: IncelemeVerisi }) {
  const satirlar = [...veri.ek3.ogrenci_bilgileri, ...veri.ek3.isletme_bilgileri];
  return (
    <section className="kart tablo" aria-labelledby="ek3-baslik">
      <h2 id="ek3-baslik">EK-3 bilgileri</h2>
      <table className="ek3">
        <tbody>
          {satirlar.map((h) => (
            <tr key={h.sutun} className={h.sari ? "sari" : undefined}>
              <th scope="row">{h.baslik}</th>
              <td className="deger">
                {h.deger ? okunur(h.alan, h.deger) : <span className="soluk">{h.sari ? "Okunamadı" : "Boş"}</span>}
                {h.duzeltildi && (
                  <span className="duzeltildi-not">Formdan okunan: {h.okunan ? okunur(h.alan, h.okunan) : "boş"}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const RAPOR_RENGI: Record<DenetimMaddesi["karar"], Renk> = {
  "doğru": "tamam", "yanlış": "hata", "hocaya kaldı": "uyari", "değerlendirilemedi": "sade",
};

/** Hocanın EK-1 denetim kurallarındaki maddelere göre sistemin kararı ve gerekçesi. */
function DenetimRaporu({ rapor }: { rapor: DenetimMaddesi[] }) {
  const sayilar = (["doğru", "yanlış", "hocaya kaldı"] as const)
    .map((k) => `${rapor.filter((r) => r.karar === k).length} ${k}`).join(", ");
  return (
    <section className="kart" aria-labelledby="rapor-baslik">
      <details open>
        <summary><h2 id="rapor-baslik" className="satir-ici">Denetim raporu ({sayilar})</h2></summary>
        <p className="ipucu">EK-1 denetim kurallarının madde numaralarıyla. Sistem karar veremediyse "hocaya kaldı" yazar.</p>
        <ul className="maddeler">
          {rapor.map((r) => (
            <li key={r.no}>
              <span className="madde-no">{r.no}.</span>
              <div>
                <div>{r.baslik} <span className="soluk kucuk-yazi">({r.yontem})</span></div>
                <div className="soluk kucuk-yazi">{r.gerekce}</div>
              </div>
              <Rozet renk={RAPOR_RENGI[r.karar]}>{r.karar.charAt(0).toLocaleUpperCase("tr") + r.karar.slice(1)}</Rozet>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

function Bildirimler({ veri }: { veri: IncelemeVerisi }) {
  return (
    <section className="kart" aria-labelledby="bildirim-baslik">
      <h2 id="bildirim-baslik">Giden bildirimler</h2>
      {veri.bildirimler.length === 0 ? (
        <BosDurum baslik="Bu başvuru için öğrenciye henüz mesaj gitmedi." />
      ) : (
        <ol className="gecmis">
          {veri.bildirimler.map((b) => (
            <li key={b.id}>
              <div className="soluk kucuk-yazi">
                {gunSaat(b.gonderim ?? b.olusturma)} · {b.kanal_metni}{b.yedek && ` (${b.yedek})`}
              </div>
              <div className="bildirim-basi">
                <b>{b.tur_metni}</b>
                {b.durum !== "gonderildi" && <Rozet renk={b.durum === "hata" ? "hata" : "sade"}>{b.durum_metni}</Rozet>}
              </div>
              <details>
                <summary className="kucuk-yazi">{b.konu}</summary>
                <p className="duz-metin kucuk-yazi">{b.metin}</p>
              </details>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function Gecmis({ veri }: { veri: IncelemeVerisi }) {
  return (
    <section className="kart" aria-labelledby="gecmis-baslik">
      <h2 id="gecmis-baslik">Durum geçmişi</h2>
      <ol className="gecmis">
        {veri.gecmis.map((g, i) => (
          <li key={i}>
            <div className="soluk kucuk-yazi">{gunSaat(g.zaman)} · {g.kim}{g.rol ? ` (${g.rol})` : ""}</div>
            <div>{g.islem === "durum" ? <>{g.eski ? `${g.eski} → ` : ""}<b>{g.yeni}</b></> : <b>{GECMIS_ADLARI[g.islem] ?? g.islem}</b>}</div>
            {g.neden && <div className="soluk">{g.neden}</div>}
          </li>
        ))}
      </ol>
    </section>
  );
}

export function Inceleme({ id }: { id: number }) {
  const [veri, setVeri] = useState<IncelemeVerisi | null>(null);
  const [hata, setHata] = useState("");
  const [sekme, setSekme] = useState("kontroller");

  const yukle = useCallback(async () => {
    try {
      setVeri(await basvuruIncele(id));
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, [id]);

  useEffect(() => { void yukle(); }, [yukle]);

  if (hata) {
    return (
      <>
        <DugmeBag tur="sessiz" boyut="kucuk" simge="geri" href={ADRESLER.hocaBasvurular}>Başvurulara dön</DugmeBag>
        <Kutu renk="hata" baslik="Başvuru açılamadı">{hata}</Kutu>
      </>
    );
  }
  if (!veri) return <Yukleniyor />;

  const dikkat = veri.kontroller.filter((k) => k.sonuc === "hocaya_duser" && k.dikkat);
  const rutin = veri.kontroller.filter((k) => k.sonuc === "hocaya_duser" && !k.dikkat);
  const ogrencide = veri.kontroller.filter((k) => k.sonuc === "ogrenci_duzeltmeli" || k.sonuc === "durur");
  const ucret = veri.ek3.ucretli ? "ücretli" : "ücretsiz";

  const SEKMELER = [
    { ad: "kontroller", yazi: "Kontroller", sayi: dikkat.length + ogrencide.length },
    { ad: "bilgiler", yazi: "Bilgiler" },
    { ad: "rapor", yazi: "Denetim raporu" },
    { ad: "gecmis", yazi: "Geçmiş" },
  ];
  function tus(e: KeyboardEvent<HTMLDivElement>) {
    const i = SEKMELER.findIndex((x) => x.ad === sekme);
    const yeni = e.key === "ArrowRight" ? (i + 1) % SEKMELER.length : e.key === "ArrowLeft" ? (i - 1 + SEKMELER.length) % SEKMELER.length : -1;
    if (yeni < 0) return;
    e.preventDefault();
    setSekme(SEKMELER[yeni].ad);
    document.getElementById(`sekme-${SEKMELER[yeni].ad}`)?.focus();
  }

  return (
    <>
      <div className="dugmeler">
        <DugmeBag tur="sessiz" boyut="kucuk" simge="geri" href={ADRESLER.hocaBasvurular}>Başvurulara dön</DugmeBag>
      </div>
      <SayfaBasi baslik={veri.ogrenci.ad_soyad ?? "Öğrenci"} genis
        sag={<Rozet renk={DURUM_RENGI[veri.durum] ?? "sade"}>{veri.durum_metni}</Rozet>}>
        {veri.ogrenci.ogrenci_no} · {veri.kacinci_staj}. {veri.staj_turu === "yaz" ? "yaz" : "dönem içi"} stajı, {ucret} ·
        {" "}{gunAy(veri.baslangic)} – {tamTarih(veri.bitis)}
        {veri.gonderim_zamani && ` · ${gunSaat(veri.gonderim_zamani)} tarihinde gönderdi`}
        {" "}· SGK listesi son günü: {tamTarih(veri.sgk_son_gun)}
      </SayfaBasi>
      {!veri.ogrenci.okul_dogrulandi && (
        // Bilgi, engel değil: okul e-postasına gelen kodla hiç girilmedi
        <p className="okul-dogrulama">
          <Rozet renk="sade">Okul e-postası doğrulanmadı</Rozet>{" "}
          <span className="soluk kucuk-yazi">
            Öğrenci yalnızca kişisel e-postasıyla giriş yaptı{veri.ogrenci.kisisel_eposta ? ` (${veri.ogrenci.kisisel_eposta})` : ""}.
          </span>
        </p>
      )}
      {veri.baslangic_sebebi && (
        <Kutu renk="uyari" baslik="Pazartesi dışı başlangıç sebebi"><p>“{veri.baslangic_sebebi}”</p></Kutu>
      )}

      <div className="inceleme">
        <div className="inceleme-belge">
          <Belge tur="EK-1" veri={veri} />
          <Belge tur="EK-2" veri={veri} />
          {!veri.belgeler["EK-1"] && !veri.belgeler["EK-2"] && (
            <div className="kart"><BosDurum baslik="Yüklenmiş belge yok." /></div>
          )}
        </div>
        <div className="inceleme-bilgi">
          <div className="sekmeler" role="tablist" aria-label="İnceleme" onKeyDown={tus}>
            {SEKMELER.map((x) => (
              <button key={x.ad} id={`sekme-${x.ad}`} type="button" role="tab" aria-selected={sekme === x.ad}
                aria-controls={`panel-${x.ad}`} tabIndex={sekme === x.ad ? 0 : -1} onClick={() => setSekme(x.ad)}>
                {x.yazi}{x.sayi ? <span className="sayi">{x.sayi}</span> : null}
              </button>
            ))}
          </div>
          <div role="tabpanel" id={`panel-${sekme}`} aria-labelledby={`sekme-${sekme}`}>
            {sekme === "kontroller" && (
              <>
                <Tutmayanlar veri={veri} />
                <Duzeltilenler veri={veri} />
                <Maddeler baslik="Dikkat isteyenler" kontroller={dikkat} renk="uyari"
                  aciklama="Bu başvuruya özgü; kararı siz verirsiniz." />
                <Maddeler baslik="Rutin bakılacaklar" kontroller={rutin}
                  aciklama="Her başvuruda bakılan maddeler." />
                <Maddeler baslik="Öğrencide kalan sorunlar" kontroller={ogrencide} renk="hata" />
                <GecBasvuru veri={veri} degisti={setVeri} />
                <Talepler veri={veri} degisti={setVeri} />
                <StajSonuInceleme veri={veri} degisti={setVeri} />
                <Obs veri={veri} degisti={setVeri} />
                <section className="kart" aria-labelledby="kontrol-baslik">
                  <details>
                    <summary><h2 id="kontrol-baslik" className="satir-ici">Bütün kontroller ({veri.kontroller.length})</h2></summary>
                    <ul className="maddeler">
                      {veri.kontroller.map((k) => (
                        <li key={k.no}>
                          <span className="madde-no">{k.no}.</span>
                          <div>
                            <div>{k.aciklama}</div>
                            {k.mesaj && <div className="soluk kucuk-yazi">{k.mesaj}</div>}
                          </div>
                          <Rozet renk={SONUC[k.sonuc][1]}>{SONUC[k.sonuc][0]}</Rozet>
                        </li>
                      ))}
                    </ul>
                  </details>
                </section>
              </>
            )}
            {sekme === "bilgiler" && <Bilgiler veri={veri} />}
            {sekme === "rapor" && <DenetimRaporu rapor={veri.denetim_raporu} />}
            {sekme === "gecmis" && (
              <>
                <Bildirimler veri={veri} />
                <Gecmis veri={veri} />
              </>
            )}
          </div>
        </div>
      </div>
      <KararCubugu veri={veri} degisti={setVeri} />
    </>
  );
}
