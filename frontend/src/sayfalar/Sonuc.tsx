// Gönderimden sonraki sonuç ekranı: başvurunun durumu, hocaya işaretli giden bilgiler, sonraki adımlar.
import { gunSaat, okunur, tamTarih, tamTarihGun } from "../bicim";
import { OGRENCIDE } from "../durum";
import { useBasvuru } from "../kancalar";
import { belgeAdresi } from "../api";
import { Kutu, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

const DURUM_ACIKLAMASI: Record<string, string> = {
  komisyonda: "Başvurun hocanda. İnceleyip onaylayınca ya da düzeltme isteyince ana sayfanda görürsün.",
  duzeltme_istendi: "Hocan bir düzeltme istedi. Ana sayfadan neyin düzeltileceğine bakabilirsin.",
  onaylandi: "Başvurun onaylandı. Listen staj bürosuna gönderilecek.",
  buroda: "Başvurun onaylandı ve staj bürosuna iletildi. Büro SGK girişini yapınca durumun \"Stajda\" olur.",
  stajda: "SGK girişin yapıldı. İyi stajlar!",
  reddedildi: "Başvurun reddedildi.",
};

export function Sonuc() {
  const { basvuru, yukleniyor, hata } = useBasvuru();
  if (yukleniyor) return <Yukleniyor />;
  if (hata) return <Kutu renk="hata" baslik="Başvurun yüklenemedi">{hata}</Kutu>;
  if (!basvuru || OGRENCIDE.has(basvuru.durum) && basvuru.durum !== "duzeltme_istendi") {
    return (
      <>
        <SayfaBasi baslik="Başvurunu henüz göndermedin" />
        <Kutu renk="bilgi" sag={<Bag className="dugme" href={basvuru ? ADRESLER.ek3 : ADRESLER.gunler}>{basvuru ? "EK-3'e git" : "Yeni başvuru"}</Bag>}>
          <p>Belgelerini yükleyip EK-3'ü onayladıktan sonra başvurunu gönderebilirsin.</p>
        </Kutu>
      </>
    );
  }

  const b = basvuru;
  const etiket = (belge: string, alan: string) => {
    const x = b.belgeler[belge as "EK-1" | "EK-2"];
    return x?.alanlar?.[alan]?.etiket ?? x?.isaretler?.[alan]?.etiket ?? alan;
  };
  return (
    <>
      <section className="siradaki" aria-labelledby="sonuc-baslik">
        <div>
          <h1 id="sonuc-baslik">{b.durum === "komisyonda" ? "Başvurun gönderildi" : `Başvurun: ${b.durum_metni}`}</h1>
          <p>
            {b.gonderim_zamani && `${gunSaat(b.gonderim_zamani)} tarihinde gönderdin. `}
            {DURUM_ACIKLAMASI[b.durum] ?? ""}
          </p>
        </div>
        <Bag className="dugme" href={ADRESLER.anaSayfa}>Ana sayfaya dön</Bag>
      </section>

      {b.imzali_ek1 && (
        <Kutu renk="tamam" baslik="Komisyonun imzaladığı EK-1 hazır"
          sag={<a className="dugme ikincil" href={belgeAdresi(b.imzali_ek1.id)} target="_blank" rel="noopener">İmzalı EK-1'i aç</a>}>
          <p>Formunu işyerine verebilirsin.</p>
        </Kutu>
      )}

      {b.hoca_notu && (
        <Kutu renk={b.durum === "reddedildi" ? "hata" : "uyari"}
          baslik={b.durum === "reddedildi" ? "Hocanın ret gerekçesi" : "Hocanın düzeltme isteği"}>
          <p>{b.hoca_notu}</p>
        </Kutu>
      )}

      {b.hocaya_isaretli && (
        <Kutu renk="uyari" baslik="Başvurun hocana işaretli gitti">
          {b.duzeltilen_bilgiler.length > 0 ? (
            <>
              <p>Düzelttiğin bilgiler, okunan halleriyle birlikte hocana gösterilir:</p>
              <ul>
                {b.duzeltilen_bilgiler.map((d) => (
                  <li key={`${d.belge}-${d.alan}`}>
                    {etiket(d.belge, d.alan)}: okunan "{d.okunan ? okunur(d.alan, d.okunan) : "boş"}", senin yazdığın "{d.duzeltilen ? okunur(d.alan, d.duzeltilen) : "boş"}"
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p>Başvurunda hocanın ayrıca bakması gereken maddeler var.</p>
          )}
        </Kutu>
      )}

      <section className="kart" aria-labelledby="ozet-baslik">
        <h2 id="ozet-baslik">Stajın</h2>
        <dl className="ozet">
          <div><dt>Tür</dt><dd>Yaz stajı, {b.kacinci_staj}. staj</dd></div>
          <div><dt>Başlama ve bitiş</dt><dd>{tamTarih(b.baslangic)} – {tamTarih(b.bitis)}</dd></div>
          {b.son_teslim && <div><dt>Defter ve vlog için son gün</dt><dd>{tamTarihGun(b.son_teslim)}</dd></div>}
        </dl>
      </section>
    </>
  );
}
