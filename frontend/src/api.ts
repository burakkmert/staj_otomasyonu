// Arka uçla konuşan küçük yardımcılar. Çerez tarayıcı tarafından otomatik gönderilir;
// JWT'yi JavaScript hiç görmez (httpOnly).

export type Kullanici = {
  eposta: string;
  ad_soyad: string | null;
  ogrenci_no: string | null;
  telefon: string | null;
  rol: string;
  /** Menüde görünen rol: Öğrenci, Komisyon başkanı, Danışman, Staj bürosu */
  rol_metni: string;
  profil_eksik: boolean;
};

export const HOCA_ROLLERI = ["baskan", "danisman", "buro"];

export type Profil = { ad_soyad: string; ogrenci_no: string; telefon: string };

export type OkumaDurumu = "sirada" | "okunuyor" | "okundu" | "okuma_bekliyor" | "hata";

export type Alan = { etiket: string; deger: string | null; okunan: string | null; durum: string; duzeltildi: boolean; gizli?: boolean };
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

export type Izin = { tur: string; istenen_gun: string | null; durum: string; aciklama: string | null; cevap_notu: string | null };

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
};

export type Basvuru = BasvuruOzeti & {
  belgeler: Record<"EK-1" | "EK-2", BelgeBilgisi | null>;
  ek2_gerekli: boolean;
  kontroller: Kontrol[];
  izinler: Izin[];
  onay: { zaman: string } | null;
  onay_gerekli: boolean;
  gonderilebilir: boolean;
  engeller: string[];
  hocaya_isaretli: boolean;
  duzeltilen_bilgiler: { belge: string; alan: string; okunan: string | null; duzeltilen: string | null }[];
  gec_basvuru_izni_istenebilir: boolean;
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
  bugun: string;
};

export type TakvimGunu = { tarih: string; sayilir: boolean; sira: number | null; tatil: string | null };
export type StajGunleri = {
  baslangic: string;
  bitis: string;
  cumartesi: boolean;
  izin_gerekli: boolean;
  gunler: TakvimGunu[];
};

export type GunSecimi = { kacinci_staj: number; baslangic: string; cumartesi: boolean; izin_nedeni?: string | null };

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
  403: "Bu sayfaya erişim yetkin yok.",
  404: "Aradığın kayıt bulunamadı.",
  413: "Dosya çok büyük.",
  415: "Bu dosya türü yüklenemez. PDF, JPG ya da PNG yükle.",
};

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
    throw new ApiHatasi(0, "Sunucuya ulaşılamadı. İnternet bağlantını kontrol edip yeniden dene.");
  }
  const veri = await cevap.json().catch(() => ({}));
  if (!cevap.ok) {
    const detay = veri?.detail;
    let mesaj: string | undefined;
    let ayrinti: Record<string, unknown> = {};
    if (typeof detay === "string") mesaj = detay;
    else if (detay && typeof detay === "object" && !Array.isArray(detay)) {
      ayrinti = detay;
      if (typeof detay.mesaj === "string") mesaj = detay.mesaj;
    } else if (cevap.status === 422) mesaj = "Girdiğin bilgilerden biri geçersiz. Kontrol edip yeniden dene.";
    // Açılıştaki /api/ben 401 alırsa kullanıcı zaten giriş yapmamıştır; "oturum bitti" denmez.
    if (cevap.status === 401 && !yol.startsWith("/api/giris") && yol !== "/api/ben") {
      window.dispatchEvent(new Event(OTURUM_BITTI));
      mesaj = "Oturumun sona erdi. Yeniden giriş yap.";
    }
    if (cevap.status >= 500) mesaj = "Sunucuda bir sorun çıktı. Biraz sonra yeniden dene.";
    throw new ApiHatasi(cevap.status, mesaj ?? DURUM_MESAJI[cevap.status] ?? "Bir hata oluştu.", ayrinti);
  }
  return veri as T;
}

const al = <T,>(yol: string) => istek<T>(yol, undefined, "GET");

// --- giriş ve profil ---

export const kodIste = (eposta: string) => istek<{ mesaj: string }>("/api/giris/kod-iste", { eposta });

export const kodGir = (eposta: string, kod: string) =>
  istek<{ ad_soyad: string; rol: string }>("/api/giris/kod-gir", { eposta, kod });

export const cikis = () => istek("/api/giris/cikis");

export const ben = () => al<Kullanici>("/api/ben");

export const profilDoldur = (profil: Profil) => istek<Kullanici>("/api/ben/profil", profil, "PUT");

export const telefonDegistir = (telefon: string) => istek<Kullanici>("/api/ben/telefon", { telefon }, "PUT");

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

export function belgeYukle(id: number, tur: string, dosya: File) {
  const form = new FormData();
  form.append("dosya", dosya);
  return istek<{ belge: BelgeBilgisi; basvuru_durumu: string }>(`/api/basvurular/${id}/belgeler/${tur}`, form);
}

export const duzeltmeYap = (id: number, belge: string, alan: string, deger: string | null) =>
  istek<Basvuru>(`/api/basvurular/${id}/duzeltme`, { belge, alan, deger }, "PUT");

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
  ogrenci_bilgileri: Ek3Hucresi[];
  isletme_bilgileri: Ek3Hucresi[];
  sari_alanlar: string[];
  tamam: boolean;
  onay: { zaman: string } | null;
};

export const ek3Getir = (id: number) => al<Ek3>(`/api/basvurular/${id}/ek3`);
export const onayVer = (id: number) => istek<Basvuru>(`/api/basvurular/${id}/onay`);
export const gonder = (id: number) => istek<Basvuru>(`/api/basvurular/${id}/gonder`);

export const gecBasvuruIzniIste = (id: number, aciklama: string) =>
  istek<Basvuru>(`/api/basvurular/${id}/gec-basvuru-izni`, { aciklama });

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
  ogrenci: { ad_soyad: string | null; ogrenci_no: string | null };
  donem: { id: number; yil: number; staj_turu: string };
  kacinci_staj: number;
  baslangic: string;
  bitis: string;
  cumartesi: boolean;
  isyeri: string | null;
  durum: string;
  durum_metni: string;
  gonderim_zamani: string | null;
  isaretli: boolean;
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

export type HocaIzni = {
  id: number;
  tur: string;
  tur_metni: string;
  durum: string;
  istenen_gun: string | null;
  aciklama: string | null;
  olusturma: string;
  cevap_notu: string | null;
  cevap_zamani: string | null;
  cevaplayan: string | null;
  ogrenci: { ad_soyad: string | null; ogrenci_no: string | null };
  basvuru: { id: number; baslangic: string; bitis: string; durum_metni: string } | null;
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

export type Inceleme = Omit<Basvuru, "belgeler" | "izinler"> & {
  belgeler: Record<"EK-1" | "EK-2", (BelgeBilgisi & { mime_turu: string }) | null>;
  ogrenci: { ad_soyad: string | null; ogrenci_no: string | null; eposta: string; telefon: string | null };
  donem: { id: number; yil: number; staj_turu: string };
  ek3: Omit<Ek3, "onay">;
  gecmis: GecmisKaydi[];
  belge_acabilir: boolean;
  karar_verebilir: boolean;
  izinler: HocaIzni[];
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

export const hocaIzinleri = (durum = "bekliyor") => al<HocaIzni[]>(`/api/hoca/izinler?durum=${durum}`);

export const izinCevapla = (id: number, karar: "onayla" | "reddet", not: string | null) =>
  istek<HocaIzni>(`/api/hoca/izinler/${id}/cevap`, { karar, not });
