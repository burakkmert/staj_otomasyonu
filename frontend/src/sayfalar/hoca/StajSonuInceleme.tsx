// Hoca inceleme ekranının staj sonu bölümü (hoca_kararlari 8. bölüm). Komisyon defteri, vlog
// bağlantısını ve dekontu görür; öğrencinin elden getirdiği sicil fişi zarfını "teslim alındı" diye
// işaretleyip fişi yükler (öğrenci içeriğini göremez). Defterde düzeltme isteyebilir; belgeler
// tamamlanınca stajı başarılı (kabul edilen iş günüyle) ya da başarısız diye kapatır.
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import {
  basvuruIncele, belgeAdresi, defterDuzeltmeIste, sicilYukle, stajSonucuVer, zarfIsaretle, type Inceleme,
} from "../../api";
import { gunSaat, tamTarih } from "../../bicim";
import { DosyaYukleme } from "../../bilesenler/DosyaYukleme";
import { Dugme } from "../../bilesenler/Dugme";
import { DurumEtiketi } from "../../bilesenler/DurumEtiketi";
import { FormAlani } from "../../bilesenler/FormAlani";
import { Kart } from "../../bilesenler/Kart";
import { OnayPenceresi } from "../../bilesenler/OnayPenceresi";
import { useTost } from "../../bilesenler/Tost";
import { Uyari } from "../../bilesenler/Uyari";

type Degisti = (v: Inceleme) => void;

function Belgeler({ veri }: { veri: Inceleme }) {
  const s = veri.staj_sonu!;
  const satirlar: { ad: string; durum: ReactNode; icerik: ReactNode }[] = [];
  if (s.defter.istenir) {
    satirlar.push({
      ad: "Staj defteri",
      durum: <DurumEtiketi renk={s.defter.belge ? (s.defter.teslim ? "tamam" : "uyari") : "sade"}>
        {s.defter.belge ? (s.duzeltme ? "Düzeltme istendi" : s.defter.teslim ? "Teslim edildi" : "Sorunlu") : "Yüklenmedi"}</DurumEtiketi>,
      icerik: s.defter.belge ? (
        <a href={belgeAdresi(s.defter.belge.id)} target="_blank" rel="noreferrer">
          Defteri aç{s.defter.belge.sayfa_sayisi ? ` (${s.defter.belge.sayfa_sayisi} sayfa` : ""}
          {s.defter.belge.sayfa_sayisi && veri.staj_gunu ? `, ${veri.staj_gunu} staj günü)` : s.defter.belge.sayfa_sayisi ? ")" : ""}
        </a>) : "—",
    });
  }
  if (s.vlog.istenir) {
    satirlar.push({
      ad: "Vlog",
      durum: <DurumEtiketi renk={s.vlog.baglanti ? "tamam" : "sade"}>{s.vlog.baglanti ? "Bağlantı var" : "Yazılmadı"}</DurumEtiketi>,
      icerik: s.vlog.baglanti
        ? <a className="kirilir" href={s.vlog.baglanti} target="_blank" rel="noreferrer noopener">{s.vlog.baglanti}</a> : "—",
    });
  }
  if (s.dekont.istenir) {
    satirlar.push({
      ad: "Banka dekontu",
      durum: <DurumEtiketi renk={s.dekont.belge ? "tamam" : "sade"}>{s.dekont.belge ? "Yüklendi" : "Yüklenmedi"}</DurumEtiketi>,
      icerik: s.dekont.belge ? <a href={belgeAdresi(s.dekont.belge.id)} target="_blank" rel="noreferrer">Dekontu aç</a> : "—",
    });
  }
  return (
    <ul className="maddeler">
      {satirlar.map((x) => (
        <li key={x.ad} className="staj-sonu-satiri">
          <b>{x.ad}</b> {x.durum}
          <div>{x.icerik}</div>
        </li>
      ))}
    </ul>
  );
}

function Sicil({ veri, degisti }: { veri: Inceleme; degisti: Degisti }) {
  const s = veri.staj_sonu!;
  const fis = veri.sicil_fisi;
  const [gun, setGun] = useState(s.sicil.zarf_teslim ?? s.bugun);
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const tost = useTost();
  if (!s.sicil.istenir || !fis) return null;

  async function calistir(is: () => Promise<Inceleme>, mesaj: string) {
    setHata("");
    setBekle(true);
    try {
      degisti(await is());
      tost(mesaj, "basari");
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }
  function zarf(e: FormEvent) {
    e.preventDefault();
    void calistir(() => zarfIsaretle(veri.id, gun), "Sicil fişi zarfı teslim alındı olarak işaretlendi.");
  }
  const puan = fis.puan;
  return (
    <Kart baslik="Sicil fişi" seviye={3} aciklama="Öğrenci kapalı zarfı elden teslim eder; içeriğini öğrenci göremez.">
      {hata && <Uyari tur="hata">{hata}</Uyari>}
      {fis.islem_acik && !fis.belge && (
        <form className="satir-form staj-sonu-zarf" onSubmit={zarf}>
          <FormAlani etiket="Zarfın teslim alındığı gün">
            {(bag) => <input {...bag} type="date" value={gun} min={veri.baslangic} max={s.bugun} onChange={(e) => setGun(e.target.value)} required />}
          </FormAlani>
          <Dugme type="submit" tur="ikincil" boyut="kucuk" yukleniyor={bekle}>
            {s.sicil.zarf_teslim ? "Günü değiştir" : "Teslim alındı"}
          </Dugme>
        </form>
      )}
      {s.sicil.zarf_teslim && <p>Zarf {tamTarih(s.sicil.zarf_teslim)} günü teslim alındı.</p>}
      {fis.islem_acik && s.sicil.zarf_teslim && (
        <DosyaYukleme etiket="Sicil fişini yükle" aciklama="Zarftan çıkan fişin taraması: PDF ya da fotoğraf."
          kucuk={!!fis.belge} mesgul={bekle} onSec={(d) => void calistir(() => sicilYukle(veri.id, d), "Sicil fişi yüklendi; okunuyor.")} />
      )}
      {fis.belge && (
        <a href={belgeAdresi(fis.belge.id)} target="_blank" rel="noreferrer">Sicil fişini aç</a>
      )}
      {fis.belge && OKUNUYOR.includes(fis.belge.okuma_durumu) && <p className="soluk" role="status">Sicil fişi okunuyor…</p>}
      {puan && (
        <div className="dikey">
          <table className="not-tablosu">
            <caption className="gorunmez">Sicil fişindeki notlar</caption>
            <thead><tr><th scope="col">Ölçüt</th><th scope="col">Not</th></tr></thead>
            <tbody>
              {fis.alanlar.filter((a) => a.alan.startsWith("not_")).map((a) => (
                <tr key={a.alan}><th scope="row">{a.etiket}</th><td>{puan.notlar[a.alan] || "—"}</td></tr>
              ))}
            </tbody>
          </table>
          {puan.ortalama === null ? (
            <Uyari tur="dikkat">Notlardan biri okunamadı; ortalama hesaplanmadı. Fişe bakın.</Uyari>
          ) : (
            <Uyari tur={puan.geciyor ? "basari" : "dikkat"}>
              Ortalama {puan.ortalama.toLocaleString("tr-TR")} (A=4, B=3, C=2, D=1); geçme sınırı {puan.sinir.toLocaleString("tr-TR")}.
              {puan.geciyor ? " Sınırın üstünde." : " Sınırın altında."} Kararı siz verirsiniz.
            </Uyari>
          )}
        </div>
      )}
    </Kart>
  );
}

function DefterDuzeltme({ veri, degisti }: { veri: Inceleme; degisti: Degisti }) {
  const [gerekce, setGerekce] = useState("");
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const tost = useTost();
  if (!veri.defter_duzeltme_istenebilir) return null;
  async function gonder(e: FormEvent) {
    e.preventDefault();
    setHata("");
    setBekle(true);
    try {
      degisti(await defterDuzeltmeIste(veri.id, gerekce));
      setGerekce("");
      tost("Düzeltme isteği öğrenciye gönderildi.", "basari");
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }
  return (
    <form className="dikey" onSubmit={gonder}>
      <FormAlani etiket="Defterde düzeltilecekler" yardim="Öğrenci bu yazıyı görür ve defteri yeniden yükler." hata={hata || undefined}>
        {(bag) => <textarea {...bag} rows={3} maxLength={2000} value={gerekce} onChange={(e) => setGerekce(e.target.value)} />}
      </FormAlani>
      <div><Dugme type="submit" tur="ikincil" boyut="kucuk" simge="kalem" yukleniyor={bekle}>Defterde düzeltme iste</Dugme></div>
    </form>
  );
}

function Kapat({ veri, degisti }: { veri: Inceleme; degisti: Degisti }) {
  const [sonuc, setSonuc] = useState<"basarili" | "basarisiz">("basarili");
  const [gun, setGun] = useState(String(veri.staj_gunu ?? ""));
  const [not, setNot] = useState("");
  const [soruyor, setSoruyor] = useState(false);
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const tost = useTost();
  if (!veri.sonuc_verilebilir) return null;
  async function kapat() {
    setHata("");
    setBekle(true);
    try {
      degisti(await stajSonucuVer(veri.id, sonuc, sonuc === "basarili" ? Number(gun) : null, not));
      tost("Staj kapatıldı; öğrenciye bildirildi.", "basari");
      setSoruyor(false);
    } catch (e) {
      setHata((e as Error).message);
      setSoruyor(false);
    } finally {
      setBekle(false);
    }
  }
  return (
    <form className="dikey" onSubmit={(e) => { e.preventDefault(); setSoruyor(true); }} aria-label="Stajı değerlendir">
      <fieldset className="secenekler">
        <legend>Komisyonun kararı</legend>
        <label><input type="radio" name="sonuc" checked={sonuc === "basarili"} onChange={() => setSonuc("basarili")} /> Başarılı</label>
        <label><input type="radio" name="sonuc" checked={sonuc === "basarisiz"} onChange={() => setSonuc("basarisiz")} /> Başarısız</label>
      </fieldset>
      {sonuc === "basarili" && (
        <FormAlani etiket="Kabul edilen iş günü" yardim={veri.staj_gunu ? `Staj ${veri.staj_gunu} iş günü.` : undefined}>
          {(bag) => <input {...bag} type="number" inputMode="numeric" min={1} max={veri.staj_gunu ?? undefined}
            value={gun} onChange={(e) => setGun(e.target.value)} required />}
        </FormAlani>
      )}
      <FormAlani etiket={sonuc === "basarisiz" ? "Gerekçe" : "Not"} istegeBagli={sonuc === "basarili"}
        yardim="Öğrenci bu yazıyı görür.">
        {(bag) => <textarea {...bag} rows={2} maxLength={2000} value={not} onChange={(e) => setNot(e.target.value)}
          required={sonuc === "basarisiz"} />}
      </FormAlani>
      {hata && <Uyari tur="hata">{hata}</Uyari>}
      <div><Dugme type="submit" simge="tamam">Stajı kapat</Dugme></div>
      <OnayPenceresi acik={soruyor} baslik={sonuc === "basarili" ? "Staj başarılı olarak kapatılsın mı?" : "Staj başarısız sayılsın mı?"}
        onayYazisi="Stajı kapat" tehlikeli={sonuc === "basarisiz"} yukleniyor={bekle}
        onOnay={() => void kapat()} onVazgec={() => setSoruyor(false)}>
        {sonuc === "basarili"
          ? <p>{gun} iş günü kabul edilecek. Öğrenciye bildirim gider, danışman OBS'ye işler.</p>
          : <p>Öğrenciye gerekçeyle birlikte bildirim gider.</p>}
      </OnayPenceresi>
    </form>
  );
}

const OKUNUYOR = ["sirada", "okunuyor", "okuma_bekliyor"];

export function StajSonuInceleme({ veri, degisti }: { veri: Inceleme; degisti: Degisti }) {
  const s = veri.staj_sonu;
  // Defter ya da sicil fişi okunurken ekran kendiliğinden yenilenir (okuma arka planda)
  const okunuyor = [s?.defter.belge, veri.sicil_fisi?.belge].some((b) => b && OKUNUYOR.includes(b.okuma_durumu));
  useEffect(() => {
    if (!okunuyor) return;
    const z = window.setTimeout(() => { basvuruIncele(veri.id).then(degisti).catch(() => undefined); }, 2500);
    return () => window.clearTimeout(z);
  }, [okunuyor, veri, degisti]);
  if (!s || !veri.belge_acabilir) return null;
  const sonuc = veri.staj_sonucu;
  return (
    <Kart baslik="Staj sonu" aciklama={s.son_teslim ? `Son teslim ${tamTarih(s.son_teslim)}${s.gecikti ? " (geçti)" : ""}.` : undefined}>
      {sonuc && (
        <Uyari tur={sonuc.sonuc === "basarili" ? "basari" : "hata"} baslik={sonuc.sonuc === "basarili"
          ? `Staj başarılı: ${sonuc.kabul_gun} iş günü kabul edildi` : "Staj başarısız sayıldı"}>
          {sonuc.notu && <p>Not: {sonuc.notu}</p>}
          <p className="kucuk-yazi">{gunSaat(sonuc.zaman)}</p>
        </Uyari>
      )}
      {s.duzeltme && !sonuc && (
        <Uyari tur="dikkat" baslik="Defterde düzeltme istendi">{s.duzeltme.gerekce}</Uyari>
      )}
      <Belgeler veri={veri} />
      <Sicil veri={veri} degisti={degisti} />
      <DefterDuzeltme veri={veri} degisti={degisti} />
      <Kapat veri={veri} degisti={degisti} />
    </Kart>
  );
}
