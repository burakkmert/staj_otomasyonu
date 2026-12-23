// Senaryoların ortak adımları. Bütün hesaplar ve belgeler uydurmadır (ornek_formlar/).
import path from "node:path";
import { expect, type APIRequestContext, type Page } from "@playwright/test";

const ORNEK_FORMLAR = process.env.ORNEK_FORMLAR ?? path.resolve("../ornek_formlar");
// docker-compose.e2e.yml'deki E2E_GIRIS_KODU ile aynı
const GIRIS_KODU = "246810";

export const ornek = (dosya: string) => path.join(ORNEK_FORMLAR, dosya);

/** Sayfa yatay kaydırma gerektirmiyor. */
export async function yatayKaydirmaYok(page: Page) {
  const fazla = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(fazla, "sayfa yatay kaydırma gerektirmemeli").toBeLessThanOrEqual(0);
}

/** Uydurma öğrencinin numarası: ogrenciN@ornek.test -> 2023137090NN (baslangic_verisi.py). */
export const ogrenciNo = (eposta: string) => `2023137090${eposta.match(/^ogrenci(\d+)@/)![1].padStart(2, "0")}`;

/** Giriş ekranından öğrenci numarası ve kodla girer; ana sayfaya gelir. */
export async function girisYap(page: Page, eposta: string) {
  await page.goto("/basvurum");
  await expect(page).toHaveURL(/\/giris/);
  await page.getByLabel("Öğrenci numarası").fill(ogrenciNo(eposta));
  await page.getByRole("button", { name: "Kod gönder" }).click();
  // Kod bekleme ekranı: sakin bilgi kutusu ve geri sayımlı tekrar gönder düğmesi
  await expect(page.getByRole("status").filter({ hasText: "adresine gönderdik" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Kodu tekrar gönder, \d+ saniye sonra açılır/ })).toBeDisabled();
  await expect(page.getByText(/Tekrar gönder \(0:\d\d\)/)).toBeVisible();
  await page.getByLabel("6 haneli kod").fill(GIRIS_KODU);
  await page.getByRole("button", { name: "Giriş yap" }).click();
  await expect(page).toHaveURL(/\/basvurum$/);
}

/** Ana sayfadan yeni başvuru açar: başlangıç günü ve cumartesi seçilip kaydedilir. */
export async function gunleriSec(page: Page, baslangic: string, cumartesi: boolean) {
  await page.getByRole("link", { name: "Yeni başvuru" }).click();
  await expect(page.getByRole("heading", { name: "Staj günlerini seç" })).toBeVisible();
  await page.getByRole("button", { name: baslangic, exact: true }).click();
  await expect(page.getByRole("button", { name: baslangic, exact: true })).toHaveAttribute("aria-pressed", "true");
  if (cumartesi) await page.getByLabel("İşyerim cumartesi de çalışıyor").check();
  await expect(page.getByText("Stajın son günü")).toBeVisible();
  await yatayKaydirmaYok(page);
  await page.getByRole("button", { name: "Günleri kaydet" }).click();
  await expect(page).toHaveURL(/\/basvurum\/belgeler$/);
}

/** Belge kartı (EK-1 kabul formu, EK-2 ücret formu). */
export const kart = (page: Page, ad: string) => page.getByRole("region", { name: ad });

/** Kartın dosya seçme düğmesiyle belge yükler. */
export async function yukle(page: Page, kartAdi: string, dugme: string, dosya: string) {
  await kart(page, kartAdi).getByLabel(dugme).setInputFiles(ornek(dosya));
}

/** EK-3'ü onaylayıp başvuruyu gönderir; sonuç ekranına gelir. */
export async function onaylaVeGonder(page: Page) {
  const kutu = page.getByLabel("EK-3'ü okudum, onayladım");
  await kutu.click();
  await expect(kutu).toBeChecked();
  await expect(kutu).toBeDisabled();
  const gonder = page.getByRole("button", { name: "Başvuruyu gönder" });
  await expect(gonder).toBeEnabled();
  await gonder.click();
  await expect(page).toHaveURL(/\/basvurum\/sonuc$/);
  await expect(page.getByRole("heading", { name: "Başvurun gönderildi" })).toBeVisible();
}

/** Öğretmen sekmesinden girer; hoca hesabı başvuru listesine gelir. */
export async function hocaGirisi(page: Page, eposta: string) {
  await page.goto("/giris");
  await page.getByLabel("Öğretmen", { exact: true }).check();
  await page.getByLabel("Öğretmen e-postası").fill(eposta);
  await page.getByRole("button", { name: "Kod gönder" }).click();
  await page.getByLabel("6 haneli kod").fill(GIRIS_KODU);
  await page.getByRole("button", { name: "Giriş yap" }).click();
  await expect(page).toHaveURL(/\/hoca\/basvurular$/);
}

// --- posta kutusu (docker-compose.e2e.yml'deki mailpit-e2e) -------------------------------

const POSTA_KUTUSU = process.env.POSTA_KUTUSU ?? "http://localhost:8026";
const API = process.env.API ?? "http://localhost:5174";

export type Posta = { alici: string; konu: string; metin: string };

/** Mailpit'in yakaladığı postalar (giriş kodu postaları hariç), eskiden yeniye. */
export async function postalar(request: APIRequestContext, alici: string): Promise<Posta[]> {
  const liste = await (await request.get(`${POSTA_KUTUSU}/api/v1/messages?limit=200`)).json();
  const sonuc: Posta[] = [];
  for (const m of [...liste.messages].reverse()) {
    if (m.Subject === "Staj Portalı giriş kodun" || m.To[0]?.Address !== alici) continue;
    const ayrinti = await (await request.get(`${POSTA_KUTUSU}/api/v1/message/${m.ID}`)).json();
    sonuc.push({ alici, konu: m.Subject, metin: ayrinti.Text });
  }
  return sonuc;
}

/** Bu konulu posta gelene kadar bekler, postayı verir. */
export async function postaBekle(request: APIRequestContext, alici: string, konu: string): Promise<Posta> {
  let bulunan: Posta | undefined;
  await expect.poll(async () => {
    bulunan = (await postalar(request, alici)).find((p) => p.konu === konu);
    return bulunan !== undefined;
  }, { message: `${alici} adresine "${konu}" postası gelmeli` }).toBe(true);
  return bulunan!;
}

/** Geliştirme ucu: sahte Telegram'da öğrenci bota yazar ya da botu engeller. Bu sohbete giden mesajları verir. */
export async function telegramaYaz(
  request: APIRequestContext, chat_id: number, istek: { metin?: string; engelle?: boolean },
): Promise<string[]> {
  const cevap = await request.post(`${API}/api/gelistirme/telegram`, { data: { chat_id, ...istek } });
  expect(cevap.ok()).toBe(true);
  return (await cevap.json()).mesajlar;
}

/** Sahte Telegram'da bu sohbete giden mesajlar. */
export async function telegramMesajlari(request: APIRequestContext, chat_id: number): Promise<string[]> {
  return (await (await request.get(`${API}/api/gelistirme/telegram/${chat_id}`)).json()).mesajlar;
}

/** Geliştirme ucu: sistemin "bugün"ünü değiştirir. */
export async function bugunuAyarla(request: APIRequestContext, bugun: string) {
  expect((await request.put(`${API}/api/gelistirme/bugun`, { data: { bugun } })).ok()).toBe(true);
}

/** Geliştirme ucu: zamanlayıcıyı beklemeden bir bildirim turu çalıştırır. */
export async function bildirimTuru(request: APIRequestContext) {
  const cevap = await request.post(`${API}/api/gelistirme/bildirim-turu`);
  expect(cevap.ok()).toBe(true);
  return cevap.json();
}
