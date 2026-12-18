// Hoca: izin istekleri. Pazartesi dışı başlangıç ve geç başvuru (özel izin).
// Kararı yalnızca komisyon başkanı verir; öğrencinin ekranındaki "izin bekleniyor" buna göre değişir.
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { hocaIzinleri, izinCevapla, type HocaIzni } from "../../api";
import { gunAyHafta, gunSaat } from "../../bicim";
import { Kutu } from "../../ortak";
import { Bag, incelemeAdresi } from "../../yonlendirme";

function IzinSatiri({ izin, baskan, bitti, tekBasvuru }: {
  izin: HocaIzni; baskan: boolean; bitti: (mesaj: string) => void; tekBasvuru: boolean;
}) {
  const [redAcik, setRedAcik] = useState(false);
  const [not, setNot] = useState("");
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const ad = izin.ogrenci.ad_soyad ?? "Öğrenci";

  async function cevapla(karar: "onayla" | "reddet", e?: FormEvent) {
    e?.preventDefault();
    setBekle(true);
    setHata("");
    try {
      await izinCevapla(izin.id, karar, not.trim() || null);
      bitti(karar === "onayla" ? `${ad} için izin verildi.` : `${ad} için izin isteği reddedildi.`);
    } catch (err) {
      setHata((err as Error).message);
      setBekle(false);
    }
  }

  const baslik = izin.tur === "farkli_gun" && izin.istenen_gun
    ? `${ad}, ${gunAyHafta(izin.istenen_gun)} başlamak istiyor`
    : `${ad}, başvuru dönemi kapandıktan sonra başvurmak istiyor`;

  return (
    <li className="izin">
      <div className="izin-govde">
        <div className="ad">{baslik}</div>
        <div className="soluk">
          {izin.tur_metni} · {izin.ogrenci.ogrenci_no} · {gunSaat(izin.olusturma)}
        </div>
        {izin.aciklama && <div>Açıklaması: “{izin.aciklama}”</div>}
        {izin.tur === "farkli_gun" && izin.basvuru && (
          <div className="soluk">İzin verilirse staj {gunAyHafta(izin.basvuru.bitis)} biter.</div>
        )}
        {izin.basvuru && !tekBasvuru && <Bag href={incelemeAdresi(izin.basvuru.id)}>Başvuruyu incele</Bag>}
      </div>
      {baskan && !redAcik && (
        <div className="dugmeler">
          <button type="button" className="dugme kucuk" disabled={bekle} onClick={() => cevapla("onayla")}
            aria-label={`${ad}: izin ver`}>İzin ver</button>
          <button type="button" className="ikincil kucuk" disabled={bekle} onClick={() => setRedAcik(true)}
            aria-label={`${ad}: reddet`}>Reddet</button>
        </div>
      )}
      {baskan && redAcik && (
        <form className="dikey izin-red" onSubmit={(e) => cevapla("reddet", e)}>
          <label>
            Öğrenciye notun (isteğe bağlı)
            <textarea rows={2} maxLength={1000} value={not} onChange={(e) => setNot(e.target.value)} autoFocus />
          </label>
          <div className="dugmeler">
            <button type="submit" className="dugme kucuk" disabled={bekle}>Reddet</button>
            <button type="button" className="ikincil kucuk" onClick={() => { setRedAcik(false); setNot(""); }}>Vazgeç</button>
          </div>
        </form>
      )}
      {hata && <Kutu renk="hata">{hata}</Kutu>}
    </li>
  );
}

/** basvuruId verilirse yalnızca o başvurunun istekleri görünür (inceleme ekranı). */
export function IzinIstekleri({ baskan, degisti, basvuruId }: { baskan: boolean; degisti?: () => void; basvuruId?: number }) {
  const [izinler, setIzinler] = useState<HocaIzni[] | null>(null);
  const [hata, setHata] = useState("");
  const [mesaj, setMesaj] = useState("");

  const yukle = useCallback(async () => {
    try {
      const hepsi = await hocaIzinleri();
      setIzinler(basvuruId === undefined ? hepsi : hepsi.filter((i) => i.basvuru?.id === basvuruId));
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, [basvuruId]);

  useEffect(() => { void yukle(); }, [yukle]);

  function bitti(m: string) {
    setMesaj(m);
    void yukle();
    degisti?.();
  }

  return (
    <section className="kart" aria-labelledby="izin-baslik">
      <h2 id="izin-baslik">İzin istekleri</h2>
      {hata && <Kutu renk="hata" baslik="İzin istekleri yüklenemedi">{hata}</Kutu>}
      {mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}
      {izinler && izinler.length === 0 && <p className="soluk">Bekleyen izin isteği yok.</p>}
      {izinler && izinler.length > 0 && (
        <>
          {!baskan && <p className="ipucu">İzin kararını komisyon başkanı verir.</p>}
          <ul className="izinler">
            {izinler.map((i) => <IzinSatiri key={i.id} izin={i} baskan={baskan} bitti={bitti} tekBasvuru={basvuruId !== undefined} />)}
          </ul>
        </>
      )}
    </section>
  );
}
