// Senaryoların ortak adımları. Bütün hesaplar ve belgeler uydurmadır (ornek_formlar/).
import path from "node:path";
import { expect, type Page } from "@playwright/test";

const ORNEK_FORMLAR = process.env.ORNEK_FORMLAR ?? path.resolve("../ornek_formlar");
// docker-compose.e2e.yml'deki E2E_GIRIS_KODU ile aynı
const GIRIS_KODU = "246810";

export const ornek = (dosya: string) => path.join(ORNEK_FORMLAR, dosya);

/** Sayfa yatay kaydırma gerektirmiyor. */
export async function yatayKaydirmaYok(page: Page) {
  const fazla = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(fazla, "sayfa yatay kaydırma gerektirmemeli").toBeLessThanOrEqual(0);
}

/** Giriş ekranından e-posta ve kodla girer; ana sayfaya gelir. */
export async function girisYap(page: Page, eposta: string) {
  await page.goto("/basvurum");
  await expect(page).toHaveURL(/\/giris/);
  await page.getByLabel("Öğrenci e-postası").fill(eposta);
  await page.getByRole("button", { name: "Kod gönder" }).click();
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
