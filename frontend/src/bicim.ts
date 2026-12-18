// Tarih ve saatleri Türkçe yazan yardımcılar. Sunucudan gelen "2027-07-12" biçimi yerel gün olarak okunur.

const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const GUNLER = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
export const KISA_GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];

export function gunOku(iso: string): Date {
  const [y, a, g] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, a - 1, g);
}

/** 12 Temmuz */
export const gunAy = (iso: string) => {
  const t = gunOku(iso);
  return `${t.getDate()} ${AYLAR[t.getMonth()]}`;
};

/** 12 Temmuz Pazartesi */
export const gunAyHafta = (iso: string) => `${gunAy(iso)} ${GUNLER[gunOku(iso).getDay()]}`;

/** 12 Temmuz 2027 */
export const tamTarih = (iso: string) => `${gunAy(iso)} ${gunOku(iso).getFullYear()}`;

/** 4 Ekim 2027 Pazartesi */
export const tamTarihGun = (iso: string) => `${tamTarih(iso)} ${GUNLER[gunOku(iso).getDay()]}`;

/** 12 Tem */
export const kisaGunAy = (iso: string) => {
  const t = gunOku(iso);
  return { gun: t.getDate(), ay: AYLAR[t.getMonth()].slice(0, 3) };
};

/** 2 Haziran 14.20 (zaman damgası, yerel saat) */
export function gunSaat(zaman: string): string {
  const t = new Date(zaman);
  const dk = String(t.getMinutes()).padStart(2, "0");
  return `${t.getDate()} ${AYLAR[t.getMonth()]} ${t.getHours()}.${dk}`;
}

const TARIH_ALANLARI = new Set(["staj_baslama", "staj_bitis", "dogum_tarihi", "ogrenci_onay_tarihi"]);

/** Okunan değeri öğrencinin anlayacağı biçimde yazar: tarih, Evet/Hayır, Var/Yok. */
export function okunur(alan: string, deger: string): string {
  if (TARIH_ALANLARI.has(alan) && /^\d{4}-\d{2}-\d{2}$/.test(deger)) return tamTarih(deger);
  // Formda yazdığı gibi okunan tarih: gün, ay, yıl (03.08.2026, 03/08/2026, 03-08-2026)
  const gay = TARIH_ALANLARI.has(alan) ? /^(\d{1,2})([./-])(\d{1,2})\2(\d{4})$/.exec(deger.trim()) : null;
  if (gay) {
    const iso = `${gay[4]}-${gay[3].padStart(2, "0")}-${gay[1].padStart(2, "0")}`;
    if (!Number.isNaN(gunOku(iso).getTime())) return tamTarih(iso);
  }
  const kucuk = deger.trim().toLocaleLowerCase("tr");
  if (kucuk === "e") return "Evet";
  if (kucuk === "h") return "Hayır";
  if (kucuk === "var") return "Var";
  if (kucuk === "yok") return "Yok";
  return deger;
}
