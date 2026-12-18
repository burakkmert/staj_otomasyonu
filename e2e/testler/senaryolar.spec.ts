// Öğrencinin baştan sona başvurusu, üç örnek formla (ornek_formlar/beklenen.json).
import { expect, test } from "@playwright/test";
import { gunleriSec, girisYap, kart, onaylaVeGonder, yatayKaydirmaYok, yukle } from "./yardimci";

test.describe.configure({ mode: "serial" });

test.describe("01: hatasız, ücretsiz staj (telefon genişliğinde)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("baştan sona gönderiliyor", async ({ page }) => {
    await girisYap(page, "ogrenci1@ornek.test");
    await expect(page.getByRole("heading", { name: "Staj başvurunu başlat" })).toBeVisible();
    await yatayKaydirmaYok(page);

    await gunleriSec(page, "5 Temmuz", false);

    await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_01_hatasiz_ucretsiz.pdf");
    // Okuma bitince sayfa kendiliğinden yenilenir.
    await expect(kart(page, "EK-1 kabul formu").getByText("Tamam", { exact: true })).toBeVisible();
    await expect(kart(page, "EK-2 ücret formu").getByText("Gerekmiyor", { exact: true })).toBeVisible();
    await yatayKaydirmaYok(page);

    await page.getByRole("link", { name: "Ana sayfaya dön" }).click();
    await expect(page.getByRole("heading", { name: "Belgelerin tamam" })).toBeVisible();
    await expect(page.getByText("2 Ekim 2027 Cumartesi")).toBeVisible();   // defter ve vlog son günü
    await page.getByRole("link", { name: "EK-3'ü kontrol et" }).click();

    await expect(page.getByRole("heading", { name: "EK-3 öğrenci bilgileri" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "EK-3 işletme bilgileri" })).toHaveCount(0);
    await yatayKaydirmaYok(page);
    await onaylaVeGonder(page);
    await expect(page.getByText("hocana işaretli")).toHaveCount(0);

    // Gönderilen başvuru kilitlenir; yenileyince aynı sayfada kalınır.
    await page.reload();
    await expect(page.getByRole("heading", { name: "Başvurun gönderildi" })).toBeVisible();
    await page.goto("/basvurum/belgeler");
    await expect(page.getByText("Başvurun kilitli")).toBeVisible();
  });
});

test("02: ücretli staj, EK-2 isteniyor ve EK-3'te işletme bölümü çıkıyor", async ({ page }) => {
  await girisYap(page, "ogrenci2@ornek.test");
  await gunleriSec(page, "12 Temmuz", true);

  await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_02_hatasiz_ucretli.pdf");
  await expect(kart(page, "EK-1 kabul formu").getByText("Tamam", { exact: true })).toBeVisible();
  const ek2 = kart(page, "EK-2 ücret formu");
  await expect(ek2.getByText("Yüklenmedi", { exact: true })).toBeVisible();
  await expect(ek2.getByText("EK-1'de ücret aldığını yazdığın için bu form da gerekiyor.")).toBeVisible();
  await expect(ek2.getByRole("link", { name: "Boş formu indir" })).toHaveAttribute("href", "/api/bos-formlar/EK-2");

  await yukle(page, "EK-2 ücret formu", "EK-2 dosyası seç", "EK-2_02_hatasiz_ucretli.pdf");
  await expect(ek2.getByText("Tamam", { exact: true })).toBeVisible();

  await page.goto("/basvurum/ek3");
  await expect(page.getByRole("heading", { name: "EK-3 işletme bilgileri" })).toBeVisible();
  const isletme = page.getByRole("region", { name: "EK-3 işletme bilgileri" });
  await expect(isletme.getByRole("rowheader", { name: "Vergi numarası" })).toBeVisible();
  await expect(isletme.getByRole("rowheader", { name: "IBAN" })).toBeVisible();
  await onaylaVeGonder(page);
});

test("05: bitiş tarihi yanlış okunmuş, öğrenci doğrusunu yazıp gönderiyor", async ({ page }) => {
  await girisYap(page, "ogrenci5@ornek.test");
  await gunleriSec(page, "5 Temmuz", false);

  await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_05_bitis_tarihi_yanlis.pdf");
  const ek1 = kart(page, "EK-1 kabul formu");
  await expect(ek1.getByText("Düzeltme gerekiyor", { exact: true })).toBeVisible();

  // Hatada iki yol görünür.
  const hata = ek1.getByRole("alert").filter({ hasText: "Staj bitiş tarihi" }).first();
  await expect(hata.getByText("Yeni belge yükle")).toBeVisible();
  await hata.getByRole("button", { name: "Formumda doğru yazıyor, yanlış okunmuş" }).click();
  await expect(hata.getByText("hocana işaretli gider")).toBeVisible();
  await hata.getByLabel("Staj bitiş tarihi: formunda yazan").fill("2027-08-02");
  await hata.getByRole("button", { name: "Kaydet" }).click();

  await expect(ek1.getByText("Tamam", { exact: true })).toBeVisible();
  await expect(ek1.getByText("Düzelttiğin bilgiler hocana işaretli gidecek")).toBeVisible();

  await page.goto("/basvurum/ek3");
  await expect(page.getByText("Başvurun hocana işaretli gidecek")).toBeVisible();
  await onaylaVeGonder(page);
  await expect(page.getByText("Başvurun hocana işaretli gitti")).toBeVisible();
  await expect(page.getByText(/Staj bitiş tarihi: okunan "30 Temmuz 2027", senin yazdığın "2 Ağustos 2027"/)).toBeVisible();
});
