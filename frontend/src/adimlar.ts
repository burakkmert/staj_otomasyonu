// Öğrencinin yedi adımı: hangi adım bitti, hangisi şimdi, hangileri sırada. Yalnızca sunucudan gelen
// başvuru verisini adlandırır; kural ya da karar burada değildir.
import type { Basvuru } from "./api";
import type { Adim, AdimDurumu } from "./bilesenler/AdimCubugu";
import { belgeHali, OGRENCIDE } from "./durum";
import { ADRESLER } from "./yonlendirme";

export const ADIM_ADLARI = [
  "Staj bilgileri",
  "Formları indir",
  "İmzalı formları yükle",
  "EK-3'ü onayla",
  "Gönder",
  "Komisyonda",
  "Staj ve teslim",
] as const;

const STAJ_SURUYOR = new Set(["onaylandi", "buroda", "stajda", "belgeler_bekleniyor", "degerlendirmede"]);

/** Her adımın bitip bitmediği; ilk bitmeyen adım "şimdi"dir. */
function bitenler(b: Basvuru): boolean[] {
  const formlarKayitli = b.formlar.length > 0 && b.formlar.every((f) => f.kaydedildi && !f.hatali);
  const formlarIndirildi = b.formlar.length > 0 && b.formlar.every((f) => f.indirildi && !f.yeniden_indirilmeli);
  const yuklendi = belgeHali(b, "EK-1").tur === "tamam" && ["tamam", "gerekmiyor"].includes(belgeHali(b, "EK-2").tur);
  const gitti = !OGRENCIDE.has(b.durum);
  const onaylandi = STAJ_SURUYOR.has(b.durum) || b.durum === "tamamlandi";
  return [
    gitti || formlarKayitli,
    gitti || formlarIndirildi,
    gitti || yuklendi,
    gitti || (yuklendi && (!!b.onay || !b.onay_gerekli)),
    gitti,
    onaylandi,
    b.durum === "tamamlandi",
  ];
}

const ADRES = [ADRESLER.formlar, ADRESLER.formlar, ADRESLER.belgeler, ADRESLER.ek3, ADRESLER.ek3, ADRESLER.sonuc, ADRESLER.sonuc];

export function ogrenciAdimlari(b: Basvuru | null): Adim[] {
  if (!b) {
    return ADIM_ADLARI.map((ad, i) => ({ ad, durum: i === 0 ? "simdi" : "sonra", adres: i === 0 ? ADRESLER.gunler : undefined }));
  }
  const biten = bitenler(b);
  // Bir önceki adım bitmeden sonraki "bitti" sayılmaz (ör. form yeniden indirilecekse yükleme de beklemede).
  let simdi = biten.findIndex((x) => !x);
  if (simdi === -1) simdi = ADIM_ADLARI.length;
  return ADIM_ADLARI.map((ad, i) => {
    let durum: AdimDurumu = i < simdi ? "bitti" : i === simdi ? "simdi" : "sonra";
    if (i === simdi && (b.durum === "reddedildi" || b.durum === "iptal")) durum = "hata";
    if (i === simdi && b.durum === "duzeltme_istendi") durum = "hata";
    return { ad, durum, adres: ADRES[i] };
  });
}

/** Şu anki adımın sırası (1'den başlar) */
export function suankiAdim(b: Basvuru | null): number {
  const i = ogrenciAdimlari(b).findIndex((a) => a.durum === "simdi" || a.durum === "hata");
  return i === -1 ? ADIM_ADLARI.length : i + 1;
}
