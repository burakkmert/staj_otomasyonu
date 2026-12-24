// Sayfalarda görünen kurum bilgileri. İletişim bilgileri gerçektir; kullanılmasına komisyon başkanı
// izin verdi. Oda numarası bilinmediği için yazılmadı.

/** Staj komisyonu üyeleri ve ilk başvurulacak kanal. */
export const KOMISYON = {
  uyeler: ["Hüseyin Güneş", "Hüseyin Ezirmik"],
  not: "Staj sorularınız için Microsoft Teams üzerinden yazabilirsiniz.",
};

/** Hangi işte hangi adrese yazılacağı. */
export const ILETISIM_EPOSTALARI: { amac: string; aciklama: string; adres: string }[] = [
  {
    amac: "Staj soruları",
    aciklama: "Microsoft Teams üzerinden yanıt alamazsanız bu adrese yazabilirsiniz.",
    adres: "huseyingunes@gmail.com",
  },
  {
    amac: "Bölüm",
    aciklama: "Bilgisayar Mühendisliği Bölümü'nün genel yazışmaları için.",
    adres: "ceng@balikesir.edu.tr",
  },
  {
    amac: "SGK ve sigorta işlemleri",
    aciklama: "Staj sigortası (SGK girişi) ile ilgili işlemler için Mühendislik Fakültesi staj birimi.",
    adres: "mfstaj@balikesir.edu.tr",
  },
];

export const TELEFON = { gorunen: "0266 612 14 00", arama: "+902666121400" };

export const ADRES = "Balıkesir Üniversitesi Mühendislik Fakültesi, Çağış Yerleşkesi 10145, Balıkesir";

/** Giriş ekranındaki e-posta kutusunun örnek yazısı. */
export const ORNEK_EPOSTA = {
  ogrenci: "ogrenci.no@ogr.balikesir.edu.tr",
  ogretmen: "ad.soyad@balikesir.edu.tr ya da kişisel adresiniz",
};
