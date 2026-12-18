// Başvurunun ekranda nasıl görüneceğini sunucunun verisinden çıkarır. Karar burada verilmez:
// gönderilebilirlik, engeller ve kontrol sonuçları sunucudan gelir; burada yalnızca adlandırılır.
import type { Basvuru, Kontrol } from "./api";

export type Renk = "tamam" | "hata" | "uyari" | "bilgi" | "sade";
export type BelgeTuru = "EK-1" | "EK-2";

/**
 * Bir belgenin hali. Üç sorun birbirinden ayrı tutulur:
 * - okunamadi: belge okunamadı, yeni dosya gerekir
 * - bekliyor: okuma servisine ulaşılamadı, öğrenci bir şey yapmaz, kendiliğinden denenir
 * - hatali: belge okundu ama bir ya da birkaç alan kurala uymuyor
 */
export type BelgeHali = {
  tur: "gerekmiyor" | "yok" | "okunuyor" | "bekliyor" | "okunamadi" | "hatali" | "tamam";
  rozet: string;
  renk: Renk;
  aciklama: string;
};

export const BELGE_ADI: Record<BelgeTuru, string> = { "EK-1": "EK-1 kabul formu", "EK-2": "EK-2 ücret formu" };

export const ENGELLEYEN = new Set(["ogrenci_duzeltmeli", "durur"]);

export const OGRENCIDE = new Set(["taslak", "eksik_var", "onay_bekliyor", "duzeltme_istendi"]);

/** Bu belgeye ait kontrol: alanlarından biri bu belgede ya da yalnızca bu belge için yazılmış. */
export function belgeninMi(k: Kontrol, tur: BelgeTuru): boolean {
  if (k.alanlar.length) return k.alanlar.some((a) => a.belge === tur);
  const diger = tur === "EK-1" ? "EK-2" : "EK-1";
  return k.belge.includes(tur) && !k.belge.includes(diger);
}

/** Belgede düzeltilecek sorunlar: yeni belgeyle ya da "yanlış okunmuş" diyerek giderilir. */
export function belgeSorunlari(b: Basvuru, tur: BelgeTuru): Kontrol[] {
  return b.kontroller.filter((k) => k.sonuc === "ogrenci_duzeltmeli" && belgeninMi(k, tur));
}

/** Belgeyle düzeltilemeyen engeller: sabit kurallar ("durur"; ör. dönem kapalı, izin bekleniyor)
 *  ve hiçbir belgeye bağlanamayan maddeler. */
export function genelSorunlar(b: Basvuru): Kontrol[] {
  return b.kontroller.filter((k) => k.sonuc === "durur"
    || (k.sonuc === "ogrenci_duzeltmeli" && !belgeninMi(k, "EK-1") && !belgeninMi(k, "EK-2")));
}

export function belgeHali(b: Basvuru, tur: BelgeTuru): BelgeHali {
  const belge = b.belgeler[tur];
  if (tur === "EK-2" && !belge && !b.ek2_gerekli) {
    const ek1 = b.belgeler["EK-1"];
    const ek1Okundu = ek1?.okuma_durumu === "okundu" && ek1.okunabildi;
    return {
      tur: "gerekmiyor",
      rozet: ek1Okundu ? "Gerekmiyor" : "EK-1 bekleniyor",
      renk: "sade",
      aciklama: ek1Okundu
        ? "EK-1'de ücret almadığın yazıyor, bu form gerekmiyor."
        : "EK-1 okununca gerekip gerekmediği belli olur. Ücret alıyorsan gerekir.",
    };
  }
  if (!belge) {
    return {
      tur: "yok", rozet: "Yüklenmedi", renk: "uyari",
      aciklama: tur === "EK-2" ? "EK-1'de ücret aldığın yazdığı için gerekiyor." : "İşyerine imzalatıp yükle.",
    };
  }
  switch (belge.okuma_durumu) {
    case "sirada":
    case "okunuyor":
      return { tur: "okunuyor", rozet: "Okunuyor", renk: "bilgi", aciklama: "Belgen okunuyor, birkaç saniye sürebilir." };
    case "okuma_bekliyor":
      return {
        tur: "bekliyor", rozet: "Okuma bekliyor", renk: "bilgi",
        aciklama: "Okuma servisine şu an ulaşılamadı. Belgen saklandı ve kendiliğinden yeniden okunacak; bir şey yapmana gerek yok.",
      };
    case "hata":
      return { tur: "okunamadi", rozet: "Belge okunamadı", renk: "hata", aciklama: "Belge okunamadı. Yeni bir dosya yüklemen gerekiyor." };
  }
  if (belge.okunabildi === false) {
    return { tur: "okunamadi", rozet: "Belge okunamadı", renk: "hata", aciklama: "Belge okunamadı. Daha net bir dosya yüklemen gerekiyor." };
  }
  const sorunlar = belgeSorunlari(b, tur);
  if (sorunlar.length) {
    return { tur: "hatali", rozet: "Düzeltme gerekiyor", renk: "hata", aciklama: `${sorunlar.length} sorun var` };
  }
  return { tur: "tamam", rozet: "Tamam", renk: "tamam", aciklama: "Okundu, sorun yok." };
}

/** Belgelerden biri hâlâ okunuyorsa ekran kendini yeniler. */
export function okumaSuruyor(b: Basvuru): boolean {
  return Object.values(b.belgeler).some((x) => x && (x.okuma_durumu === "sirada" || x.okuma_durumu === "okunuyor" || x.okuma_durumu === "okuma_bekliyor"));
}

export const bekleyenIzin = (b: Basvuru) => b.izinler.find((i) => i.tur === "farkli_gun" && i.durum === "bekliyor");
export const reddedilenIzin = (b: Basvuru) =>
  b.izinler.find((i) => i.tur === "farkli_gun" && i.durum === "reddedildi" && i.istenen_gun === b.baslangic);

/** Geç başvuru (özel izin) isteği: bekleyen ve reddedilen. */
export const bekleyenGecIzin = (b: Basvuru) => b.izinler.find((i) => i.tur === "gec_basvuru" && i.durum === "bekliyor");
export const reddedilenGecIzin = (b: Basvuru) =>
  !b.izinler.some((i) => i.tur === "gec_basvuru" && i.durum !== "reddedildi" && i.durum !== "iptal")
    ? b.izinler.find((i) => i.tur === "gec_basvuru" && i.durum === "reddedildi")
    : undefined;
