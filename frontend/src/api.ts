// Arka uçla konuşan küçük yardımcılar. Çerez tarayıcı tarafından otomatik gönderilir;
// JWT'yi JavaScript hiç görmez (httpOnly).

export type Kullanici = {
  eposta: string;
  ad_soyad: string | null;
  ogrenci_no: string | null;
  telefon: string | null;
  rol: string;
  profil_eksik: boolean;
};

export type Profil = { ad_soyad: string; ogrenci_no: string; telefon: string };

async function istek<T>(yol: string, govde?: unknown, yontem = "POST"): Promise<T> {
  const cevap = await fetch(yol, {
    method: yontem,
    headers: { "Content-Type": "application/json" },
    body: govde === undefined ? undefined : JSON.stringify(govde),
    credentials: "same-origin",
  });
  const veri = await cevap.json().catch(() => ({}));
  if (!cevap.ok) {
    throw new Error(typeof veri.detail === "string" ? veri.detail : "Bir hata oluştu.");
  }
  return veri as T;
}

export const kodIste = (eposta: string) =>
  istek<{ mesaj: string }>("/api/giris/kod-iste", { eposta });

export const kodGir = (eposta: string, kod: string) =>
  istek<{ ad_soyad: string; rol: string }>("/api/giris/kod-gir", { eposta, kod });

export const cikis = () => istek("/api/giris/cikis");

export const ben = () => istek<Kullanici>("/api/ben", undefined, "GET");

export const profilDoldur = (profil: Profil) => istek<Kullanici>("/api/ben/profil", profil, "PUT");

export const telefonDegistir = (telefon: string) =>
  istek<Kullanici>("/api/ben/telefon", { telefon }, "PUT");
