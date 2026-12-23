// Hoca: chatbot'a sorulan sorular. Cevaplanamayanlar komisyon başkanına düşer.
// Yalnızca başkan cevaplar; "Kaynak olsun" işaretlenirse soru ve cevap chatbot'un kaynağı olur.
// Danışman ve staj bürosu listeyi salt okunur görür (19 Aralık 2026 kararı).
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { KOMISYON_ROLLERI, hocaSorulari, soruCevapla, type HocaSorusu, type Kullanici } from "../../api";
import { gunSaat } from "../../bicim";
import { BosDurum } from "../../bilesenler/BosDurum";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../../ortak";

const SEKMELER = [
  { ad: "hocada", metin: "Cevap bekleyen" },
  { ad: "hoca_cevapladi", metin: "Cevapladıklarım" },
  { ad: "cevaplandi", metin: "Chatbot'un cevapladıkları" },
  { ad: "hepsi", metin: "Hepsi" },
];

function CevapFormu({ s, bitti }: { s: HocaSorusu; bitti: (m: string) => void }) {
  const [cevap, setCevap] = useState(s.hoca_cevabi ?? "");
  const [kaynak, setKaynak] = useState(s.kaynak_olsun);
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");

  async function gonder(e: FormEvent) {
    e.preventDefault();
    if (!cevap.trim()) {
      setHata("Cevabı yazın.");
      return;
    }
    setBekle(true);
    setHata("");
    try {
      await soruCevapla(s.id, cevap.trim(), kaynak);
      bitti(kaynak ? "Cevap kaydedildi; sonraki sorularda kaynak olacak." : "Cevap kaydedildi.");
    } catch (err) {
      setHata((err as Error).message);
      setBekle(false);
    }
  }

  return (
    <form className="dikey" onSubmit={gonder}>
      <label>
        Cevabın
        <textarea rows={3} maxLength={5000} value={cevap} onChange={(e) => setCevap(e.target.value)} />
      </label>
      <label className="onay-kutusu">
        <input type="checkbox" checked={kaynak} onChange={(e) => setKaynak(e.target.checked)} />
        <span>
          Kaynak olsun
          <small>Bu soru ve cevabınız, sonraki sorularda soru asistanının kaynağı olur; girişsiz soranlar da görür.</small>
        </span>
      </label>
      <div className="dugmeler">
        <button type="submit" className="dugme kucuk" disabled={bekle}>
          {s.hoca_cevabi ? "Cevabı güncelle" : "Cevapla"}
        </button>
      </div>
      {hata && <Kutu renk="hata">{hata}</Kutu>}
    </form>
  );
}

function SoruKarti({ s, baskan, bitti }: { s: HocaSorusu; baskan: boolean; bitti: (m: string) => void }) {
  return (
    <li className="kart soru-karti">
      <div className="kart-basi">
        <h2 className="soru-basligi">{s.soru}</h2>
        <Rozet renk={s.durum === "hocada" ? "uyari" : "tamam"}>{s.durum_metni}</Rozet>
      </div>
      <p className="soluk kucuk-yazi">{s.soran ?? "Girişsiz soruldu"} · {gunSaat(s.olusturma)}</p>
      {s.neden_metni && s.durum !== "cevaplandi" && <p className="ipucu">Neden komisyona düştü: {s.neden_metni}</p>}
      {s.bakilan_bolumler.length > 0 && (
        <p className="ipucu">
          {s.durum === "cevaplandi" ? "Kaynak" : "Bakılan bölümler"}: {s.bakilan_bolumler.map((b) => `${b.kaynak_adi} · ${b.bolum}`).join("; ")}
        </p>
      )}
      {s.chatbot_cevabi && (
        <div>
          <div className="soluk kucuk-yazi">Soru asistanının cevabı</div>
          <p className="duz-metin">{s.chatbot_cevabi}</p>
        </div>
      )}
      {s.hoca_cevabi && !baskan && (
        <div>
          <div className="soluk kucuk-yazi">Komisyon başkanının cevabı{s.kaynak_olsun && " (kaynak)"}</div>
          <p className="duz-metin">{s.hoca_cevabi}</p>
        </div>
      )}
      {baskan && <CevapFormu s={s} bitti={bitti} />}
    </li>
  );
}

export function HocaSorular({ kullanici }: { kullanici: Kullanici }) {
  // Soruları komisyonun iki üyesi de cevaplayabilir
  const baskan = KOMISYON_ROLLERI.includes(kullanici.rol);
  const [sekme, setSekme] = useState("hocada");
  const [veri, setVeri] = useState<{ sorular: HocaSorusu[]; bekleyen: number } | null>(null);
  const [hata, setHata] = useState("");
  const [mesaj, setMesaj] = useState("");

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
    setMesaj(m);
    void yukle();
  }

  return (
    <>
      <SayfaBasi baslik="Sorular">
        Chatbot'un kaynakta cevabını bulamadığı sorular buraya düşer.
        {!baskan && " Soruları komisyon cevaplar."}
      </SayfaBasi>
      <div className="sekmeler" role="group" aria-label="Soru durumu">
        {SEKMELER.map((s) => (
          <button key={s.ad} type="button" aria-pressed={sekme === s.ad} onClick={() => { setMesaj(""); setSekme(s.ad); }}>
            {s.metin}{s.ad === "hocada" && veri && <span className="sayi">{veri.bekleyen}</span>}
          </button>
        ))}
      </div>
      <div aria-live="polite">
        {hata && <Kutu renk="hata" baslik="Sorular yüklenemedi">{hata}</Kutu>}
        {mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}
      </div>
      {!veri && !hata && <Yukleniyor />}
      {veri && veri.sorular.length === 0 && <div className="kart"><BosDurum baslik="Bu sekmede soru yok." /></div>}
      {veri && veri.sorular.length > 0 && (
        <ul className="soru-listesi">
          {veri.sorular.map((s) => <SoruKarti key={`${s.id}-${s.cevap_zamani ?? ""}`} s={s} baskan={baskan} bitti={bitti} />)}
        </ul>
      )}
    </>
  );
}
