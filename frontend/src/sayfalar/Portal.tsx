// Herkese açık ana sayfa (taslak 9): başvuru tarihleri (dönemin ayarlarından), duyurular, güncel boş formlar
// ve soru-cevap bağlantısı.
import { useEffect, useState } from "react";
import { portalGetir, type Portal as PortalVerisi } from "../api";
import { tamTarih, tamTarihGun } from "../bicim";
import { BosDurum } from "../bilesenler/BosDurum";
import { DugmeBag } from "../bilesenler/Dugme";
import { DurumEtiketi } from "../bilesenler/DurumEtiketi";
import { Iskelet } from "../bilesenler/Iskelet";
import { Kart } from "../bilesenler/Kart";
import { Simge } from "../bilesenler/Simge";
import { Uyari } from "../bilesenler/Uyari";
import { SayfaBasi } from "../ortak";
import { ADRESLER } from "../yonlendirme";

export function usePortal() {
  const [veri, setVeri] = useState<PortalVerisi | null>(null);
  const [hata, setHata] = useState("");
  useEffect(() => {
    portalGetir().then(setVeri).catch((e: Error) => setHata(e.message));
  }, []);
  return { veri, hata };
}

function surum(f: PortalVerisi["formlar"][number]): string {
  const parcalar = [f.dokuman_no, f.revizyon_no && `Rev. ${f.revizyon_no}`, f.revizyon_tarihi && tamTarih(f.revizyon_tarihi)];
  return parcalar.filter(Boolean).join(" · ");
}

/** "Yaz stajı başvuruları 15 Temmuz'a kadar açık" gibi başlık; dönem yoksa genel başlık. */
function donemBasligi(d: PortalVerisi["donem"]): string {
  if (!d?.acilis || !d.kapanis) return "Başvuru tarihleri henüz açıklanmadı";
  if (d.acik) return `Yaz stajı başvuruları ${tamTarih(d.kapanis)} tarihine kadar açık`;
  if (d.acilmadi) return `Yaz stajı başvuruları ${tamTarih(d.acilis)} tarihinde açılacak`;
  return `${d.yil} yaz stajı başvuruları kapandı`;
}

export function Portal() {
  const { veri, hata } = usePortal();
  const d = veri?.donem;
  const donemIci = veri?.sayilar.donem_ici_basvuru_son_gun;
  const enAz = veri?.sayilar.teslim_en_az_gun_once;

  return (
    <>
      <SayfaBasi baslik="Staj Yönetim Sistemi" ust="Bilgisayar Mühendisliği Bölümü">
        Staj başvurusu, belge teslimi ve komisyon değerlendirmesi tek bir sistem üzerinden yürütülür.
      </SayfaBasi>
      {hata && <Uyari tur="hata" baslik="Sayfa yüklenemedi">{hata}</Uyari>}
      {!veri && !hata && <Iskelet satir={5} />}
      {veri && (
        <div className="iki-sutun">
          <div className="genis">
            <Kart etiket="Başvuru tarihleri" className="portal-giris">
              <div>{d && <DurumEtiketi renk={d.acik ? "tamam" : "sade"}>{d.acik ? "Başvurular açık" : "Başvurular kapalı"}</DurumEtiketi>}</div>
              <h2>{donemBasligi(d ?? null)}</h2>
              {d?.acilis && d.kapanis && (
                <p>
                  Yaz stajı başvuru dönemi: <b>{tamTarih(d.acilis)} – {tamTarih(d.kapanis)}</b>.
                  {d.en_erken_baslangic && <> En erken <b>{tamTarihGun(d.en_erken_baslangic)}</b> günü staja başlayabilirsiniz.</>}
                </p>
              )}
              {(donemIci || enAz) && (
                <p className="soluk">
                  {donemIci && `Dönem içi stajda başvuru her ayın ${donemIci}. gününe kadardır. `}
                  {enAz && `Başvurunuzu staj başlangıcından en az ${enAz} gün önce gönderin.`}
                </p>
              )}
              <div className="dugmeler">
                <DugmeBag href={ADRESLER.anaSayfa} sagSimge="ileri">Başvuru yap</DugmeBag>
                <DugmeBag tur="ikincil" href={ADRESLER.stajSureci} simge="kitap">Nasıl yapılır</DugmeBag>
              </div>
            </Kart>

            <Kart baslik="Duyurular">
              {veri.duyurular.length === 0 ? (
                <BosDurum baslik="Şu an duyuru yok.">Komisyon yeni bir duyuru yayımladığında burada görünür.</BosDurum>
              ) : (
                <ul className="duyurular">
                  {veri.duyurular.map((y) => (
                    <li key={y.id}>
                      <article aria-labelledby={`duyuru-${y.id}`}>
                        <p className="soluk kucuk-yazi">{tamTarih(y.olusturma)}{y.guncelleme && ` · güncellendi ${tamTarih(y.guncelleme)}`}</p>
                        <h3 id={`duyuru-${y.id}`}>{y.baslik}</h3>
                        <p className="duz-metin">{y.metin}</p>
                      </article>
                    </li>
                  ))}
                </ul>
              )}
            </Kart>
          </div>

          <div className="dar">
            <Kart baslik="Güncel formlar" aciklama="Eski sürümle yapılan başvurular kabul edilmez.">
              <ul className="formlar">
                {veri.formlar.map((f) => (
                  <li key={f.tur}>
                    <a className="ikincil kucuk" href={f.adres} download aria-label={`${f.ad} indir`}><Simge ad="indir" boyut={16} />İndir</a>
                    <div>
                      <div><b>{f.ad}</b></div>
                      <div className="soluk kucuk-yazi">{f.aciklama}</div>
                      {surum(f) && <div className="soluk kucuk-yazi">{surum(f)}</div>}
                    </div>
                  </li>
                ))}
              </ul>
              <p className="ipucu">EK-1 ve EK-2'yi sistemde doldurup indirirsiniz. EK-3'ü indirmeniz gerekmez; sistem sizin için doldurur.</p>
            </Kart>

            <Kart baslik="Aklınıza takılan bir şey mi var?">
              <p>Staj kurallarıyla ilgili sorunuzu sorun; cevabı kaynağıyla birlikte alın. Komisyonun cevapladığı sorular herkese açıktır.</p>
              <div><DugmeBag tur="ikincil" href={ADRESLER.soruSor} simge="soru">Soru sor</DugmeBag></div>
            </Kart>
          </div>
        </div>
      )}
    </>
  );
}
