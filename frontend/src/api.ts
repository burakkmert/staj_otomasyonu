// Arka uçla konuşan küçük yardımcılar. Çerez tarayıcı tarafından otomatik gönderilir;
// JWT'yi JavaScript hiç görmez (httpOnly).

import { blobHatasiAgdanMi } from "./yuklemeHatasi";

export type Kullanici = {
  eposta: string;
  ad_soyad: string | null;
  ogrenci_no: string | null;
  telefon: string | null;
  /** Telegram bağlı mı (değilse e-posta gider); koptu: bot engellendiği için bağlantı kalktı */
  telegram: { bagli: boolean; koptu: boolean; kullanilabilir: boolean };
  rol: string;
  /** Menüde görünen rol: Öğrenci, Komisyon başkanı, Danışman, Staj bürosu */
  rol_metni: string;
  profil_eksik: boolean;
  /** Deneme modunda örnek hesapla girilmiş: üstte şerit gösterilir */
  demo?: boolean;
};

export const HOCA_ROLLERI = ["baskan", "uye", "danisman", "buro"];
/** Komisyon: başkan ve üye. Birinin kararı yeterli; panel yalnızca başkanda. */
export const KOMISYON_ROLLERI = ["baskan", "uye"];

export type Profil = { ad_soyad: string; ogrenci_no: string; telefon: string };

export type OkumaDurumu = "sirada" | "okunuyor" | "okundu" | "okuma_bekliyor" | "hata";

export type Alan = {
  etiket: string; deger: string | null; okunan: string | null; durum: string; duzeltildi: boolean; gizli?: boolean;
  /** Sistemde doldurulan formda: belgede yazan girilenle aynı mı ("ayni", "farkli", "belirsiz"); null: belgeden okunur */
  uyum?: "ayni" | "farkli" | "belirsiz" | null;
  /** Belgede yazan (uyum farklıysa) */
  belgede?: string | null;
  /** Elle değiştirilmiş ya da üstü çizilmiş ("evet") ya da model emin değil ("emin_degil") */
  elle?: "evet" | "emin_degil" | null;
  /** Öğrenci "Formumda doğru yazıyor, yanlış okunmuş" dedi */
  itiraz?: boolean;
};
export type Isaret = { etiket: string; deger: string | null; okunan: string | null; duzeltildi: boolean };

export type BelgeBilgisi = {
  id: number;
  tur: string;
  ad: string | null;
  yukleme: string;
  okuma_durumu: OkumaDurumu;
  okuma_hatasi: string | null;
  sonraki_deneme: string | null;
  okunabildi?: boolean;
  okunamama_nedenleri?: string[];
  alanlar?: Record<string, Alan>;
  isaretler?: Record<string, Isaret>;
  /** Belge sistemde doldurulup indirilen formun taramasıdır; bilgiler girilenle karşılaştırılır */
  dogrulama?: boolean;
  form_surumu?: number | null;
  /** Bilgiler belge yüklendikten sonra değişti: belge geçersiz, form yeniden indirilmeli */
  eski_surum?: boolean;
};

/** Sistemde doldurulan bir formun kısa durumu */
export type FormOzeti = {
  tur: "EK-1" | "EK-1A" | "EK-2";
  /** Yükleme yerindeki adı (EK-1A da EK-1 olarak yüklenir) */
  belge: "EK-1" | "EK-2";
  kaydedildi: boolean;
  hatali: boolean;
  indirildi: boolean;
  guncel_surum: number | null;
  yeniden_indirilmeli: boolean;
};

export type Kontrol = {
  no: number;
  belge: string;
  aciklama: string;
  sonuc: "gecti" | "ogrenci_duzeltmeli" | "hocaya_duser" | "durur";
  mesaj: string | null;
  alanlar: { belge: string; alan: string; etiket: string }[];
  duzeltilebilir: boolean;
  dikkat: boolean;
};

export type BasvuruOzeti = {
  id: number;
  staj_turu: string;
  kacinci_staj: number;
  baslangic: string;
  bitis: string;
  cumartesi: boolean;
  durum: string;
  durum_metni: string;
  siradaki_adim: string | null;
  donem_kapanis: string;
  son_teslim: string | null;
  eksik_sayisi: number;
  gonderim_zamani: string | null;
  /** Hoca düzeltme istediyse ya da reddettiyse yazdığı gerekçe */
  hoca_notu: string | null;
  /** Pazartesi dışı başlangıçta öğrencinin yazdığı sebep */
  baslangic_sebebi: string | null;
  /** EK-1 staj başlangıcından en az 10 gün (ayar) önce yüklenmedi: gönderilebilir ama uyarı görünür */
  gec_basvuru: boolean;
  /** Komisyon "İncelemeye aldım" diyene kadar öğrenci geri çekebilir */
  geri_cekilebilir: boolean;
  incelemede: boolean;
  /** Doldurulacak formlar: EK-1 (dönem içinde EK-1A), ücret "Evet" ise EK-2 */
  formlar: FormOzeti[];
};

/** Onaylanmış başvuruda iptal ya da tarih değişikliği talebi; kararı komisyon verir */
export type Talep = {
  id: number;
  tur: "iptal" | "tarih";
  tur_metni: string;
  sebep: string;
  yeni_baslangic: string | null;
  yeni_cumartesi: boolean | null;
  durum: "bekliyor" | "kabul" | "ret";
  durum_metni: string;
  olusturma: string;
  karar_zamani: string | null;
  karar_notu: string | null;
  karar_veren: string | null;
};

/** Staj sonu belgeleri (app.staj_sonu.bilgi). Sicil fişinden yalnızca zarfın teslim günü gelir. */
export type StajSonuBelgesi = BelgeBilgisi & { mime_turu: string; sayfa_sayisi: number | null };
export type StajSonu = {
  yuklenebilir: boolean;
  son_teslim: string | null;
  gecikti: boolean;
  /** Son teslime kalan gün (sistemin bugünüyle; geçtiyse eksi) */
  kalan_gun: number | null;
  /** Sistemin bugünü (geliştirmede sahte tarih olabilir) */
  bugun: string;
  staj_gunu: number | null;
  defter: { istenir: boolean; belge: StajSonuBelgesi | null; teslim: boolean; itirazlar: number[]; en_cok_mb: number };
  vlog: { istenir: boolean; baglanti: string | null; teslim: boolean; en_az_dakika: number };
  dekont: { istenir: boolean; belge: StajSonuBelgesi | null; teslim: boolean };
  sicil: { istenir: boolean; zarf_teslim: string | null };
  /** Komisyonun defterde istediği düzeltme (gerekçesiyle) */
  duzeltme: { gerekce: string; zaman: string } | null;
  /** Komisyonun kararı: stajın kapanışı */
  sonuc: { sonuc: "basarili" | "basarisiz"; kabul_gun: number | null; notu: string | null; zaman: string } | null;
};

export type Basvuru = BasvuruOzeti & {
  belgeler: Record<"EK-1" | "EK-2", BelgeBilgisi | null>;
  /** Komisyonun imzaladığı EK-1 (toplu işlemde dağıtılır) */
  imzali_ek1: BelgeBilgisi | null;
  ek2_gerekli: boolean;
  kontroller: Kontrol[];
  onay: { zaman: string } | null;
  onay_gerekli: boolean;
  gonderilebilir: boolean;
  engeller: string[];
  hocaya_isaretli: boolean;
  duzeltilen_bilgiler: { belge: string; alan: string; okunan: string | null; duzeltilen: string | null }[];
  talep_edilebilir: boolean;
  talepler: Talep[];
  staj_sonu: StajSonu | null;
};

export type Donem = {
  yil: number;
  staj_turleri: { tur: string; acik: boolean; mesaj?: string }[];
  acilis: string | null;
  kapanis: string;
  acik: boolean;
  kalan_gun: number | null;
  en_erken_baslangic: string | null;
  baslangic_secenekleri: string[];
  zorunlu_staj_sayisi: number;
  /** EK-1 staj başlangıcından en az bu kadar gün önce yüklenmeli */
  en_az_gun_once: number;
  bugun: string;
};

export type TakvimGunu = { tarih: string; sayilir: boolean; sira: number | null; tatil: string | null };
export type StajGunleri = {
  baslangic: string;
  bitis: string;
  cumartesi: boolean;
  pazartesi_disi: boolean;
  sebep_gerekli: boolean;
  gunler: TakvimGunu[];
};

export type GunSecimi = { kacinci_staj: number; baslangic: string; cumartesi: boolean; baslangic_sebebi?: string | null };

/** Sunucunun ya da bağlantının hatası. mesaj öğrenciye olduğu gibi gösterilir. */
export class ApiHatasi extends Error {
  constructor(
    public durum: number,
    mesaj: string,
    public ayrinti: Record<string, unknown> = {},
  ) {
    super(mesaj);
  }
}

// Oturum bitince (401) uygulama giriş sayfasına döner; main.tsx bunu dinler.
export const OTURUM_BITTI = "oturum-bitti";

const DURUM_MESAJI: Record<number, string> = {
  403: "Bu sayfaya erişim yetkiniz yok.",
  404: "Aradığınız kayıt bulunamadı.",
  413: "Dosya çok büyük.",
  415: "Bu dosya türü yüklenemez. PDF, JPG ya da PNG yükleyin.",
};

const BLOB_SUNUCU_HATASI = "Yükleme sunucuda başarısız oldu. Biraz sonra yeniden deneyin; sürerse yöneticiye bildirin.";
const BAGLANTI_YOK = "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edip yeniden deneyin.";

/** Sunucunun hata cevabından kullanıcıya gösterilecek ApiHatasi'ni kurar. */
function hataUret(yol: string, durum: number, veri: { detail?: unknown } | null): ApiHatasi {
  const detay = veri?.detail as unknown;
  let mesaj: string | undefined;
  let ayrinti: Record<string, unknown> = {};
  if (typeof detay === "string") mesaj = detay;
  else if (detay && typeof detay === "object" && !Array.isArray(detay)) {
    ayrinti = detay as Record<string, unknown>;
    if (typeof ayrinti.mesaj === "string") mesaj = ayrinti.mesaj;
  } else if (durum === 422) mesaj = "Girdiğiniz bilgilerden biri geçersiz. Kontrol edip yeniden deneyin.";
  // Açılıştaki /api/ben 401 alırsa kullanıcı zaten giriş yapmamıştır; "oturum bitti" denmez.
  if (durum === 401 && !yol.startsWith("/api/giris") && yol !== "/api/ben") {
    window.dispatchEvent(new Event(OTURUM_BITTI));
    mesaj = "Oturumunuz sona erdi. Yeniden giriş yapın.";
  }
  if (durum >= 500) mesaj = "Sunucuda bir sorun çıktı. Biraz sonra yeniden deneyin.";
  return new ApiHatasi(durum, mesaj ?? DURUM_MESAJI[durum] ?? "Bir hata oluştu.", ayrinti);
}

async function istek<T>(yol: string, govde?: unknown, yontem = "POST"): Promise<T> {
  const form = govde instanceof FormData;
  let cevap: Response;
  try {
    cevap = await fetch(yol, {
      method: yontem,
      headers: govde === undefined || form ? undefined : { "Content-Type": "application/json" },
      body: govde === undefined ? undefined : form ? govde : JSON.stringify(govde),
      credentials: "same-origin",
    });
  } catch {
    throw new ApiHatasi(0, BAGLANTI_YOK);
  }
  const veri = await cevap.json().catch(() => ({}));
  if (!cevap.ok) throw hataUret(yol, cevap.status, veri);
  return veri as T;
}

const al = <T,>(yol: string) => istek<T>(yol, undefined, "GET");

// --- giriş ve profil ---

/** Öğrenci numarasıyla ({ ogrenci_no }) ya da e-postayla ({ eposta }) giriş. Öğrenci kodu okul e-postasına
 * (kanal "okul", varsayılan) ya da kişisel e-postasına (kanal "kisisel", kisisel_eposta) ister. Kişisel e-postada
 * numara yazılmazsa adresin bağlı olduğu hesaba gider; bağlı değilse cevapta numara_gerekli döner. */
export type GirisKimligi = {
  ogrenci_no?: string; eposta?: string; kanal?: "okul" | "kisisel"; kisisel_eposta?: string;
};

/** Giriş ekranının bilgileri: kişisel e-postayla öğrenci girişi açık mı, okul adresinin alan adı */
export type GirisSecenekleri = { kisisel_eposta: boolean; okul_alan_adi: string; demo_kodu?: string | null };
export const girisSecenekleri = () => al<GirisSecenekleri>("/api/giris/secenekler");

export type KodCevabi = {
  mesaj: string; adres: string; gecerlilik_dk: number; tekrar_sn: number;
  numara_gerekli: boolean;   // kişisel e-posta bir numaraya bağlı değil: kod gönderilmedi, numara istenir
  demo_kodu?: string;        // örnek hesap: e-posta gönderilmedi, sabit kod
};

export const kodIste = (kimlik: GirisKimligi) => istek<KodCevabi>("/api/giris/kod-iste", kimlik);

export const kodGir = (kimlik: GirisKimligi, kod: string) =>
  istek<{ ad_soyad: string; rol: string }>("/api/giris/kod-gir", { ...kimlik, kod });

export const cikis = () => istek("/api/giris/cikis");

export const ben = () => al<Kullanici>("/api/ben");

export const profilDoldur = (profil: Profil) => istek<Kullanici>("/api/ben/profil", profil, "PUT");

export const telefonDegistir = (telefon: string) => istek<Kullanici>("/api/ben/telefon", { telefon }, "PUT");

/** Bilgilerim: ad soyad ve telefon (başvuru komisyona gönderilene kadar düzenlenir); numara ve e-postalar salt okunur */
export type Bilgilerim = {
  ad_soyad: string | null; telefon: string | null; ogrenci_no: string | null; okul_eposta: string;
  kisisel_eposta: string | null; duzenlenebilir: boolean; kilit_mesaji: string | null;
};
export const bilgilerim = () => al<Bilgilerim>("/api/ben/bilgiler");
export const bilgilerimiDegistir = (ad_soyad: string, telefon: string) =>
  istek<Bilgilerim & { eskiyen_formlar: string[]; kullanici: Kullanici }>("/api/ben/bilgiler", { ad_soyad, telefon }, "PUT");

/** Telegram'ı bağlamak için tek kullanımlık, süreli bağlantı */
export const telegramKodu = () =>
  istek<{ baglanti: string; son_gecerlilik: string; gecerlilik_dk: number }>("/api/ben/telegram/kod");

export const telegramKaldir = () => istek<Kullanici>("/api/ben/telegram", undefined, "DELETE");

// --- bu cihazda bildirim (web push) ---
export type PushDurumu = { acik: boolean; genel_anahtar: string | null; abonelik: number };
export const pushDurumu = () => al<PushDurumu>("/api/ben/push");
export const pushAboneOl = (a: { endpoint: string; p256dh: string; auth: string }) =>
  istek<PushDurumu>("/api/ben/push", a);
export const pushAboneligiKaldir = (endpoint: string) => istek<PushDurumu>("/api/ben/push/kaldir", { endpoint });
export const pushDene = () => istek<{ gonderilen: number }>("/api/ben/push/dene");

// --- öğrenci girişi: kişisel e-posta (başkan) ---
export type OgrenciGirisi = { sunucuda_acik: boolean; panelde_acik: boolean; acik: boolean };
export const ogrenciGirisi = () => al<OgrenciGirisi>("/api/yonetim/ogrenci-girisi");
export const ogrenciGirisiDegistir = (acik: boolean) => istek<OgrenciGirisi>("/api/yonetim/ogrenci-girisi", { acik });
export type OgrenciHesabi = {
  ad_soyad: string | null; ogrenci_no: string | null; telefon: string | null; okul_eposta: string;
  kisisel_eposta: string | null; okul_dogrulandi: boolean;
};
export const ogrenciBilgileriniDuzelt = (ogrenciNo: string, ad_soyad: string, telefon: string) =>
  istek<OgrenciHesabi & { eskiyen_formlar: string[] }>("/api/yonetim/ogrenci-hesabi/bilgiler",
    { ogrenci_no: ogrenciNo, ad_soyad, telefon });
export const ogrenciHesabi = (ogrenciNo: string) =>
  al<OgrenciHesabi>(`/api/yonetim/ogrenci-hesabi?${new URLSearchParams({ ogrenci_no: ogrenciNo })}`);
export const kisiselEpostaSifirla = (ogrenciNo: string) =>
  istek<OgrenciHesabi>("/api/yonetim/ogrenci-hesabi/kisisel-eposta-sifirla", { ogrenci_no: ogrenciNo });

// --- personelin kişisel e-postası (başkan) ---
export type PersonelHesabi = {
  id: number; ad_soyad: string | null; rol: "baskan" | "uye" | "danisman" | "buro"; eposta: string;
  kisisel_eposta: string | null;
};
export const personelListesi = () => al<PersonelHesabi[]>("/api/yonetim/personel");
/** Boş adres kişisel e-postayı siler. */
export const personelKisiselEposta = (kullaniciId: number, kisiselEposta: string) =>
  istek<PersonelHesabi>("/api/yonetim/personel/kisisel-eposta", { kullanici_id: kullaniciId, kisisel_eposta: kisiselEposta });

// --- e-posta ayarlarını deneme (başkan) ---
export type EpostaDenemesi = { gonderildi: boolean; alici: string; yontem: string; mesaj: string };
export const testEpostasi = () => istek<EpostaDenemesi>("/api/yonetim/test-eposta");

// --- yapay zekâ sağlayıcısı (başkan; salt okunur) ---
export type YapayZekaBilgisi = {
  saglayici: string; okuma_modeli: string; sohbet_modeli: string; yerel: boolean;
  adres: string | null; zaman_asimi_sn: number | null;
};
export type YapayZekaDenemesi = YapayZekaBilgisi & {
  basarili: boolean; mesaj: string; sure_sn: number | null; eksik_modeller: string[];
};
export const yapayZekaBilgisi = () => al<YapayZekaBilgisi>("/api/yonetim/yapay-zeka");
export const yapayZekaDene = () => istek<YapayZekaDenemesi>("/api/yonetim/yapay-zeka/dene");

// --- başvuru ---

export const basvuruDonemi = () => al<Donem>("/api/basvuru-donemi");

export const stajGunleri = (baslangic: string, cumartesi: boolean) =>
  al<StajGunleri>(`/api/takvim/staj-gunleri?baslangic=${baslangic}&cumartesi=${cumartesi}`);

export const basvurularim = () => al<BasvuruOzeti[]>("/api/basvurular");

export const basvuruGetir = (id: number) => al<Basvuru>(`/api/basvurular/${id}`);

export const basvuruAc = (secim: GunSecimi) =>
  istek<Basvuru>("/api/basvurular", { staj_turu: "yaz", ...secim });

export const gunleriKaydet = (id: number, secim: GunSecimi) =>
  istek<Basvuru>(`/api/basvurular/${id}/gunler`, secim, "PUT");

/** Belgeyi yükler; ilerleme (0-1) verilirse yükleme sürerken çağrılır. */
export const vlogKaydet = (id: number, baglanti: string) =>
  istek<Basvuru>(`/api/basvurular/${id}/vlog`, { baglanti }, "PUT");
export const defterItirazi = (id: number, madde: number, itiraz = true) =>
  istek<Basvuru>(`/api/basvurular/${id}/defter-itirazi`, { madde, itiraz }, "PUT");

// --- yükleme yolu: Docker'da form (multipart); Vercel'de dosya tarayıcıdan Blob'a doğrudan gider ---

type YuklemeHedefi = { hedef: "belge" | "sicil" | "kaynak"; basvuru_id?: number; tur?: string };
let yuklemeYontemi: Promise<"blob" | "form"> | null = null;

/** Sunucu hangi yükleme yolunu kullanıyor (bir kez sorulur). */
function yontem(): Promise<"blob" | "form"> {
  yuklemeYontemi ??= fetch("/api/yukleme/yontem", { credentials: "include" })
    .then((y) => (y.ok ? y.json() : { yontem: "form" }))
    .then((v: { yontem?: string }) => (v.yontem === "blob" ? "blob" : "form"))
    .catch(() => "form" as const);
  return yuklemeYontemi;
}

/** Blob yolu: sunucudan kısa ömürlü izin al, dosyayı Blob'a yükle, sunucuya "tamamlandı" de.
 *  Dosya herkese açık değildir (özel depo); sunucu dosyayı okuyup bugünkü denetimlerden geçirir. */
async function blobaYukle<T>(hedef: YuklemeHedefi, dosya: File, ilerleme?: (oran: number) => void,
                            ad = ""): Promise<T> {
  const izin = await istek<{ yol: string; fis: string; en_cok_bayt: number }>("/api/yukleme/hazirla", hedef);
  if (dosya.size > izin.en_cok_bayt) {
    throw new ApiHatasi(413, `Dosya en çok ${Math.floor(izin.en_cok_bayt / 1024 / 1024)} MB olabilir.`);
  }
  const { upload } = await import("@vercel/blob/client");
  try {
    await upload(izin.yol, dosya, {
      access: "private",
      handleUploadUrl: "/api/yukleme/jeton",
      clientPayload: izin.fis,
      contentType: dosya.type || undefined,
      onUploadProgress: (e) => ilerleme?.(e.percentage / 100),
    });
  } catch (hata) {
    throw new ApiHatasi(0, blobHatasiAgdanMi(hata) ? BAGLANTI_YOK : BLOB_SUNUCU_HATASI);
  }
  return istek<T>("/api/yukleme/tamamla", { fis: izin.fis, ozgun_ad: dosya.name, ad });
}

export async function belgeYukle(id: number, tur: string, dosya: File, ilerleme?: (oran: number) => void) {
  if ((await yontem()) === "blob") {
    return blobaYukle<{ belge: BelgeBilgisi; basvuru_durumu: string }>(
      { hedef: "belge", basvuru_id: id, tur }, dosya, ilerleme);
  }
  const yol = `/api/basvurular/${id}/belgeler/${tur}`;
  const form = new FormData();
  form.append("dosya", dosya);
  return new Promise<{ belge: BelgeBilgisi; basvuru_durumu: string }>((coz, reddet) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", yol);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) ilerleme?.(e.loaded / e.total); };
    xhr.onerror = () => reddet(new ApiHatasi(0, BAGLANTI_YOK));
    xhr.onload = () => {
      let veri: { detail?: unknown } | null = null;
      try { veri = JSON.parse(xhr.responseText); } catch { veri = null; }
      if (xhr.status >= 200 && xhr.status < 300) coz(veri as unknown as { belge: BelgeBilgisi; basvuru_durumu: string });
      else reddet(hataUret(yol, xhr.status, veri));
    };
    xhr.send(form);
  });
}

export const duzeltmeYap = (id: number, belge: string, alan: string, deger: string | null) =>
  istek<Basvuru>(`/api/basvurular/${id}/duzeltme`, { belge, alan, deger }, "PUT");

/** "Formumda doğru yazıyor, yanlış okunmuş": alan komisyona işaretli düşer. itiraz false geri alır. */
export const yanlisOkunmus = (id: number, belge: string, alan: string, itiraz = true) =>
  istek<Basvuru>(`/api/basvurular/${id}/yanlis-okunmus`, { belge, alan, itiraz }, "PUT");

// --- formlar (sistemde doldurulur) ---

export type FormAlani = {
  anahtar: string;
  etiket: string;
  /** Resmi formdaki bölüm: Öğrencinin / Staj yapılan yerin / İşveren veya yetkilinin */
  bolum: string;
  tur: string;
  kilitli: boolean;
  /** Kilitli alanın nereden geldiği */
  kaynak: string | null;
  zorunlu: boolean;
  not: string | null;
  kase_istisnasi: boolean;
  deger: string;
};

export type FormEkrani = {
  tur: "EK-1" | "EK-1A" | "EK-2";
  ad: string;
  kaydedildi: boolean;
  alanlar: FormAlani[];
  /** alan -> sorun; doluysa indirme kapalı */
  hatalar: Record<string, string>;
  indirilebilir: boolean;
  son_surum: number | null;
  guncel_surum: number | null;
  /** Daha önce indirildi ama bilgiler sonradan değişti */
  yeniden_indirilmeli: boolean;
  dosya_adi: string;
  degistirilebilir: boolean;
  yeniden_indirilmesi_gereken?: string[];
};

export const formGetir = (id: number, tur: string) => al<FormEkrani>(`/api/basvurular/${id}/formlar/${tur}`);

export const formKaydet = (id: number, tur: string, degerler: Record<string, string>) =>
  istek<FormEkrani>(`/api/basvurular/${id}/formlar/${tur}`, { degerler }, "PUT");

/** Doldurulmuş formun PDF'ini indirir (tarayıcıya dosya olarak verir). Hatalı alan varsa ApiHatasi. */
export async function formIndir(id: number, tur: string, dosyaAdi: string): Promise<void> {
  let cevap: Response;
  try {
    cevap = await fetch(`/api/basvurular/${id}/formlar/${tur}/pdf`, { credentials: "same-origin" });
  } catch {
    throw new ApiHatasi(0, BAGLANTI_YOK);
  }
  if (!cevap.ok) {
    const veri = await cevap.json().catch(() => ({}));
    const detay = veri?.detail;
    const mesaj = typeof detay?.mesaj === "string" ? detay.mesaj
      : cevap.status >= 500 ? "Form şu an hazırlanamadı. Biraz sonra yeniden deneyin." : "Form indirilemedi.";
    throw new ApiHatasi(cevap.status, mesaj, typeof detay === "object" && detay ? detay : {});
  }
  const adres = URL.createObjectURL(await cevap.blob());
  const bag = document.createElement("a");
  bag.href = adres;
  bag.download = dosyaAdi;
  document.body.appendChild(bag);
  bag.click();
  bag.remove();
  window.setTimeout(() => URL.revokeObjectURL(adres), 10000);
}

export type Ek3Hucresi = {
  sutun: string;
  baslik: string;
  belge: string;
  alan: string;
  deger: string | null;
  okunan: string | null;
  sari: boolean;
  duzeltildi: boolean;
  belge_hazir: boolean;
  /** TC ve IBAN: değer gizlenmiş gelir, düzeltme kutusu boş açılır. */
  gizli?: boolean;
};

export type Ek3 = {
  ucretli: boolean;
  /** Bilgiler sistemde girilenden gelir; sarı: belgede tutmuyor ya da net okunamadı */
  girilenden?: boolean;
  ogrenci_bilgileri: Ek3Hucresi[];
  isletme_bilgileri: Ek3Hucresi[];
  sari_alanlar: string[];
  tamam: boolean;
  onay: { zaman: string } | null;
};

export const ek3Getir = (id: number) => al<Ek3>(`/api/basvurular/${id}/ek3`);
export const onayVer = (id: number) => istek<Basvuru>(`/api/basvurular/${id}/onay`);
export const gonder = (id: number) => istek<Basvuru>(`/api/basvurular/${id}/gonder`);
export const geriCek = (id: number) => istek<Basvuru>(`/api/basvurular/${id}/geri-cek`);
export const talepAc = (id: number, t: { tur: "iptal" | "tarih"; sebep: string; yeni_baslangic?: string | null }) =>
  istek<Basvuru>(`/api/basvurular/${id}/talepler`, t);

export const belgeAdresi = (belgeId: number) => `/api/belgeler/${belgeId}/dosya`;
export const bosFormAdresi = (tur: "EK-1" | "EK-2") => `/api/bos-formlar/${tur}`;

/** Öğrencinin bu dönemdeki başvurusu: iptal edilmemiş son başvuru; yoksa null. */
export async function guncelBasvuru(): Promise<Basvuru | null> {
  const liste = (await basvurularim()).filter((b) => b.durum !== "iptal");
  return liste.length ? basvuruGetir(liste[liste.length - 1].id) : null;
}

// --- hoca ---

export type HocaSatiri = {
  id: number;
  ogrenci: { ad_soyad: string | null; ogrenci_no: string | null; okul_dogrulandi: boolean };
  donem: { id: number; yil: number; staj_turu: string };
  kacinci_staj: number;
  baslangic: string;
  bitis: string;
  cumartesi: boolean;
  /** Staj bürosunun SGK listesini en geç istediği gün */
  sgk_son_gun: string;
  isyeri: string | null;
  durum: string;
  durum_metni: string;
  gonderim_zamani: string | null;
  isaretli: boolean;
  incelemede: boolean;
  obs_islendi: string | null;
  dikkat: string[];
  rutin: string[];
};

export type HocaListesi = {
  sekme: string;
  sekmeler: { ad: string; metin: string; sayi: number }[];
  donemler: { id: number; yil: number; staj_turu: string; acilis: string | null; kapanis: string | null }[];
  basvurular: HocaSatiri[];
  karar_verebilir: boolean;
};

export type GecmisKaydi = {
  islem: string;
  eski: string | null;
  yeni: string | null;
  neden: string | null;
  zaman: string;
  kim: string;
  rol: string | null;
};

export type Inceleme = Omit<Basvuru, "belgeler"> & {
  belgeler: Record<"EK-1" | "EK-2", (BelgeBilgisi & { mime_turu: string }) | null>;
  ogrenci: {
    ad_soyad: string | null; ogrenci_no: string | null; eposta: string; telefon: string | null;
    kisisel_eposta: string | null; okul_dogrulandi: boolean;
  };
  donem: { id: number; yil: number; staj_turu: string };
  ek3: Omit<Ek3, "onay">;
  gecmis: GecmisKaydi[];
  denetim_raporu: DenetimMaddesi[];
  belge_acabilir: boolean;
  karar_verebilir: boolean;
  /** Staj bürosunun SGK listesini en geç istediği gün */
  sgk_son_gun: string;
  /** Geç başvuruya başkanın tanıdığı istisna (öğrenci görmez) */
  gec_istisna: { zaman: string; not: string | null; veren: string | null } | null;
  istisna_taninabilir: boolean;
  incelemeye_alinabilir: boolean;
  inceleme_kilidi: { zaman: string; kim: string | null } | null;
  talep_karari_verebilir: boolean;
  obs_isaretlenebilir: boolean;
  obs: { zaman: string; kim: string | null } | null;
  bildirimler: GidenBildirim[];
  /** Sicil fişi: yalnızca komisyona gelir; öğrenci göremez */
  sicil_fisi: SicilFisi | null;
  staj_sonucu: StajSonu["sonuc"];
  sonuc_verilebilir: boolean;
  defter_duzeltme_istenebilir: boolean;
  staj_gunu: number | null;
};

export type SicilFisi = {
  belge: StajSonuBelgesi | null;
  islem_acik: boolean;
  okunabildi: boolean | null;
  alanlar: { alan: string; etiket: string; deger: string | null }[];
  isaretler: { alan: string; etiket: string; deger: string | null }[];
  puan: { notlar: Record<string, string>; ortalama: number | null; sinir: number; geciyor: boolean | null } | null;
};

/** Öğrenciye bu başvuru için giden mesaj (yeniden eskiye) */
export type GidenBildirim = {
  id: number;
  tur: string;
  tur_metni: string;
  kanal: "eposta" | "telegram";
  kanal_metni: string;
  durum: "bekliyor" | "gonderildi" | "hata";
  durum_metni: string;
  konu: string;
  metin: string;
  gun: string;
  olusturma: string;
  gonderim: string | null;
  hatirlatma: number | null;
  yedek: string | null;
};

export type DenetimMaddesi = {
  no: number;
  baslik: string;
  yontem: string;
  karar: "doğru" | "yanlış" | "hocaya kaldı" | "değerlendirilemedi";
  gerekce: string;
  kontroller: number[];
};

export type Karar = "onayla" | "duzeltme" | "reddet";

export function hocaBasvurulari(suzgec: { sekme: string; ogrenci: string; donem_id: string }) {
  const p = new URLSearchParams({ sekme: suzgec.sekme });
  if (suzgec.ogrenci.trim()) p.set("ogrenci", suzgec.ogrenci.trim());
  if (suzgec.donem_id) p.set("donem_id", suzgec.donem_id);
  return al<HocaListesi>(`/api/hoca/basvurular?${p}`);
}

export const basvuruIncele = (id: number) => al<Inceleme>(`/api/hoca/basvurular/${id}`);

export const kararVer = (id: number, karar: Karar, gerekce: string | null) =>
  istek<Inceleme>(`/api/hoca/basvurular/${id}/karar`, { karar, gerekce });

export const gecIstisnaTani = (id: number, not: string | null) =>
  istek<Inceleme>(`/api/hoca/basvurular/${id}/gec-istisna`, { not });

export const incelemeyeAl = (id: number) => istek<Inceleme>(`/api/hoca/basvurular/${id}/incelemeye-al`, {});

export const talepKarari = (talepId: number, karar: "kabul" | "ret", not: string | null) =>
  istek<Inceleme>(`/api/hoca/talepler/${talepId}/karar`, { karar, not });

export const obsIsaretle = (id: number) => istek<Inceleme>(`/api/hoca/basvurular/${id}/obs`, {});
export const zarfIsaretle = (id: number, gun: string | null) =>
  istek<Inceleme>(`/api/hoca/basvurular/${id}/zarf`, { gun }, "PUT");
export const defterDuzeltmeIste = (id: number, gerekce: string) =>
  istek<Inceleme>(`/api/hoca/basvurular/${id}/defter-duzeltme`, { gerekce });
export const stajSonucuVer = (id: number, sonuc: "basarili" | "basarisiz", kabulGun: number | null, not: string) =>
  istek<Inceleme>(`/api/hoca/basvurular/${id}/staj-sonucu`, { sonuc, kabul_gun: kabulGun, not: not || null });
export async function sicilYukle(id: number, dosya: File): Promise<Inceleme> {
  if ((await yontem()) === "blob") return blobaYukle<Inceleme>({ hedef: "sicil", basvuru_id: id }, dosya);
  const form = new FormData();
  form.append("dosya", dosya);
  const yanit = await fetch(`/api/hoca/basvurular/${id}/sicil-fisi`, { method: "POST", body: form, credentials: "include" });
  const veri = await yanit.json().catch(() => null);
  if (!yanit.ok) throw hataUret(`/api/hoca/basvurular/${id}/sicil-fisi`, yanit.status, veri);
  return veri as Inceleme;
}

export const denetimRaporuAdresi = (donemId?: number) =>
  `/api/hoca/denetim-raporu.xlsx${donemId ? `?donem_id=${donemId}` : ""}`;

/** Dosyayı indirir (Excel, PDF). Hata olursa sunucunun mesajıyla ApiHatasi fırlatır. */
export async function dosyaIndir(yol: string, varsayilanAd: string): Promise<void> {
  let cevap: Response;
  try {
    cevap = await fetch(yol, { credentials: "same-origin" });
  } catch {
    throw new ApiHatasi(0, BAGLANTI_YOK);
  }
  if (!cevap.ok) {
    const veri = await cevap.json().catch(() => ({}));
    const detay = veri?.detail;
    const mesaj = typeof detay === "string" ? detay : detay?.mesaj;
    if (cevap.status === 401) window.dispatchEvent(new Event(OTURUM_BITTI));
    throw new ApiHatasi(cevap.status, mesaj ?? DURUM_MESAJI[cevap.status] ?? "Dosya indirilemedi.");
  }
  const ad = /filename="([^"]+)"/.exec(cevap.headers.get("Content-Disposition") ?? "")?.[1] ?? varsayilanAd;
  const adres = URL.createObjectURL(await cevap.blob());
  const baglanti = document.createElement("a");
  baglanti.href = adres;
  baglanti.download = ad;
  document.body.appendChild(baglanti);
  baglanti.click();
  baglanti.remove();
  setTimeout(() => URL.revokeObjectURL(adres), 1000);
}

// --- toplu işlem (taslak 7) ---

export type TopluSatir = {
  id: number;
  ogrenci: { ad_soyad: string | null; ogrenci_no: string | null };
  durum: string;
  durum_metni: string;
  baslangic: string;
  bitis: string;
  /** Staj bürosunun SGK listesini en geç istediği gün */
  sgk_son_gun: string;
  /** Komisyonun "ıslak imzalı EK-1 teslim alındı" işareti */
  islak_ek1: { zaman: string; kim: string | null } | null;
  islak_isaretlenebilir: boolean;
  sgk: { kim: string; rol: string; zaman: string } | null;
  sgk_isaretlenebilir: boolean;
};

export type TopluDurum = {
  donem: { id: number; yil: number; staj_turu: string; kapanis: string | null };
  donemler: { id: number; yil: number; staj_turu: string }[];
  rol: string;
  basvurular: TopluSatir[];
  excel_sayisi: number;
};

const donemSorgusu = (donemId?: number) => (donemId ? `?donem_id=${donemId}` : "");

export const topluDurum = (donemId?: number) => al<TopluDurum>(`/api/hoca/toplu${donemSorgusu(donemId)}`);
export const ek3ExcelAdresi = (donemId?: number) => `/api/hoca/toplu/ek3.xlsx${donemSorgusu(donemId)}`;

export const islakEk1Isaretle = (basvuruId: number, teslim: boolean) =>
  istek<{ islak_ek1: TopluSatir["islak_ek1"] }>(`/api/hoca/toplu/basvurular/${basvuruId}/islak-ek1`, { teslim });

export const sgkIsaretle = (basvuruId: number) =>
  istek<{ durum: string; durum_metni: string; sgk: TopluSatir["sgk"] }>(`/api/hoca/toplu/basvurular/${basvuruId}/sgk`);

// --- yönetim paneli (taslak 8) ---

export type PanelMaddesi = {
  no: number;
  belge: string;
  aciklama: string;
  karar_veren: string;
  sorun_olursa: string;
  sabit: boolean;
  acik: boolean;
  eklenen: boolean;
  sartla_durdu: string | null;
};

export type FormSurumu = {
  form: string;
  dokuman_no?: string;
  revizyon_no?: string;
  revizyon_tarihi?: string | null;
  ilk_yayin_tarihi?: string | null;
  sayfa_no?: string;
  gecerli_surumler?: { revizyon_no: string; revizyon_tarihi: string | null }[];
};

export type PanelGecmisi = {
  id: number;
  tur: string;
  anahtar: string;
  etiket: string;
  eski: string;
  yeni: string;
  etkilenen: number;
  geri_alma: boolean;
  kim: string | null;
  zaman: string;
};

export type Panel = {
  donem: { id: number; yil: number; staj_turu: string; acilis: string | null; kapanis: string | null; akademik_yil: string };
  donemler: { id: number; yil: number; staj_turu: string }[];
  oneri: { butunleme_son_gun: string | null; en_erken?: string; acilis?: string; kapanis?: string; metin: string };
  sartlar: { ad: string; etiket: string; aciklama: string; acik: boolean; durdurdugu: number[] }[];
  sayilar: { ad: string; etiket: string; birim: string; en_kucuk: number; deger: number | null; bos_kalabilir: boolean }[];
  maddeler: PanelMaddesi[];
  kapatilabilir: number;
  takvim: { olay: string; etiket: string; baslangic: string; bitis: string }[];
  takvim_olaylari: { olay: string; etiket: string }[];
  formlar: FormSurumu[];
  gecmis: PanelGecmisi[];
};

export type PanelDegisikligi = { tur: string; anahtar: string; deger: unknown };

export type Onizleme = {
  etkilenen: number;
  donemdeki: number;
  eksige_donen: number;
  ilerleyen: number;
  diger: number;
  metin: string;
  etiket: string;
  eski: string;
  yeni: string;
  degisiklik_yok: boolean;
};

export const panelGetir = (donemId?: number) => al<Panel>(`/api/yonetim/panel${donemSorgusu(donemId)}`);
export const panelOnizle = (donemId: number, d: PanelDegisikligi) =>
  istek<Onizleme>("/api/yonetim/onizle", { donem_id: donemId, ...d });
export const panelKaydet = (donemId: number, d: PanelDegisikligi) =>
  istek<{ gecmis_id: number; etkilenen: number }>("/api/yonetim/kaydet", { donem_id: donemId, ...d });
export const maddeEkle = (donemId: number, belge: string, aciklama: string) =>
  istek<{ gecmis_id: number; no: number }>("/api/yonetim/maddeler", { donem_id: donemId, belge, aciklama });
export const geriAlOnizle = (gecmisId: number) => istek<Onizleme>(`/api/yonetim/gecmis/${gecmisId}/geri-al/onizle`);
export const geriAl = (gecmisId: number) =>
  istek<{ gecmis_id: number; etkilenen: number }>(`/api/yonetim/gecmis/${gecmisId}/geri-al`);

// --- portal ve chatbot ---

export type Duyuru = {
  id: number;
  baslik: string;
  metin: string;
  acik: boolean;
  olusturma: string;
  guncelleme: string | null;
  kapanis: string | null;
};

export type PortalFormu = {
  tur: string;
  ad: string;
  aciklama: string;
  adres: string;
  dokuman_no: string | null;
  revizyon_no: string | null;
  revizyon_tarihi: string | null;
};

export type Portal = {
  duyurular: Duyuru[];
  donem: { yil: number; acilis: string | null; kapanis: string | null; acik: boolean; acilmadi: boolean; en_erken_baslangic: string | null } | null;
  formlar: PortalFormu[];
  /** Staj süreci sayfasındaki sayılar (dönemin ayarları) */
  sayilar: Partial<Record<string, number>>;
  /** Panelde açılıp kapanan şartlar: ek2, staj_defteri, vlog, banka_dekontu, sicil_fisi */
  sartlar: Record<string, boolean>;
};

export const portalGetir = () => al<Portal>("/api/portal");

export type SoruKaynagi = { kaynak: string; kaynak_adi: string; bolum: string };

export type SoruDurumu = "onayli" | "yz_cevabi" | "komisyonda" | "komisyon_cevapladi" | "alakasiz";

export type Soru = {
  id: number;
  soru: string;
  durum: SoruDurumu;
  durum_metni: string;
  cevap: string | null;
  cevaplayan: "yapay_zeka" | "komisyon" | null;
  /** Yapay zekâ notu, "komisyona iletildi" ya da "yalnızca staj soruları" */
  mesaj: string | null;
  /** Öğrenci "Komisyona ilet" diyebilir mi */
  iletilebilir: boolean;
  iletildi: boolean;
  kaynaklar: SoruKaynagi[];
  olusturma: string;
  cevap_zamani: string | null;
};

export type SoruCevabi = Soru & { girisli: boolean };

export const soruSor = (soru: string) => istek<SoruCevabi>("/api/sohbet/sor", { soru });
export const sorularim = () => al<Soru[]>("/api/sohbet/sorularim");
export const komisyonaIlet = (id: number) => istek<Soru>(`/api/sohbet/sorular/${id}/ilet`);

export type OnayliSoru = { id: number; soru: string; cevap: string; tarih: string | null };
export const sikSorulanlar = (ara = "") =>
  al<OnayliSoru[]>(`/api/sohbet/sss${ara ? `?ara=${encodeURIComponent(ara)}` : ""}`);

export type HocaSorusu = Soru & {
  soran: string | null;
  neden: string | null;
  neden_metni: string | null;
  yz_cevabi: string | null;
  bakilan_bolumler: { kaynak_adi: string; bolum: string }[];
  komisyon_cevabi: string | null;
  listede: boolean;
  ice_aktarildi: boolean;
};

export type SoruSekmesi = "bekleyen" | "cevaplanan" | "alakasiz" | "hepsi";

export const hocaSorulari = (durum: SoruSekmesi) =>
  al<{ sorular: HocaSorusu[]; bekleyen: number; sayilar: Record<SoruSekmesi, number> }>(`/api/hoca/sorular?durum=${durum}`);
export const soruCevapla = (id: number, cevap: string) => istek<HocaSorusu>(`/api/hoca/sorular/${id}/cevap`, { cevap });
export const soruAlakasiz = (id: number) => istek<HocaSorusu>(`/api/hoca/sorular/${id}/alakasiz`);
export const soruListedenKaldir = (id: number) => istek<HocaSorusu>(`/api/hoca/sorular/${id}/kaldir`);
export const SORU_SABLONU = "/api/hoca/sorular/sablon.csv";

export type IceAktarmaSonucu = { eklenen: number; atlanan: number; notlar: string[] };
export function soruCevapIceAktar(dosya: File) {
  const form = new FormData();
  form.append("dosya", dosya);
  return istek<IceAktarmaSonucu>("/api/hoca/sorular/ice-aktar", form);
}

export type KaynakBelgesi = { id: number; ad: string; boyut: number; karakter: number; parca: number; olusturma: string };
export const kaynakBelgeleri = () => al<KaynakBelgesi[]>("/api/hoca/kaynaklar");
export async function kaynakBelgeYukle(dosya: File, ad: string) {
  if ((await yontem()) === "blob") return blobaYukle<KaynakBelgesi>({ hedef: "kaynak" }, dosya, undefined, ad);
  const form = new FormData();
  form.append("dosya", dosya);
  form.append("ad", ad);
  return istek<KaynakBelgesi>("/api/hoca/kaynaklar", form);
}
export const kaynakBelgeSil = (id: number) => istek<{ silindi: number }>(`/api/hoca/kaynaklar/${id}`, undefined, "DELETE");

export const duyurulariGetir = () => al<Duyuru[]>("/api/yonetim/duyurular");
export const duyuruEkle = (baslik: string, metin: string) => istek<Duyuru>("/api/yonetim/duyurular", { baslik, metin });
export const duyuruDuzenle = (id: number, baslik: string, metin: string) =>
  istek<Duyuru>(`/api/yonetim/duyurular/${id}`, { baslik, metin }, "PUT");
export const duyuruKapat = (id: number) => istek<Duyuru>(`/api/yonetim/duyurular/${id}/kapat`);
