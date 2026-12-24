// Bildirim ayarları (hoca_kararlari 9. bölüm): e-posta her zaman açıktır; bu cihazda bildirim (web push)
// ve Telegram isteğe bağlıdır. Telegram öğrenci ve komisyon için; danışman ve büro e-posta ile bu cihazda
// bildirimi kullanır. Kanal sunucuda ayarlı değilse (.env) ilgili kart "kullanılamıyor" der.
import { useCallback, useEffect, useState } from "react";
import { ben, pushDene, pushDurumu, telegramKaldir, telegramKodu, type Kullanici, type PushDurumu } from "../api";
import { Dugme } from "../bilesenler/Dugme";
import { Kart } from "../bilesenler/Kart";
import { Uyari } from "../bilesenler/Uyari";
import { bildirimiAc, bildirimiKapat, destekleniyor, mevcutAbonelik } from "../cihaz_bildirimi";
import { Kutu, SayfaBasi } from "../ortak";

const TELEGRAM_ROLLERI = ["ogrenci", "baskan", "uye"];

/** Telegram bağlama: tek kullanımlık bağlantı açılır, Telegram'da Başlat denince kart kendiliğinden yenilenir. */
function Telegram({ kullanici, degisti }: { kullanici: Kullanici; degisti: (k: Kullanici) => void }) {
  const { bagli, koptu, kullanilabilir } = kullanici.telegram;
  const [bekleyen, setBekleyen] = useState<{ adres: string; bitis: number; dakika: number } | null>(null);
  const [mesaj, setMesaj] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);

  useEffect(() => {
    if (!bekleyen) return;
    const sayac = window.setInterval(async () => {
      if (Date.now() > bekleyen.bitis) {
        setBekleyen(null);
        setHata("Bağlantının süresi doldu. Yeniden deneyin.");
        return;
      }
      try {
        const k = await ben();
        if (!k.telegram.bagli) return;
        setBekleyen(null);
        setMesaj("Telegram bağlandı. Bildirimler Telegram'dan gelecek.");
        degisti(k);
      } catch {
        // geçici bağlantı sorunu: sonraki denemede yeniden bakılır
      }
    }, 3000);
    return () => window.clearInterval(sayac);
  }, [bekleyen, degisti]);

  async function bagla() {
    setHata("");
    setMesaj("");
    setBekle(true);
    // Sekme tıklama anında açılır; cevap beklendikten sonra açılırsa tarayıcı engelleyebilir
    const sekme = window.open("", "_blank");
    try {
      const { baglanti, gecerlilik_dk } = await telegramKodu();
      setBekleyen({ adres: baglanti, bitis: Date.now() + gecerlilik_dk * 60_000, dakika: gecerlilik_dk });
      if (sekme) {
        sekme.opener = null;
        sekme.location.href = baglanti;
      }
    } catch (err) {
      sekme?.close();
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  async function kaldir() {
    setHata("");
    setBekle(true);
    try {
      degisti(await telegramKaldir());
      setMesaj("Telegram bağlantısı kaldırıldı. Bildirimler e-posta adresinize gelecek.");
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <>
      <div aria-live="polite">
        {mesaj && <Kutu renk="tamam">{mesaj}</Kutu>}
        {hata && <Kutu renk="hata">{hata}</Kutu>}
        {koptu && !bagli && !bekleyen && (
          <Kutu renk="uyari" baslik="Telegram bağlantınız kalktı">
            <p>Bota ulaşılamıyor, bot engellenmiş olabilir. Mesajlarınız e-posta adresinize geliyor. Telegram'da botun engelini kaldırıp yeniden bağlayabilirsiniz.</p>
          </Kutu>
        )}
        {bekleyen && (
          <Kutu renk="bilgi" baslik="Telegram'da Başlat'a basın">
            <p>Bağlantı {bekleyen.dakika} dakika geçerlidir. Telegram açılmadıysa <a href={bekleyen.adres} target="_blank" rel="noreferrer">buradan aç</a>.</p>
          </Kutu>
        )}
      </div>
      {bagli ? (
        <button type="button" className="baglanti" disabled={bekle} onClick={() => void kaldir()}>Telegram bağlantısını kaldır</button>
      ) : kullanilabilir && (
        <button type="button" className="ikincil kucuk" disabled={bekle} onClick={() => void bagla()}>Telegram'dan bildirim al</button>
      )}
      <p className="ipucu">
        {bagli
          ? "Telegram'a ulaşılamazsa ya da komisyon Telegram'ı kapatırsa mesajlar e-posta adresinize gider."
          : "Telegram bağlı değilken mesajlar e-posta adresinize gider."}
      </p>
    </>
  );
}

/** Bu cihazda bildirim: izin, abonelik, deneme bildirimi. */
function CihazBildirimi() {
  const [durum, setDurum] = useState<PushDurumu | null>(null);
  const [buCihaz, setBuCihaz] = useState(false);
  const [bekle, setBekle] = useState(false);
  const [mesaj, setMesaj] = useState("");
  const [hata, setHata] = useState("");
  const destek = destekleniyor();

  const yukle = useCallback(async () => {
    try {
      setDurum(await pushDurumu());
      setBuCihaz(!!(await mevcutAbonelik()));
    } catch (e) {
      setHata((e as Error).message);
    }
  }, []);
  useEffect(() => { void yukle(); }, [yukle]);

  async function calistir(is: () => Promise<void>, basari: string) {
    setBekle(true);
    setHata("");
    setMesaj("");
    try {
      await is();
      setMesaj(basari);
      await yukle();
    } catch (e) {
      setHata((e as Error).message);
    } finally {
      setBekle(false);
    }
  }

  const izinReddi = destek && Notification.permission === "denied";
  return (
    <Kart baslik="Bu cihazda bildirim" aciklama="Telefonunuzda ya da bilgisayarınızda, site kapalıyken de bildirim görürsünüz. Bildirimde yalnızca konu yazar; ayrıntı için sisteme girersiniz.">
      <div aria-live="polite">
        {mesaj && <Uyari tur="basari">{mesaj}</Uyari>}
        {hata && <Uyari tur="hata">{hata}</Uyari>}
      </div>
      {!durum && !hata ? null : !durum?.acik ? (
        <p className="soluk">Bu özellik sunucuda açılmamış. Bildirimler e-posta adresinize gelir.</p>
      ) : !destek ? (
        <p className="soluk">Bu tarayıcı bildirimi desteklemiyor. iPhone'da önce siteyi ana ekrana ekleyin (Paylaş, Ana Ekrana Ekle), sonra buradan açın.</p>
      ) : izinReddi ? (
        <Uyari tur="dikkat">Bu sitenin bildirim izni kapalı. Tarayıcının site ayarlarından izin verip sayfayı yenileyin.</Uyari>
      ) : buCihaz ? (
        <div className="dugmeler">
          <Dugme tur="ikincil" boyut="kucuk" simge="zil" yukleniyor={bekle}
            onClick={() => void calistir(async () => { await pushDene(); }, "Deneme bildirimi gönderildi.")}>Deneme bildirimi gönder</Dugme>
          <Dugme tur="sessiz" boyut="kucuk" disabled={bekle}
            onClick={() => void calistir(bildirimiKapat, "Bu cihazda bildirim kapatıldı.")}>Bu cihazda kapat</Dugme>
        </div>
      ) : (
        <div><Dugme boyut="kucuk" simge="zil" yukleniyor={bekle}
          onClick={() => void calistir(() => bildirimiAc(durum.genel_anahtar ?? ""), "Bu cihazda bildirim açıldı.")}>Bu cihazda bildirimleri aç</Dugme></div>
      )}
      {durum && durum.abonelik > 0 && <p className="ipucu">Bildirim açık cihaz sayısı: {durum.abonelik}</p>}
    </Kart>
  );
}

export function Bildirimler({ kullanici, degisti }: { kullanici: Kullanici; degisti: (k: Kullanici) => void }) {
  return (
    <>
      <SayfaBasi baslik="Bildirimler">
        Eksik belge, karar, hatırlatma ve soru-cevap mesajları size bu kanallardan ulaşır. E-posta her zaman açıktır.
      </SayfaBasi>
      <div className="iki-sutun">
        <div className="esit">
          <Kart baslik="E-posta">
            <p>Bütün mesajlar <b className="bolunmez">{kullanici.eposta}</b> adresine gönderilir. Okul e-postanız Outlook'ta ve Teams'te de görünür.</p>
            <p className="ipucu">Mesajlarda T.C. kimlik numarası ve belge içeriği yazmaz.</p>
          </Kart>
          <CihazBildirimi />
        </div>
        {TELEGRAM_ROLLERI.includes(kullanici.rol) && (
          <div className="esit">
            <Kart baslik="Telegram" aciklama="Telegram bağlıysa mesajlar e-posta yerine Telegram'dan gelir.">
              <Telegram kullanici={kullanici} degisti={degisti} />
            </Kart>
          </div>
        )}
      </div>
    </>
  );
}
