// Komisyon: soru-cevap (taslak 12; hoca_kararlari 10. bölüm). Yapay zekânın emin olmadığı, öğrencinin
// ilettiği ve yapay zekânın cevapladığı sorular "Cevap bekleyen" sekmesine düşer. Komisyon üyesi (başkan ya da
// üye) yapay zekâ cevabını onaylar ya da değiştirir; cevap herkese açık listeye ve kaynağa eklenir, soran
// öğrenciye bildirim gider. Sağda geçmiş soru-cevapların içe aktarılması ve kaynak belgeler durur.
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  SORU_SABLONU, hocaSorulari, kaynakBelgeSil, kaynakBelgeleri, kaynakBelgeYukle, soruAlakasiz, soruCevapIceAktar,
  soruCevapla, soruListedenKaldir,
  type HocaSorusu, type IceAktarmaSonucu, type KaynakBelgesi, type SoruSekmesi,
} from "../../api";
import { gunSaat, tamTarih } from "../../bicim";
import { BosDurum } from "../../bilesenler/BosDurum";
import { Dugme } from "../../bilesenler/Dugme";
import { DosyaYukleme } from "../../bilesenler/DosyaYukleme";
import { DurumEtiketi } from "../../bilesenler/DurumEtiketi";
import { FormAlani } from "../../bilesenler/FormAlani";
import { Iskelet } from "../../bilesenler/Iskelet";
import { Kart } from "../../bilesenler/Kart";
import { OnayPenceresi } from "../../bilesenler/OnayPenceresi";
import { Simge } from "../../bilesenler/Simge";
import { useTost } from "../../bilesenler/Tost";
import { Uyari } from "../../bilesenler/Uyari";
import { SayfaBasi } from "../../ortak";
import { DURUM_RENGI } from "../SoruSor";

const SEKMELER: { ad: SoruSekmesi; metin: string }[] = [
  { ad: "bekleyen", metin: "Cevap bekleyen" },
  { ad: "cevaplanan", metin: "Onaylı cevaplar" },
  { ad: "alakasiz", metin: "Stajla ilgisiz" },
  { ad: "hepsi", metin: "Hepsi" },
];

type Veri = Awaited<ReturnType<typeof hocaSorulari>>;

function CevapFormu({ s, bitti }: { s: HocaSorusu; bitti: (m: string) => void }) {
  const ilk = s.komisyon_cevabi ?? s.yz_cevabi ?? "";
  const [cevap, setCevap] = useState(ilk);
  const [bekle, setBekle] = useState<"" | "cevap" | "alakasiz">("");
  const [hata, setHata] = useState("");
  const onay = s.durum === "yz_cevabi" && cevap.trim() === (s.yz_cevabi ?? "").trim();

  async function gonder(e: FormEvent) {
    e.preventDefault();
    if (!cevap.trim()) { setHata("Cevabı yazın."); return; }
    setBekle("cevap");
    setHata("");
    try {
      await soruCevapla(s.id, cevap.trim());
      bitti(onay ? "Yapay zekâ cevabı onaylandı." : "Cevap kaydedildi ve yayımlandı.");
    } catch (err) {
      setHata((err as Error).message);
      setBekle("");
    }
  }

  async function alakasiz() {
    setBekle("alakasiz");
    try {
      await soruAlakasiz(s.id);
      bitti("Soru stajla ilgisiz olarak kapatıldı.");
    } catch (err) {
      setHata((err as Error).message);
      setBekle("");
    }
  }

  return (
    <form className="dikey" onSubmit={gonder}>
      <FormAlani etiket="Cevabınız" yardim="Cevap herkese açık listeye ve soru-cevabın kaynağına eklenir; soran öğrenciye bildirim gider.">
        {(b) => <textarea {...b} rows={4} maxLength={5000} value={cevap} onChange={(e) => setCevap(e.target.value)} />}
      </FormAlani>
      <div className="dugmeler">
        <Dugme type="submit" boyut="kucuk" simge={onay ? "tamam" : "gonder"} yukleniyor={bekle === "cevap"} disabled={!!bekle}>
          {onay ? "Onayla" : s.komisyon_cevabi ? "Cevabı güncelle" : "Cevabı gönder"}
        </Dugme>
        {s.durum !== "alakasiz" && s.durum !== "komisyon_cevapladi" && (
          <Dugme tur="ikincil" boyut="kucuk" yukleniyor={bekle === "alakasiz"} disabled={!!bekle} onClick={alakasiz}>
            Stajla ilgisi yok
          </Dugme>
        )}
      </div>
      {hata && <Uyari tur="hata">{hata}</Uyari>}
    </form>
  );
}

function SoruKarti({ s, bitti }: { s: HocaSorusu; bitti: (m: string) => void }) {
  const [duzenle, setDuzenle] = useState(s.durum !== "komisyon_cevapladi");
  const [kaldirSor, setKaldirSor] = useState(false);
  const [bekle, setBekle] = useState(false);

  async function kaldir() {
    setBekle(true);
    try {
      await soruListedenKaldir(s.id);
      bitti("Cevap herkese açık listeden ve kaynaktan kaldırıldı.");
    } finally {
      setBekle(false);
      setKaldirSor(false);
    }
  }

  return (
    <li className="kart soru-karti">
      <div className="kart-basi">
        <h2 className="soru-basligi">{s.soru}</h2>
        <DurumEtiketi renk={DURUM_RENGI[s.durum]}>{s.durum_metni}{s.durum === "komisyon_cevapladi" && !s.listede && " (listede değil)"}</DurumEtiketi>
      </div>
      <p className="soluk kucuk-yazi">
        {s.ice_aktarildi ? "Geçmiş yıllardan içe aktarıldı" : `${s.soran ?? "Girişsiz soruldu"} · ${gunSaat(s.olusturma)}`}
      </p>
      {s.neden_metni && s.durum === "komisyonda" && <p className="ipucu">Neden komisyona düştü: {s.neden_metni}</p>}
      {s.yz_cevabi && s.durum !== "komisyon_cevapladi" && (
        <div className="sohbet-cevap">
          <div className="soluk kucuk-yazi">
            Yapay zekâ cevabı{s.durum === "yz_cevabi" ? " (öğrenciye gösterildi)" : ""}
          </div>
          <p className="duz-metin">{s.yz_cevabi}</p>
          {s.bakilan_bolumler.length > 0 && (
            <p className="soluk kucuk-yazi">Kaynak: {s.bakilan_bolumler.map((b) => `${b.kaynak_adi} · ${b.bolum}`).join("; ")}</p>
          )}
        </div>
      )}
      {s.durum === "komisyon_cevapladi" && !duzenle && (
        <>
          <p className="duz-metin">{s.komisyon_cevabi}</p>
          <div className="dugmeler">
            <Dugme tur="ikincil" boyut="kucuk" simge="kalem" onClick={() => setDuzenle(true)}>Düzenle</Dugme>
            {s.listede && <Dugme tur="sessiz" boyut="kucuk" onClick={() => setKaldirSor(true)}>Listeden kaldır</Dugme>}
          </div>
        </>
      )}
      {duzenle && <CevapFormu s={s} bitti={bitti} />}
      <OnayPenceresi acik={kaldirSor} baslik="Cevap listeden kaldırılsın mı?" onayYazisi="Listeden kaldır" yukleniyor={bekle}
        onOnay={kaldir} onVazgec={() => setKaldirSor(false)}>
        Soru ve cevap herkese açık listeden ve soru-cevabın kaynağından çıkar. Cevabı yeniden kaydederseniz listeye döner.
      </OnayPenceresi>
    </li>
  );
}

function IceAktarma({ bitti }: { bitti: () => void }) {
  const [bekle, setBekle] = useState(false);
  const [sonuc, setSonuc] = useState<IceAktarmaSonucu | null>(null);
  const [hata, setHata] = useState("");

  async function sec(dosya: File) {
    setBekle(true);
    setHata("");
    setSonuc(null);
    try {
      setSonuc(await soruCevapIceAktar(dosya));
      bitti();
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <Kart baslik="Geçmiş soru-cevapları içe aktar" aciklama="CSV ya da Excel dosyası; ilk satırda Soru ve Cevap başlıkları olmalıdır.">
      <a className="ikincil kucuk" href={SORU_SABLONU} download><Simge ad="indir" boyut={16} />Örnek şablonu indir</a>
      <DosyaYukleme etiket="Soru-cevap dosyası seç" kabul=".csv,.xlsx,text/csv" aciklama="İçe aktarılanlar onaylı cevap olarak yayımlanır."
        mesgul={bekle} onSec={sec} />
      <div aria-live="polite">
        {hata && <Uyari tur="hata">{hata}</Uyari>}
        {sonuc && (
          <Uyari tur={sonuc.eklenen ? "basari" : "bilgi"} baslik={`${sonuc.eklenen} soru eklendi, ${sonuc.atlanan} satır atlandı.`}>
            {sonuc.notlar.length > 0 && (
              <ul className="kucuk-yazi">{sonuc.notlar.slice(0, 10).map((n) => <li key={n}>{n}</li>)}</ul>
            )}
          </Uyari>
        )}
      </div>
    </Kart>
  );
}

function KaynakBelgeler() {
  const [liste, setListe] = useState<KaynakBelgesi[] | null>(null);
  const [ad, setAd] = useState("");
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const [silinecek, setSilinecek] = useState<KaynakBelgesi | null>(null);
  const tost = useTost();

  const yukle = useCallback(() => {
    kaynakBelgeleri().then(setListe).catch((e: Error) => setHata(e.message));
  }, []);
  useEffect(yukle, [yukle]);

  async function sec(dosya: File) {
    setBekle(true);
    setHata("");
    try {
      const b = await kaynakBelgeYukle(dosya, ad);
      tost(`"${b.ad}" kaynaklara eklendi (${b.parca} bölüm).`, "basari");
      setAd("");
      yukle();
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  async function sil() {
    if (!silinecek) return;
    setBekle(true);
    try {
      await kaynakBelgeSil(silinecek.id);
      tost(`"${silinecek.ad}" kaynaklardan kaldırıldı.`, "bilgi");
      yukle();
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
      setSilinecek(null);
    }
  }

  return (
    <Kart baslik="Kaynak belgeler" aciklama="Staj yönetmeliği, yönerge ve el kitabı gibi belgeler. Yapay zekâ cevaplarını bu belgelerden ve bölümün staj kurallarından çıkarır.">
      <FormAlani etiket="Belgenin adı" yardim="Boş bırakılırsa dosya adı kullanılır." istegeBagli>
        {(b) => <input {...b} type="text" maxLength={200} value={ad} placeholder="Ör. Staj yönergesi" onChange={(e) => setAd(e.target.value)} />}
      </FormAlani>
      <DosyaYukleme etiket="Kaynak belge seç" kabul=".pdf,.docx,.txt,.md" aciklama="Metin içeren PDF, Word (.docx), .txt ya da .md; en çok 20 MB."
        mesgul={bekle} onSec={sec} />
      {hata && <Uyari tur="hata">{hata}</Uyari>}
      {!liste && !hata && <Iskelet satir={2} baslik={false} />}
      {liste && liste.length === 0 && <p className="soluk">Henüz belge yüklenmedi.</p>}
      {liste && liste.length > 0 && (
        <ul className="formlar">
          {liste.map((b) => (
            <li key={b.id}>
              <Dugme tur="sessiz" boyut="kucuk" aria-label={`${b.ad} belgesini kaldır`} onClick={() => setSilinecek(b)}>Kaldır</Dugme>
              <div>
                <div className="kirilir">{b.ad}</div>
                <div className="soluk kucuk-yazi">{b.parca} bölüm · {tamTarih(b.olusturma)}</div>
              </div>
            </li>
          ))}
        </ul>
      )}
      <OnayPenceresi acik={!!silinecek} baslik="Belge kaynaklardan kaldırılsın mı?" onayYazisi="Kaldır" tehlikeli yukleniyor={bekle}
        onOnay={sil} onVazgec={() => setSilinecek(null)}>
        "{silinecek?.ad}" silinir; yapay zekâ cevaplarında artık kullanılmaz.
      </OnayPenceresi>
    </Kart>
  );
}

export function HocaSorular() {
  const [sekme, setSekme] = useState<SoruSekmesi>("bekleyen");
  const [veri, setVeri] = useState<Veri | null>(null);
  const [hata, setHata] = useState("");
  const tost = useTost();

  const yukle = useCallback(async () => {
    try {
      setVeri(await hocaSorulari(sekme));
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, [sekme]);

  useEffect(() => { void yukle(); }, [yukle]);

  function bitti(m: string) {
    tost(m, "basari");
    void yukle();
  }

  const bekleyen = veri?.bekleyen ?? 0;
  return (
    <>
      <SayfaBasi baslik={veri ? (bekleyen ? `${bekleyen} soru cevabınızı bekliyor` : "Bekleyen soru yok") : "Sorular"}>
        Yapay zekânın emin olmadığı ve öğrencinin komisyona ilettiği sorular ile yapay zekânın verdiği cevaplar buraya düşer.
        Onayladığınız ya da yazdığınız cevap herkese açık listeye eklenir ve aynı soruyu soran sonraki öğrencilere gösterilir.
      </SayfaBasi>
      <div className="iki-sutun">
        <div className="genis">
          <div className="sekmeler" role="group" aria-label="Soru durumu">
            {SEKMELER.map((s) => (
              <button key={s.ad} type="button" aria-pressed={sekme === s.ad} onClick={() => setSekme(s.ad)}>
                {s.metin}{veri && <span className="sayi">{veri.sayilar[s.ad]}</span>}
              </button>
            ))}
          </div>
          {hata && <Uyari tur="hata" baslik="Sorular yüklenemedi">{hata}</Uyari>}
          {!veri && !hata && <Iskelet satir={4} />}
          {veri && veri.sorular.length === 0 && <div className="kart"><BosDurum baslik="Bu sekmede soru yok." /></div>}
          {veri && veri.sorular.length > 0 && (
            <ul className="soru-listesi">
              {veri.sorular.map((s) => <SoruKarti key={`${s.id}-${s.durum}-${s.cevap_zamani ?? ""}`} s={s} bitti={bitti} />)}
            </ul>
          )}
        </div>
        <div className="dar">
          <IceAktarma bitti={() => void yukle()} />
          <KaynakBelgeler />
        </div>
      </div>
    </>
  );
}
