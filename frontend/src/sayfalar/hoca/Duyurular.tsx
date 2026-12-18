// Yönetim panelindeki duyurular bölümü. Başkan ekler, düzenler, kapatır. Silme yok: kapatılan duyuru
// ana sayfadan ve chatbot kaynağından kalkar, burada "Kapatılanlar" altında durur.
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { duyuruDuzenle, duyuruEkle, duyuruKapat, duyurulariGetir, type Duyuru } from "../../api";
import { gunSaat } from "../../bicim";
import { Kutu } from "../../ortak";

function DuyuruFormu({ ilk, dugme, kaydet, vazgec }: {
  ilk?: Duyuru; dugme: string; kaydet: (baslik: string, metin: string) => Promise<void>; vazgec?: () => void;
}) {
  const [baslik, setBaslik] = useState(ilk?.baslik ?? "");
  const [metin, setMetin] = useState(ilk?.metin ?? "");
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");

  async function gonder(e: FormEvent) {
    e.preventDefault();
    if (!baslik.trim() || !metin.trim()) {
      setHata("Başlık ve metin boş olamaz.");
      return;
    }
    setBekle(true);
    setHata("");
    try {
      await kaydet(baslik.trim(), metin.trim());
      if (!ilk) { setBaslik(""); setMetin(""); }
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <form className="dikey" onSubmit={gonder}>
      <label>Başlık<input type="text" maxLength={200} value={baslik} onChange={(e) => setBaslik(e.target.value)} /></label>
      <label>Metin<textarea rows={3} maxLength={5000} value={metin} onChange={(e) => setMetin(e.target.value)} /></label>
      <div className="dugmeler">
        <button type="submit" className="dugme kucuk" disabled={bekle}>{dugme}</button>
        {vazgec && <button type="button" className="ikincil kucuk" onClick={vazgec}>Vazgeç</button>}
      </div>
      {hata && <Kutu renk="hata">{hata}</Kutu>}
    </form>
  );
}

function DuyuruSatiri({ d, degisti }: { d: Duyuru; degisti: (m: string) => void }) {
  const [hal, setHal] = useState<"gor" | "duzenle" | "kapat">("gor");
  const [hata, setHata] = useState("");

  async function kapat() {
    try {
      await duyuruKapat(d.id);
      degisti(`"${d.baslik}" kapatıldı.`);
    } catch (e) {
      setHata((e as Error).message);
    }
  }

  if (hal === "duzenle") {
    return (
      <li className="duyuru-satiri">
        <DuyuruFormu ilk={d} dugme="Kaydet" vazgec={() => setHal("gor")}
          kaydet={async (b, m) => { await duyuruDuzenle(d.id, b, m); degisti(`"${b}" güncellendi.`); }} />
      </li>
    );
  }
  return (
    <li className="duyuru-satiri">
      <div className="izin-govde">
        <b>{d.baslik}</b>
        <span className="soluk kucuk-yazi">{gunSaat(d.olusturma)}{d.guncelleme && ` · güncellendi ${gunSaat(d.guncelleme)}`}</span>
        <p className="duz-metin">{d.metin}</p>
      </div>
      {hal === "gor" ? (
        <div className="dugmeler">
          <button type="button" className="ikincil kucuk" onClick={() => setHal("duzenle")} aria-label={`${d.baslik}: düzenle`}>Düzenle</button>
          <button type="button" className="ikincil kucuk" onClick={() => setHal("kapat")} aria-label={`${d.baslik}: kapat`}>Kapat</button>
        </div>
      ) : (
        <div className="kutu uyari" role="group" aria-label="Kapatmayı onayla">
          <div className="govde">Duyuru ana sayfadan ve chatbot kaynağından kalkar; yeniden açılamaz. Kapatılsın mı?</div>
          <div className="dugmeler">
            <button type="button" className="dugme kucuk" onClick={kapat} autoFocus>Duyuruyu kapat</button>
            <button type="button" className="ikincil kucuk" onClick={() => setHal("gor")}>Vazgeç</button>
          </div>
        </div>
      )}
      {hata && <Kutu renk="hata">{hata}</Kutu>}
    </li>
  );
}

export function Duyurular() {
  const [liste, setListe] = useState<Duyuru[] | null>(null);
  const [hata, setHata] = useState("");
  const [mesaj, setMesaj] = useState("");

  const yukle = useCallback(async () => {
    try {
      setListe(await duyurulariGetir());
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, []);
  useEffect(() => { void yukle(); }, [yukle]);

  function degisti(m: string) {
    setMesaj(m);
    void yukle();
  }

  const acik = liste?.filter((d) => d.acik) ?? [];
  const kapali = liste?.filter((d) => !d.acik) ?? [];

  return (
    <section className="kart" aria-labelledby="p-duyurular">
      <h2 id="p-duyurular">Duyurular</h2>
      <p className="ipucu">Açık duyurular ana sayfada görünür ve chatbot'un kaynağı olur.</p>
      <div aria-live="polite">
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        {mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}
      </div>
      <details className="yeni-madde">
        <summary>Yeni duyuru ekle</summary>
        <DuyuruFormu dugme="Duyuruyu ekle" kaydet={async (b, m) => { await duyuruEkle(b, m); degisti(`"${b}" eklendi.`); }} />
      </details>
      {liste && acik.length === 0 && <p className="soluk">Açık duyuru yok.</p>}
      {acik.length > 0 && (
        <ul className="duyuru-listesi">
          {acik.map((d) => <DuyuruSatiri key={`${d.id}-${d.guncelleme ?? ""}`} d={d} degisti={degisti} />)}
        </ul>
      )}
      {kapali.length > 0 && (
        <details>
          <summary>Kapatılanlar ({kapali.length})</summary>
          <ul className="duyuru-listesi">
            {kapali.map((d) => (
              <li key={d.id} className="duyuru-satiri">
                <div className="izin-govde">
                  <b>{d.baslik}</b>
                  <span className="soluk kucuk-yazi">Kapatıldı {d.kapanis && gunSaat(d.kapanis)}</span>
                </div>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
