// Staj sonu (taslak 13; hoca_kararlari 8. bölüm). Staj bitince öğrenci defterin taranmış PDF'ini, vlog
// bağlantısını ve (EK-2 verdiyse) banka dekontunu yükler. Sicil fişini işyeri kapalı zarfla verir, öğrenci
// komisyona elden teslim eder; burada yalnızca "komisyona ulaştı" görünür, içeriği gösterilmez.
// Komisyon defterde düzeltme isteyebilir; stajı değerlendirip kapatınca sonuç burada görünür.
import { useState, type FormEvent } from "react";
import { belgeAdresi, belgeYukle, defterItirazi, vlogKaydet, type Basvuru, type Kontrol, type StajSonu as Veri } from "../api";
import { tamTarih, tamTarihGun } from "../bicim";
import { DosyaYukleme } from "../bilesenler/DosyaYukleme";
import { Dugme, DugmeBag } from "../bilesenler/Dugme";
import { DurumEtiketi } from "../bilesenler/DurumEtiketi";
import { FormAlani } from "../bilesenler/FormAlani";
import { Kart } from "../bilesenler/Kart";
import { Simge } from "../bilesenler/Simge";
import { useTost } from "../bilesenler/Tost";
import { Uyari } from "../bilesenler/Uyari";
import type { Renk } from "../durum";
import { useBasvuru } from "../kancalar";
import { SayfaBasi, Yukleniyor } from "../ortak";
import { ADRESLER } from "../yonlendirme";

const DEFTER_MADDELERI = [38, 39, 40];

function Durum({ tamam, yuklendi, okunuyor }: { tamam: boolean; yuklendi: boolean; okunuyor?: boolean }) {
  const [metin, renk]: [string, Renk] = tamam ? ["Tamam", "tamam"] : okunuyor ? ["Kontrol ediliyor", "bilgi"]
    : yuklendi ? ["Düzeltme gerekiyor", "hata"] : ["Yüklenmedi", "sade"];
  return <DurumEtiketi renk={renk}>{metin}</DurumEtiketi>;
}

/** Defterle ilgili öğrencinin düzelteceği sorunlar; okuma hatası şüphesinde "yanlış okunmuş" denebilir. */
function DefterSorunlari({ b, sorunlar, itirazlar, koy }: {
  b: Basvuru; sorunlar: Kontrol[]; itirazlar: number[]; koy: (b: Basvuru) => void;
}) {
  const [bekle, setBekle] = useState<number | null>(null);
  const [hata, setHata] = useState("");
  if (sorunlar.length === 0 && itirazlar.length === 0) return null;
  async function itiraz(madde: number, deger: boolean) {
    setBekle(madde);
    setHata("");
    try {
      koy(await defterItirazi(b.id, madde, deger));
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(null);
    }
  }
  return (
    <div className="dikey">
      {sorunlar.map((k) => (
        <Uyari key={k.no} tur="hata" sag={k.duzeltilebilir ? (
          <Dugme tur="ikincil" boyut="kucuk" yukleniyor={bekle === k.no} onClick={() => void itiraz(k.no, true)}>
            Defterimde doğru, yanlış okunmuş
          </Dugme>) : undefined}>
          {k.mesaj}
        </Uyari>
      ))}
      {itirazlar.map((no) => (
        <Uyari key={`i${no}`} tur="bilgi" sag={
          <Dugme tur="sessiz" boyut="kucuk" yukleniyor={bekle === no} onClick={() => void itiraz(no, false)}>Geri al</Dugme>}>
          "Yanlış okunmuş" dediniz; komisyon defterinize bakarak karar verecek.
        </Uyari>
      ))}
      {hata && <Uyari tur="hata">{hata}</Uyari>}
    </div>
  );
}

function Yukleme({ b, tur, etiket, aciklama, kucuk, yenile }: {
  b: Basvuru; tur: "DEFTER" | "DEKONT"; etiket: string; aciklama: string; kucuk: boolean; yenile: () => Promise<void>;
}) {
  const [ilerleme, setIlerleme] = useState<number | null>(null);
  const [hata, setHata] = useState("");
  const tost = useTost();
  async function sec(dosya: File) {
    setHata("");
    setIlerleme(0);
    try {
      await belgeYukle(b.id, tur, dosya, setIlerleme);
      tost(tur === "DEFTER" ? "Defter yüklendi; kontrol ediliyor." : "Dekont yüklendi.", "basari");
      await yenile();
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setIlerleme(null);
    }
  }
  return (
    <>
      <DosyaYukleme etiket={etiket} aciklama={aciklama} kucuk={kucuk} kabul={tur === "DEFTER" ? "application/pdf" : undefined}
        ilerleme={ilerleme} mesgul={ilerleme !== null} onSec={(d) => void sec(d)} />
      {hata && <Uyari tur="hata">{hata}</Uyari>}
    </>
  );
}

function Vlog({ b, v, koy }: { b: Basvuru; v: Veri["vlog"]; koy: (b: Basvuru) => void }) {
  const [baglanti, setBaglanti] = useState(v.baglanti ?? "");
  const [bekle, setBekle] = useState(false);
  const [hata, setHata] = useState("");
  const tost = useTost();
  async function kaydet(e: FormEvent) {
    e.preventDefault();
    setBekle(true);
    setHata("");
    try {
      koy(await vlogKaydet(b.id, baglanti.trim()));
      tost("Vlog bağlantısı kaydedildi.", "basari");
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }
  return (
    <form className="dikey" onSubmit={kaydet}>
      <FormAlani etiket="Video bağlantısı" yardim="YouTube, Google Drive ya da OneDrive bağlantısı. Video herkese açık ya da bağlantıya sahip olanlara açık olmalı."
        hata={hata || undefined}>
        {(bag) => <input {...bag} type="url" inputMode="url" value={baglanti} maxLength={500}
          placeholder="https://" onChange={(e) => setBaglanti(e.target.value)} />}
      </FormAlani>
      <div><Dugme type="submit" tur="ikincil" boyut="kucuk" yukleniyor={bekle}>Bağlantıyı kaydet</Dugme></div>
    </form>
  );
}

export function StajSonu() {
  const { basvuru: b, yukleniyor, hata, yenile, koy } = useBasvuru();
  if (yukleniyor) return <Yukleniyor />;
  if (hata) return <Uyari tur="hata" baslik="Sayfa yüklenemedi">{hata}</Uyari>;
  const s = b?.staj_sonu;
  if (!b || !s) {
    return (
      <>
        <SayfaBasi baslik="Staj sonu belgeleri" />
        <Uyari tur="bilgi">Staj sonu belgeleri stajınız bittikten sonra buradan yüklenir.</Uyari>
        <div><DugmeBag tur="ikincil" href={ADRESLER.anaSayfa} simge="geri">Başvuruma dön</DugmeBag></div>
      </>
    );
  }

  const sorunlar = b.kontroller.filter((k) => k.sonuc === "ogrenci_duzeltmeli");
  const defterSorunlari = sorunlar.filter((k) => DEFTER_MADDELERI.includes(k.no));
  const okunuyor = (x: { okuma_durumu: string } | null) => !!x && ["sirada", "okunuyor", "okuma_bekliyor"].includes(x.okuma_durumu);
  const istenen = [s.defter.istenir && !s.defter.teslim, s.vlog.istenir && !s.vlog.teslim,
    s.dekont.istenir && !s.dekont.teslim, s.sicil.istenir && !s.sicil.zarf_teslim];
  const kalan = istenen.filter(Boolean).length;
  const gun = s.kalan_gun;
  const kapandi = b.durum === "tamamlandi";

  let baslik: string;
  if (kapandi) baslik = s.sonuc?.sonuc === "basarisiz" ? "Stajınız başarısız sayıldı" : "Stajınız başarıyla tamamlandı";
  else if (!s.yuklenebilir) baslik = "Staj sonu belgeleri";
  else if (b.durum === "degerlendirmede") baslik = "Belgeleriniz komisyonda";
  else baslik = kalan ? `Stajınız bitti, ${kalan} belgeniz kaldı` : "Belgeleriniz tamam";

  return (
    <>
      <SayfaBasi baslik={baslik}>
        {s.son_teslim && !kapandi && (
          <>Son gün <b>{tamTarihGun(s.son_teslim)}</b>
            {gun !== null && gun >= 0 ? `, ${gun} gününüz var.` : "; süre geçti, yine de yükleyebilirsiniz. Kararı komisyon verir."}</>
        )}
      </SayfaBasi>

      {kapandi && s.sonuc && (
        <Uyari tur={s.sonuc.sonuc === "basarili" ? "basari" : "hata"} baslik={s.sonuc.sonuc === "basarili"
          ? `Staj komisyonu stajınızı ${s.sonuc.kabul_gun ? `${s.sonuc.kabul_gun} iş günü olarak ` : ""}kabul etti.`
          : "Staj komisyonu stajınızı kabul etmedi."}>
          {s.sonuc.notu && <p>Komisyonun notu: {s.sonuc.notu}</p>}
          {s.sonuc.sonuc === "basarili" && <p>Sonuç danışmanınıza iletildi; danışmanınız OBS'ye işler.</p>}
        </Uyari>
      )}
      {!kapandi && b.durum === "degerlendirmede" && (
        <Uyari tur="bilgi" baslik="Komisyon belgelerinizi değerlendiriyor">Karar verilince size bildirim gönderilir.</Uyari>
      )}
      {s.duzeltme && !kapandi && (
        <Uyari tur="dikkat" baslik="Komisyon defterinizde düzeltme istedi">
          <p>{s.duzeltme.gerekce}</p>
          <p className="kucuk-yazi">Düzeltilmiş defteri yeniden yükleyin.</p>
        </Uyari>
      )}
      {!s.yuklenebilir && !kapandi && b.durum !== "degerlendirmede" && (
        <Uyari tur="bilgi">Belgeleri stajınızın bitiş gününden ({tamTarih(b.bitis)}) itibaren yükleyebilirsiniz.</Uyari>
      )}

      <div className="kart-izgarasi">
        {s.defter.istenir && (
          <Kart baslik="Staj defteri" sag={<Durum tamam={s.defter.teslim && !okunuyor(s.defter.belge) && defterSorunlari.length === 0}
            yuklendi={!!s.defter.belge} okunuyor={okunuyor(s.defter.belge)} />}>
            <p className="soluk">
              Defterin taranmış hâli, tek PDF. {s.staj_gunu ? `${s.staj_gunu} iş günü için en az ${s.staj_gunu} sayfa. ` : "Her staj günü için en az bir sayfa. "}
              Her sayfada işyeri imzası ve kaşesi olmalı.
            </p>
            {s.defter.belge && (
              <a href={belgeAdresi(s.defter.belge.id)} target="_blank" rel="noreferrer" className="kucuk-yazi">
                <Simge ad="belge" boyut={16} /> Yüklediğiniz defteri açın{s.defter.belge.sayfa_sayisi ? ` (${s.defter.belge.sayfa_sayisi} sayfa)` : ""}
              </a>
            )}
            <DefterSorunlari b={b} sorunlar={defterSorunlari} itirazlar={s.defter.itirazlar} koy={koy} />
            {s.yuklenebilir && (
              <Yukleme b={b} tur="DEFTER" etiket="Staj defteri PDF dosyası seç" kucuk={!!s.defter.belge}
                aciklama={`Yalnızca PDF, en çok ${s.defter.en_cok_mb} MB.`} yenile={yenile} />
            )}
          </Kart>
        )}

        {s.vlog.istenir && (
          <Kart baslik="Vlog" sag={<Durum tamam={s.vlog.teslim} yuklendi={!!s.vlog.baglanti} />}>
            <p className="soluk">
              En az {s.vlog.en_az_dakika} dakika; ilk, orta ve son günden bölümler. Bağlantıyı ve karekodu defterin son sayfasına da koyun.
            </p>
            {s.yuklenebilir ? <Vlog b={b} v={s.vlog} koy={koy} /> : s.vlog.baglanti && <p className="kirilir">{s.vlog.baglanti}</p>}
          </Kart>
        )}

        {s.dekont.istenir && (
          <Kart baslik="Banka dekontu" sag={<Durum tamam={s.dekont.teslim} yuklendi={!!s.dekont.belge} />}>
            <p className="soluk">Ücretin yattığını gösteren dekont. EK-2 verdiğiniz için gerekiyor.</p>
            {s.dekont.belge && (
              <a href={belgeAdresi(s.dekont.belge.id)} target="_blank" rel="noreferrer" className="kucuk-yazi">
                <Simge ad="belge" boyut={16} /> Yüklediğiniz dekontu açın
              </a>
            )}
            {s.yuklenebilir && (
              <Yukleme b={b} tur="DEKONT" etiket="Banka dekontu dosyası seç" kucuk={!!s.dekont.belge}
                aciklama="PDF ya da fotoğraf (JPEG, PNG)." yenile={yenile} />
            )}
          </Kart>
        )}

        {s.sicil.istenir && (
          <Kart baslik="Sicil fişi" sag={<DurumEtiketi renk={s.sicil.zarf_teslim ? "tamam" : "sade"}>
            {s.sicil.zarf_teslim ? "Komisyona ulaştı" : "Teslim edilmedi"}</DurumEtiketi>}>
            {s.sicil.zarf_teslim ? (
              <p>Kapalı zarfı komisyon {tamTarih(s.sicil.zarf_teslim)} günü teslim aldı. İçeriği gizli olduğu için burada gösterilmez.</p>
            ) : (
              <p>İşyerinin doldurduğu sicil fişini kapalı zarfla komisyona elden teslim edin. Komisyon teslim alınca burada görünür.</p>
            )}
          </Kart>
        )}
      </div>
      <div><DugmeBag tur="sessiz" href={ADRESLER.anaSayfa} simge="geri">Başvuruma dön</DugmeBag></div>
    </>
  );
}
