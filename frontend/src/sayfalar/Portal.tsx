// Herkese açık ana sayfa (yol haritası 8. bölüm): başvuru dönemi, duyurular, güncel boş formlar.
import { useEffect, useState } from "react";
import { portalGetir, type Portal as PortalVerisi } from "../api";
import { gunSaat, tamTarih } from "../bicim";
import { BosDurum } from "../bilesenler/BosDurum";
import { Simge } from "../bilesenler/Simge";
import { Kutu, Rozet, SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER, Bag } from "../yonlendirme";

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

export function Portal() {
  const { veri, hata } = usePortal();

  return (
    <>
      <SayfaBasi baslik="Staj Yönetim Sistemi" ust="Bilgisayar Mühendisliği Bölümü">
        Staj başvurusu, belge teslimi ve komisyon değerlendirmesi tek bir sistem üzerinden yürütülür.
      </SayfaBasi>
      {hata && <Kutu renk="hata" baslik="Sayfa yüklenemedi">{hata}</Kutu>}
      {!veri && !hata && <Yukleniyor />}
      {veri && (
        <div className="iki-sutun">
          <div className="genis dikey">
            <section className="kart" aria-labelledby="portal-donem">
              <div className="kart-basi">
                <h2 id="portal-donem">{veri.donem ? `${veri.donem.yil} yaz stajı başvurusu` : "Başvuru dönemi"}</h2>
                {veri.donem && <Rozet renk={veri.donem.acik ? "tamam" : "sade"}>{veri.donem.acik ? "Başvurular açık" : "Başvurular kapalı"}</Rozet>}
              </div>
              {veri.donem?.acilis && veri.donem.kapanis ? (
                <p className="portal-tarih">{tamTarih(veri.donem.acilis)} – {tamTarih(veri.donem.kapanis)}</p>
              ) : (
                <p className="soluk">Başvuru tarihleri henüz açıklanmadı.</p>
              )}
              {veri.donem?.en_erken_baslangic && (
                <p>En erken staj başlangıcı: <b>{tamTarih(veri.donem.en_erken_baslangic)}</b></p>
              )}
              <div className="dugmeler">
                <Bag className="dugme" href={ADRESLER.anaSayfa}>Başvuruma git</Bag>
                <Bag className="ikincil" href={ADRESLER.stajSureci}>Staj sürecini oku</Bag>
              </div>
            </section>

            <section className="kart" aria-labelledby="portal-duyurular">
              <h2 id="portal-duyurular">Duyurular</h2>
              {veri.duyurular.length === 0 ? (
                <BosDurum baslik="Şu an duyuru yok.">Komisyon yeni bir duyuru yayımladığında burada görünür.</BosDurum>
              ) : (
                <ul className="duyurular">
                  {veri.duyurular.map((d) => (
                    <li key={d.id}>
                      <article aria-labelledby={`duyuru-${d.id}`}>
                        <h3 id={`duyuru-${d.id}`}>{d.baslik}</h3>
                        <p className="soluk kucuk-yazi">
                          {gunSaat(d.olusturma)}{d.guncelleme && ` · güncellendi ${gunSaat(d.guncelleme)}`}
                        </p>
                        <p className="duz-metin">{d.metin}</p>
                      </article>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <div className="dar">
            <section className="kart" aria-labelledby="portal-formlar">
              <h2 id="portal-formlar">Boş formlar</h2>
              <p className="ipucu">Güncel sürümü kullanın; eski sürüm kabul edilmez.</p>
              <ul className="formlar">
                {veri.formlar.map((f) => (
                  <li key={f.tur}>
                    <a className="ikincil kucuk" href={f.adres} download aria-label={`${f.tur} formunu indir`}><Simge ad="indir" boyut={16} />{f.tur}</a>
                    <div>
                      <div>{f.aciklama}</div>
                      {surum(f) && <div className="soluk kucuk-yazi">{surum(f)}</div>}
                    </div>
                  </li>
                ))}
              </ul>
              <p className="ipucu">EK-3'ü sistem doldurur; sicil fişini işyeri komisyona kapalı zarfla gönderir.</p>
            </section>

            <section className="kart" aria-labelledby="portal-soru">
              <h2 id="portal-soru">Sorun mu var?</h2>
              <p>Staj kurallarıyla ilgili sorularınızı soru asistanı cevaplar; cevabın hangi bölümden geldiğini gösterir.</p>
              <Bag className="ikincil" href={ADRESLER.soruSor}>Soru sor</Bag>
            </section>
          </div>
        </div>
      )}
    </>
  );
}
