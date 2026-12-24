// Öğrencinin baştan sona başvurusu, örnek formlarla (ornek_formlar/beklenen.json). Öğrenci formu önce
// sistemde doldurup indirir (formuIndir); yüklenen örnek, girilen bilgilerle karşılaştırılır.
import { expect, test, type Page } from "@playwright/test";
import {
  bildirimTuru, bolumeGec, bugunuAyarla, ek1EkrandaDoldur, ek1Girdisi, formuIndir, girilenler, gunleriSec, girisYap, hocaGirisi, kart, onaylaVeGonder, postaBekle, postalar, telegramaYaz,
  telegramMesajlari, yatayKaydirmaYok, yukle,
} from "./yardimci";

test.describe.configure({ mode: "serial" });

test.describe("01: hatasız, ücretsiz staj (telefon genişliğinde)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("baştan sona gönderiliyor", async ({ page }) => {
    await girisYap(page, "ogrenci1@ornek.test");
    await expect(page.getByRole("heading", { name: "Staj başvurunuzu başlatın" })).toBeVisible();
    await yatayKaydirmaYok(page);

    await gunleriSec(page, "5 Temmuz", false);
    // Form indirilmeden yükleme alanı açılmaz, Formlar ekranına yönlendirilir
    await expect(kart(page, "EK-1 kabul formu").getByRole("link", { name: "Formu doldur" })).toBeVisible();
    await formuIndir(page, "EK-1_01_hatasiz_ucretsiz.pdf");
    await page.reload();

    await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_01_hatasiz_ucretsiz.pdf");
    // Okuma bitince sayfa kendiliğinden yenilenir.
    await expect(kart(page, "EK-1 kabul formu").getByText("Tamam", { exact: true })).toBeVisible();
    await expect(kart(page, "EK-2 ücret formu").getByText("Gerekmiyor", { exact: true })).toBeVisible();
    await yatayKaydirmaYok(page);

    await page.getByRole("link", { name: "Ana sayfaya dön" }).click();
    await expect(page.getByRole("heading", { name: "Belgeleriniz tamam" })).toBeVisible();
    // Yaz stajında son teslim güz yarıyılından (başlangıç verisinde örnek 27 Eylül 2027) 30 gün sonra
    await expect(page.getByText("Defter ve vlog için son gün")).toBeVisible();
    await expect(page.getByText(/27 Ekim 2027/).first()).toBeVisible();
    await page.getByRole("link", { name: "EK-3'ü kontrol et" }).click();

    await expect(page.getByRole("heading", { name: "EK-3 öğrenci bilgileri" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "EK-3 işletme bilgileri" })).toHaveCount(0);
    await yatayKaydirmaYok(page);
    await onaylaVeGonder(page);
    await expect(page.getByText("komisyona işaretli gitti")).toHaveCount(0);

    // Komisyon incelemeye alana kadar geri çekilebilir; geri çekip yeniden gönderir.
    await page.getByRole("button", { name: "Başvuruyu geri çek" }).click();
    await page.getByRole("button", { name: "Evet, geri çek" }).click();
    await expect(page.getByRole("heading", { name: "Başvurunuzu henüz göndermediniz" })).toBeVisible();
    await page.goto("/basvurum/ek3");
    await page.getByRole("button", { name: "Başvuruyu gönder" }).click();
    await expect(page.getByRole("heading", { name: "Başvurunuz gönderildi" })).toBeVisible();

    // Gönderilen başvuru kilitlenir; yenileyince aynı sayfada kalınır.
    await page.reload();
    await expect(page.getByRole("heading", { name: "Başvurunuz gönderildi" })).toBeVisible();
    await page.goto("/basvurum/belgeler");
    await expect(page.getByText("Başvurunuz kilitli")).toBeVisible();
  });
});

test("02: ücretli staj, EK-2 isteniyor ve EK-3'te işletme bölümü çıkıyor", async ({ page }) => {
  await girisYap(page, "ogrenci2@ornek.test");
  await gunleriSec(page, "12 Temmuz", true);
  await formuIndir(page, "EK-1_02_hatasiz_ucretli.pdf");
  await page.reload();

  await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_02_hatasiz_ucretli.pdf");
  await expect(kart(page, "EK-1 kabul formu").getByText("Tamam", { exact: true })).toBeVisible();
  const ek2 = kart(page, "EK-2 ücret formu");
  await expect(ek2.getByText("Yüklenmedi", { exact: true })).toBeVisible();
  await expect(ek2.getByText("EK-1'de ücret aldığınızı yazdığınız için bu form da gerekiyor.")).toBeVisible();
  await expect(ek2.getByRole("link", { name: "Formu doldur" })).toHaveAttribute("href", "/basvurum/formlar");
  await formuIndir(page, "EK-2_02_hatasiz_ucretli.pdf");
  await page.reload();

  await yukle(page, "EK-2 ücret formu", "EK-2 dosyası seç", "EK-2_02_hatasiz_ucretli.pdf");
  await expect(ek2.getByText("Tamam", { exact: true })).toBeVisible();

  await page.goto("/basvurum/ek3");
  await expect(page.getByRole("heading", { name: "EK-3 işletme bilgileri" })).toBeVisible();
  const isletme = page.getByRole("region", { name: "EK-3 işletme bilgileri" });
  await expect(isletme.getByRole("rowheader", { name: "Vergi numarası" })).toBeVisible();
  await expect(isletme.getByRole("rowheader", { name: "IBAN" })).toBeVisible();
  await onaylaVeGonder(page);
});

test("05: belgede bitiş tarihi tutmuyor; öğrenci \"yanlış okunmuş\" deyip gönderiyor, komisyona işaretli", async ({ page }) => {
  await girisYap(page, "ogrenci5@ornek.test");
  await gunleriSec(page, "5 Temmuz", false);
  await formuIndir(page, "EK-1_05_bitis_tarihi_yanlis.pdf");
  await page.reload();

  await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_05_bitis_tarihi_yanlis.pdf");
  const ek1 = kart(page, "EK-1 kabul formu");
  await expect(ek1.getByText("Düzeltme gerekiyor", { exact: true })).toBeVisible();

  // Tutmayan alan alan alan gösterilir: sistemde / belgede; iki yol görünür.
  const hata = ek1.getByRole("alert").filter({ hasText: "Staj bitiş tarihi" }).first();
  await expect(hata.getByText("2 Ağustos 2027")).toBeVisible();
  await expect(hata.getByText("30 Temmuz 2027")).toBeVisible();
  await expect(hata.getByText("Yeni belge yükle")).toBeVisible();
  await yatayKaydirmaYok(page);
  await hata.getByRole("button", { name: "Staj bitiş tarihi: formumda doğru yazıyor, yanlış okunmuş" }).click();

  await expect(ek1.getByText("Tamam", { exact: true })).toBeVisible();
  await expect(ek1.getByText("\"Yanlış okunmuş\" dediğiniz bilgiler komisyona işaretli gidecek")).toBeVisible();

  await page.goto("/basvurum/ek3");
  await expect(page.getByText("Başvurunuz komisyona işaretli gidecek")).toBeVisible();
  await onaylaVeGonder(page);
  await expect(page.getByText("Başvurunuz komisyona işaretli gitti")).toBeVisible();
});

test("15: mühendis sayısı 0 form ekranında yazılınca uyarı çıkıyor, form inmiyor", async ({ page }) => {
  await girisYap(page, "ogrenci14@ornek.test");
  await gunleriSec(page, "2 Ağustos", false);
  await page.goto("/basvurum/formlar");
  await ek1EkrandaDoldur(page, girilenler("EK-1_15_muhendis_sayisi_sifir.pdf"));
  // Mühendis yoksa staj o işyerinde yapılamaz; form indirilemez, nedeni yazar. Hata kendi bölümünde görünür.
  await expect(page.getByRole("navigation", { name: "Form bölümleri" }).getByText("1 alan düzeltilecek")).toBeVisible();
  await bolumeGec(page, "Staj yapılan yerin");
  await expect(page.getByText(/^İşyerinde mühendis yok\./).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "EK-1'i indir" })).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByText(/İndirebilmek için .*düzeltin ya da doldurun: Mühendis sayısı/)).toBeVisible();
  // Belgeler ekranında yükleme açılmaz, Formlar'a yönlendirir
  await page.goto("/basvurum/belgeler");
  await expect(kart(page, "EK-1 kabul formu").getByRole("link", { name: "Formu doldur" })).toBeVisible();
});

test("09: doğum tarihi belgede net okunamamış, EK-3'te sarı ve \"yanlış okunmuş\" denmeden onaylanamıyor", async ({ page }) => {
  await girisYap(page, "ogrenci3@ornek.test");
  await gunleriSec(page, "19 Temmuz", false);
  await formuIndir(page, "EK-1_09_sari_alan.pdf");
  await page.reload();

  // Sahte okuyucu bu formda doğum tarihini okur ama emin olmaz (beklenen.json: emin_degil_alanlar).
  await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_09_sari_alan.pdf");
  await expect(kart(page, "EK-1 kabul formu").getByText("Düzeltme gerekiyor", { exact: true })).toBeVisible();

  await page.goto("/basvurum/ek3");
  const ogrenci = page.getByRole("region", { name: "EK-3 öğrenci bilgileri" });
  const satir = ogrenci.getByRole("row").filter({ has: page.getByRole("rowheader", { name: "Doğum tarihi" }) });
  await expect(satir).toHaveClass(/sari/);
  await expect(satir.getByText(/net okunamadı/)).toBeVisible();
  // Yalnızca bu satır sarı
  await expect(ogrenci.locator("tr.sari")).toHaveCount(1);

  // "Yanlış okunmuş" denmeden onaylanamaz
  await expect(page.getByText("1 sarı alan belgeyle tutmuyor")).toBeVisible();
  await expect(page.getByLabel("EK-3'ü okudum, onayladım")).toBeDisabled();
  await expect(page.getByRole("button", { name: "Başvuruyu gönder" })).toBeDisabled();

  await satir.getByRole("button", { name: "Doğum tarihi: formumda doğru yazıyor, yanlış okunmuş" }).click();
  await expect(satir).not.toHaveClass(/sari/);
  await expect(page.getByText("1 sarı alan belgeyle tutmuyor")).toHaveCount(0);
  await onaylaVeGonder(page);
});

test.describe("sistemde doldurulan form (telefon genişliğinde)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("31: form ekranda doldurulur, hatalıyken inmez; eski, imzasız ve başkasının formu geçmez, imzalı form gönderilir", async ({ page }) => {
    await girisYap(page, "ogrenci11@ornek.test");
    await gunleriSec(page, "5 Temmuz", false);
    await kart(page, "EK-1 kabul formu").getByRole("link", { name: "Formu doldur" }).click();
    await expect(page).toHaveURL(/\/basvurum\/formlar$/);
    await expect(page.getByRole("heading", { name: /EK-1 Zorunlu Staj Kabul Formu/ })).toBeVisible();

    // Hesaptan ve staj günlerinden gelenler kilitli
    const ogrenciBolumu = page.getByRole("group", { name: "Öğrencinin", exact: true });
    await expect(ogrenciBolumu.getByRole("textbox", { name: "Adı soyadı" })).toHaveValue("Mert Örneklem");
    await expect(ogrenciBolumu.getByRole("textbox", { name: "Adı soyadı" })).toHaveAttribute("readonly", "");
    // Staj tarihleri ve kaşe notu "Staj yapılan yerin" bölümünde
    await bolumeGec(page, "Staj yapılan yerin");
    await expect(page.getByRole("textbox", { name: "Staj bitiş tarihi" })).toHaveValue("2 Ağustos 2027");
    // Kaşe istisnası olan alanların yanında not
    await expect(page.getByText("Kaşede yazıyorsa boş bırakabilirsiniz").first()).toBeVisible();

    // Önce eski bilgiyle (faaliyet alanı) ve hatalı T.C. kimlik numarasıyla doldurulur
    const dogru = girilenler("sistemden/EK-1_31_imzali_kaseli.pdf");
    await ek1EkrandaDoldur(page, { ...dogru, faaliyet_alani: "Web tasarımı", tc_kimlik_no: "12345678901" });
    await bolumeGec(page, "Öğrencinin");
    await expect(page.getByText("Geçerli bir T.C. kimlik numarası değil", { exact: false })).toBeVisible();
    const indir = page.getByRole("button", { name: "EK-1'i indir" });
    await expect(indir).toHaveAttribute("aria-disabled", "true");
    // Kapalı düğmeye klavyeyle basılınca neden yazar
    await indir.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText(/İndirebilmek için şu alanı düzeltin ya da doldurun: T\.C\. kimlik no/)).toBeVisible();
    await yatayKaydirmaYok(page);

    // Düzeltince indirilir; dosya adında öğrenci numarası ve form adı var
    const tc = await ek1Girdisi(page, "tc_kimlik_no");
    await tc.fill(dogru.tc_kimlik_no);
    await tc.press("Tab");
    await expect(page.getByText("Taslak kaydedildi. Sonra kaldığınız yerden devam edebilirsiniz.")).toBeVisible();
    await expect(indir).not.toHaveAttribute("aria-disabled", "true");
    let indirme = page.waitForEvent("download");
    await indir.click();
    expect((await indirme).suggestedFilename()).toBe("202313709011_EK-1.pdf");
    await expect(page.getByText("İndirildi", { exact: true })).toBeVisible();

    // Bilgi değişince formun yeniden indirilmesi gerekir
    const faaliyet = await ek1Girdisi(page, "faaliyet_alani");
    await faaliyet.fill(dogru.faaliyet_alani);
    await faaliyet.press("Tab");
    await expect(page.getByText("Bilgiler değişti; formu yeniden indirip imzalatmanız gerekiyor").first()).toBeVisible();
    indirme = page.waitForEvent("download");
    await indir.click();
    await indirme;
    await expect(page.getByText("İndirildi", { exact: true })).toBeVisible();

    await page.getByRole("link", { name: "İmzalı formu yükle" }).click();
    const ek1 = kart(page, "EK-1 kabul formu");

    // Eski bilgilerle indirilmiş form: güncel değil
    await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "sistemden/EK-1_36_eski_bilgiler.pdf");
    await expect(ek1.getByText("Yüklediğiniz belge güncel form değil")).toBeVisible();

    // İmzasız form: imza ve kaşe eksik
    await yukle(page, "EK-1 kabul formu", "Yeni belge yükle", "sistemden/EK-1_35_imzasiz.pdf");
    await expect(ek1.getByText("Yüklediğiniz belge güncel form değil")).toHaveCount(0);
    await expect(ek1.getByText("Düzeltme gerekiyor", { exact: true })).toBeVisible();
    await expect(ek1.getByRole("alert").filter({ hasText: /imza|kaşe/i }).first()).toBeVisible();

    // Başka başvurunun formu (görünmez kimlik): yüklenmez
    await yukle(page, "EK-1 kabul formu", "Yeni belge yükle", "sistemden/EK-1_34_baska_basvurunun_formu.pdf");
    await expect(page.getByText("Yüklediğiniz form başka bir başvuruya ait.", { exact: false })).toBeVisible();

    // İmzalı, kaşeli form: tamam
    await yukle(page, "EK-1 kabul formu", "Yeni belge yükle", "sistemden/EK-1_31_imzali_kaseli.pdf");
    await expect(ek1.getByText("Tamam", { exact: true })).toBeVisible();
    await yatayKaydirmaYok(page);

    // EK-3 girilen bilgilerden dolar, sarı alan yok
    await page.goto("/basvurum/ek3");
    const ogrenci = page.getByRole("region", { name: "EK-3 öğrenci bilgileri" });
    await expect(ogrenci.getByText(dogru.tc_kimlik_no)).toHaveCount(0);     // T.C. gizli gösterilir
    await expect(ogrenci.locator("tr.sari")).toHaveCount(0);
    await yatayKaydirmaYok(page);
    await onaylaVeGonder(page);
    await expect(page.getByText("komisyona işaretli gitti")).toHaveCount(0);
  });
});

test("33: işyeri telefonu elle düzeltilmiş form komisyona işaretli düşüyor", async ({ page, browser }) => {
  await girisYap(page, "ogrenci13@ornek.test");
  await gunleriSec(page, "19 Temmuz", false);
  await formuIndir(page, "sistemden/EK-1_33_elle_degistirilmis.pdf");
  await page.reload();
  await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "sistemden/EK-1_33_elle_degistirilmis.pdf");
  await expect(kart(page, "EK-1 kabul formu").getByText("Tamam", { exact: true })).toBeVisible();
  await page.goto("/basvurum/ek3");
  await expect(page.getByText("Başvurunuz komisyona işaretli gidecek")).toBeVisible();
  await onaylaVeGonder(page);

  const hoca = await browser.newPage();
  await hocaGirisi(hoca, "baskan@ornek.test");
  await hoca.getByRole("link", { name: "Arda Denektaş başvurusunu incele" }).first().click();
  const tutmayan = hoca.getByRole("region", { name: "Belgede girilen bilgilerle tutmayanlar" });
  await expect(tutmayan.getByText("Elle değiştirilmiş", { exact: true })).toBeVisible();
  await expect(tutmayan.getByText(/EK-1: İşyeri telefonu/)).toBeVisible();
  await expect(hoca.getByText(/elle değiştirilmiş ya da üstü çizilmiş alan: İşyeri telefonu/i).first()).toBeVisible();
  await hoca.close();
});

test("tema düğmesi açık ve koyu tema arasında geçiyor, seçim hatırlanıyor", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/bize-ulasin");
  const kok = page.locator("html");
  const dugme = page.getByRole("button", { name: "Koyu tema" });
  await expect(kok).toHaveAttribute("data-tema", "acik");
  await expect(dugme).toHaveAttribute("aria-pressed", "false");
  const acikZemin = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);

  await dugme.click();
  await expect(kok).toHaveAttribute("data-tema", "koyu");
  await expect(dugme).toHaveAttribute("aria-pressed", "true");
  expect(await page.evaluate(() => getComputedStyle(document.body).backgroundColor)).not.toBe(acikZemin);

  await page.reload();
  await expect(kok).toHaveAttribute("data-tema", "koyu");
});

test.describe("telefonda menü", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("☰ ile açılıp kapanıyor, yatay kaydırma yok", async ({ page }) => {
    // Giriş ekranında menü yok (tek başına bir ekran); menü herkese açık sayfalarda denenir.
    await page.goto("/staj-sureci");
    const menu = page.getByRole("button", { name: "Menü" });
    const bizeUlasin = page.getByRole("link", { name: "Bize ulaşın" });
    await expect(bizeUlasin).toBeHidden();
    await yatayKaydirmaYok(page);

    // Klavyeyle aç: odak menüdeki ilk bağlantıya geçer.
    await menu.focus();
    await page.keyboard.press("Enter");
    await expect(menu).toHaveAttribute("aria-expanded", "true");
    await expect(bizeUlasin).toBeVisible();
    await expect(page.getByRole("link", { name: "Ana sayfa" })).toBeFocused();
    await expect(page.getByRole("link", { name: "Giriş yap" })).toBeVisible();
    await yatayKaydirmaYok(page);

    // Esc ile kapanır, odak ☰ düğmesine döner.
    await page.keyboard.press("Escape");
    await expect(bizeUlasin).toBeHidden();
    await expect(menu).toBeFocused();

    // Fareyle açıp bağlantıya basınca sayfa açılır, menü kapanır.
    await menu.click();
    await bizeUlasin.click();
    await expect(page).toHaveURL(/\/bize-ulasin$/);
    await expect(page.getByRole("heading", { name: "Bize ulaşın" })).toBeVisible();
    await expect(menu).toHaveAttribute("aria-expanded", "false");
    await yatayKaydirmaYok(page);
  });
});

// --- Portal ve chatbot (sahte cevaplayıcı; dış servise gidilmez) ---

const YEMEK_SORUSU = "Staj yerinde yemek ücreti verilir mi?";
const YEMEK_CEVABI = "Yemek ücreti işyerinin kararıdır; komisyonun bu konuda bir kuralı yoktur.";
// Öğrencinin oturumu, başkan cevapladıktan sonra "Sorularım"a bakmak için açık kalır.
let soranOgrenci: Page;

test.describe("portal ve chatbot (telefon genişliğinde)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("ana sayfa ve 17 adım girişsiz açılıyor", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Staj Yönetim Sistemi", level: 1 })).toBeVisible();
    await expect(page.getByText("1 Haziran 2027 – 15 Temmuz 2027")).toBeVisible();
    await expect(page.getByText("Şu an duyuru yok.")).toBeVisible();
    for (const tur of ["EK-1", "EK-1A", "EK-2"]) {
      await expect(page.getByRole("link", { name: `${tur} formunu indir` })).toHaveAttribute("href", `/api/portal/formlar/${tur}`);
    }
    await expect(page.getByRole("link", { name: "EK-3 formunu indir" })).toHaveCount(0);
    await yatayKaydirmaYok(page);

    await page.goto("/staj-sureci");
    await expect(page.getByRole("heading", { name: "Staj süreci" })).toBeVisible();
    await expect(page.locator("ol.surec > li")).toHaveCount(17);
    await expect(page.getByText("Zorunlu staj sayısı 2, bir stajın süresi 20 iş günüdür.")).toBeVisible();
    await yatayKaydirmaYok(page);
  });

  test("girişsiz: staj sorusu kaynakla cevaplanıyor, alakasız soru hocaya iletiliyor", async ({ page }) => {
    await page.goto("/");
    // Sağ alttaki pencereden sorulur
    await page.getByRole("button", { name: "Soru sor" }).click();
    const pencere = page.getByRole("dialog", { name: "Soru sor" });
    await pencere.getByLabel("Sorunuz").fill("Staj kaç iş günü sürüyor?");
    await pencere.getByRole("button", { name: "Sor", exact: true }).click();
    await expect(pencere.getByText("Kaynak: Güncel ayarlar · 2. Süre ve gün sayımı")).toBeVisible();
    await expect(pencere.getByText(/20 iş günü/)).toBeVisible();
    await yatayKaydirmaYok(page);
    await page.keyboard.press("Escape");
    await expect(pencere).toBeHidden();

    await page.goto("/soru-sor");
    await page.getByLabel("Sorunuz").fill("Python'da bir listeyi nasıl sıralarım?");
    await page.getByRole("button", { name: "Sor", exact: true }).click();
    await expect(page.getByText("Sorunuz komisyona iletildi.")).toBeVisible();
    await expect(page.getByText(/^Kaynak:/)).toHaveCount(0);
    await yatayKaydirmaYok(page);
  });

  test("öğrenci: kaynakta olmayan soru hocaya düşüyor, Sorularım'da bekliyor", async ({ browser }) => {
    soranOgrenci = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await girisYap(soranOgrenci, "ogrenci7@ornek.test");
    await soranOgrenci.goto("/soru-sor");
    await soranOgrenci.getByLabel("Sorunuz").fill(YEMEK_SORUSU);
    await soranOgrenci.getByRole("button", { name: "Sor", exact: true }).click();
    await expect(soranOgrenci.getByText("Sorunuz komisyona iletildi.")).toBeVisible();
    const sorularim = soranOgrenci.getByRole("region", { name: "Sorularım" });
    await expect(sorularim.getByText(YEMEK_SORUSU)).toBeVisible();
    await expect(sorularim.getByText("Hoca bekleniyor")).toBeVisible();
  });
});

// --- Hoca ekranları (01 senaryosunun gönderdiği başvuruyla) ---
// Başkan bir kez girer (giriş kodu isteği sınırlıdır); iki senaryo aynı oturumu kullanır.

test.describe("komisyon başkanı", () => {
  let page: Page;

  test.beforeAll(async ({ browser }) => {
    page = await browser.newPage();
    await hocaGirisi(page, "baskan@ornek.test");
  });

  test.afterAll(async () => {
    await page.close();
  });

  test("komisyon üyesi incelemeye alıyor (öğrenci geri çekemez), onaylıyor ve EK-3 Excel'i iniyor", async ({ browser }) => {
    const uye = await browser.newPage();
    await hocaGirisi(uye, "uye@ornek.test");
    await expect(uye.getByRole("link", { name: "Yönetim paneli" })).toHaveCount(0);   // panel yalnızca başkanda
    await uye.getByRole("link", { name: "Deniz Uydurma başvurusunu incele" }).first().click();
    await expect(uye).toHaveURL(/\/hoca\/basvurular\/\d+$/);
    await uye.getByRole("button", { name: "İncelemeye aldım" }).click();
    await expect(uye.getByText(/İncelemeye alındı: Komisyon Üyesi \(deneme\)/)).toBeVisible();

    const ogrenci = await browser.newPage();
    await girisYap(ogrenci, "ogrenci1@ornek.test");
    await ogrenci.goto("/basvurum/sonuc");
    await expect(ogrenci.getByText("Komisyon başvurunuzu inceliyor")).toBeVisible();
    await expect(ogrenci.getByRole("button", { name: "Başvuruyu geri çek" })).toHaveCount(0);
    await ogrenci.close();

    await uye.getByRole("button", { name: "Onayla" }).click();
    await expect(uye.getByRole("status").getByText("Başvuru onaylandı.")).toBeVisible();
    await expect(uye.getByRole("button", { name: "Onayla" })).toHaveCount(0);

    await uye.getByRole("link", { name: "Toplu işlem" }).click();
    await expect(uye).toHaveURL(/\/hoca\/toplu-islem$/);
    await expect(uye.getByRole("heading", { name: "1 onaylı başvuruyu tamamla" })).toBeVisible();
    const indirme = uye.waitForEvent("download");
    await uye.getByRole("button", { name: "EK-3 Excel indir" }).click();
    const dosya = await indirme;
    expect(dosya.suggestedFilename()).toBe("EK-3_2027_yaz.xlsx");
    await expect(uye.getByText("\"Büroda\" durumuna geçti")).toBeVisible();
    await expect(uye.getByRole("region", { name: /Onaylanan başvurular/ }).getByText("Büroda")).toBeVisible();
    await yatayKaydirmaYok(uye);
    await uye.close();
  });

  test("panelden teslim süresini değiştiriyor, değişiklik geçmişte görünüyor", async () => {
    await page.getByRole("link", { name: "Yönetim paneli" }).click();
    await expect(page.getByRole("heading", { name: "Yönetim paneli" })).toBeVisible();
    const kutu = page.getByRole("textbox", { name: /^Teslim süresi/ });
    await expect(kutu).toHaveValue("30");
    await kutu.fill("45");
    await kutu.press("Enter");
    const cubuk = page.getByRole("region", { name: "Kaydedilmemiş değişiklik" });
    await expect(cubuk.getByText("Teslim süresi: 30 gün → 45 gün")).toBeVisible();
    await expect(cubuk.getByText(/başvurunun durumu değişmez/)).toBeVisible();
    await cubuk.getByRole("button", { name: "Kaydet" }).click();
    await expect(page.getByText("Teslim süresi kaydedildi.")).toBeVisible();

    const satir = page.getByRole("region", { name: "Son değişiklikler" }).getByRole("row", { name: /Teslim süresi/ });
    await expect(satir.getByRole("cell", { name: "30 gün" })).toBeVisible();
    await expect(satir.getByRole("cell", { name: "45 gün" })).toBeVisible();
    await expect(satir.getByText("Komisyon Başkanı (deneme)")).toBeVisible();
    await expect(page.getByRole("textbox", { name: /^Teslim süresi/ })).toHaveValue("45");
  });

  test("hocaya düşen soruyu cevaplayıp kaynak yapıyor; cevap sonraki soruda kaynak oluyor", async ({ browser }) => {
    await page.getByRole("link", { name: "Sorular", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Sorular" })).toBeVisible();
    const kart = page.getByRole("listitem").filter({ hasText: YEMEK_SORUSU });
    await expect(kart.getByText(/Melis Kurgu/)).toBeVisible();
    await kart.getByLabel("Cevabın", { exact: true }).fill(YEMEK_CEVABI);
    await kart.getByLabel(/Kaynak olsun/).check();
    await kart.getByRole("button", { name: "Cevapla" }).click();
    await expect(page.getByText("Cevap kaydedildi; sonraki sorularda kaynak olacak.")).toBeVisible();
    await yatayKaydirmaYok(page);

    // Soran öğrenci cevabı Sorularım'da görür
    await soranOgrenci.reload();
    const sorularim = soranOgrenci.getByRole("region", { name: "Sorularım" });
    await expect(sorularim.getByText(YEMEK_CEVABI)).toBeVisible();
    await expect(sorularim.getByText("Hoca cevapladı")).toBeVisible();
    await soranOgrenci.close();

    // Aynı soru girişsiz sorulunca cevap hocanın cevabından gelir
    const misafir = await browser.newPage();
    await misafir.goto("/soru-sor");
    await misafir.getByLabel("Sorunuz").fill(YEMEK_SORUSU);
    await misafir.getByRole("button", { name: "Sor", exact: true }).click();
    await expect(misafir.getByText(`Kaynak: Komisyonun cevabı · ${YEMEK_SORUSU}`)).toBeVisible();
    await expect(misafir.getByText(YEMEK_CEVABI)).toBeVisible();
    await misafir.close();
  });

  test("panelden duyuru ekliyor; ana sayfada ve staj sürecinde görünüyor", async ({ browser }) => {
    await page.getByRole("link", { name: "Yönetim paneli" }).click();
    const bolum = page.getByRole("region", { name: "Duyurular" });
    await bolum.getByText("Yeni duyuru ekle").click();
    await bolum.getByLabel("Başlık").fill("Staj defteri teslim yeri");
    await bolum.getByLabel("Metin").fill("Staj defterleri bu yıl bölüm sekreterliğine teslim edilecek.");
    await bolum.getByRole("button", { name: "Duyuruyu ekle" }).click();
    await expect(bolum.getByText("\"Staj defteri teslim yeri\" eklendi.")).toBeVisible();

    const misafir = await browser.newPage();
    await misafir.goto("/");
    await expect(misafir.getByRole("heading", { name: "Staj defteri teslim yeri" })).toBeVisible();
    // Panelde teslim süresi 45 gün yapılmıştı; staj süreci sayfası ayardan okur
    await misafir.goto("/staj-sureci");
    await expect(misafir.getByText(/Defterini 45 gün içinde yükle/)).toBeVisible();
    await misafir.close();

    // Kapatılan duyuru ana sayfadan kalkar
    await bolum.getByRole("button", { name: "Staj defteri teslim yeri: kapat" }).click();
    await bolum.getByRole("button", { name: "Duyuruyu kapat" }).click();
    await expect(bolum.getByText("\"Staj defteri teslim yeri\" kapatıldı.")).toBeVisible();
    const ikinci = await browser.newPage();
    await ikinci.goto("/");
    await expect(ikinci.getByText("Şu an duyuru yok.")).toBeVisible();
    await ikinci.close();
  });

  test("başkan düzeltme isteyince öğrenciye gerekçeyle mesaj gider, incelemede görünür", async ({ request }) => {
    const gerekce = "İşyeri adresini posta koduyla birlikte yaz.";
    await page.goto("/hoca/basvurular");
    await page.getByRole("link", { name: "Ege Örnekçi başvurusunu incele" }).first().click();
    await page.getByRole("button", { name: "Düzeltme iste" }).click();
    await page.getByLabel("Öğrenci neyi düzeltsin? (zorunlu)").fill(gerekce);
    await page.getByRole("button", { name: "Öğrenciye gönder" }).click();
    await expect(page.getByText("Düzeltme istendi; öğrenci gerekçenizi görecek.")).toBeVisible();

    const posta = await postaBekle(request, "ogrenci2@ornek.test", "Staj başvurunuzda düzeltme istendi");
    expect(posta.metin).toContain(`"${gerekce}"`);
    expect(posta.metin).not.toMatch(/TR\d{2}/);           // IBAN yok

    await page.reload();
    await page.getByRole("tab", { name: "Geçmiş" }).click();
    const bolum = page.getByRole("region", { name: "Giden bildirimler" });
    await expect(bolum.getByText("Karar: düzeltme")).toBeVisible();
    await expect(bolum.getByText("E-posta").first()).toBeVisible();
    await yatayKaydirmaYok(page);
  });
});

test.describe("bildirim: e-postalar posta kutusuna düşüyor, dışarı çıkmıyor", () => {
  const OGRENCI = "ogrenci4@ornek.test";
  const TC_04 = "10000075250";       // EK-1_04 formundaki uydurma TC (beklenen.json)

  test.afterAll(async ({ request }) => {
    await bugunuAyarla(request, "2027-06-01");
  });

  test("eksikle çıkan öğrenciye tek mesaj gider, 2 gün sonra hatırlatma gelir", async ({ page, request }) => {
    await girisYap(page, OGRENCI);
    await gunleriSec(page, "26 Temmuz", false);
    // Sistemde doğum tarihi yazılı, imzalı formda boş: belgeyle tutmuyor
    await formuIndir(page, "EK-1_04_dogum_tarihi_bos.pdf");
    await page.reload();
    await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_04_dogum_tarihi_bos.pdf");
    await expect(kart(page, "EK-1 kabul formu").getByText("Düzeltme gerekiyor", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Çıkış yap" }).click();
    await expect(page).toHaveURL(/\/giris/);

    const ilk = await postaBekle(request, OGRENCI, "Staj başvurunuzda eksik var");
    expect(ilk.metin).toContain("Sayın Barış Hayalioğlu,");
    expect(ilk.metin).toContain("Başvurunuzda şunlar henüz tamam değil:");
    expect(ilk.metin).toContain("Doğum tarihi");
    expect(ilk.metin).toContain("EK-3'ü okuyup onay kutusunu işaretlemelisiniz.");
    expect(ilk.metin).not.toContain(TC_04);
    expect(await postalar(request, OGRENCI)).toHaveLength(1);

    // Bir gün sonra hatırlatma yok, iki gün sonra birinci hatırlatma
    await bugunuAyarla(request, "2027-06-02");
    await bildirimTuru(request);
    expect(await postalar(request, OGRENCI)).toHaveLength(1);
    await bugunuAyarla(request, "2027-06-03");
    await bildirimTuru(request);
    const hatirlatma = await postaBekle(request, OGRENCI, "Hatırlatma (1/3): Staj başvurunuzda eksik var");
    expect(hatirlatma.metin).toContain("Doğum tarihi");
    expect(hatirlatma.metin).not.toContain(TC_04);
  });
});

test("Telegram: bağlanınca mesaj Telegram'dan gider, bot engellenince bağlantı kalkar", async ({ page, request }) => {
  const OGRENCI = "ogrenci8@ornek.test";
  const SOHBET = 7000000008;
  await girisYap(page, OGRENCI);
  const iletisim = page.getByRole("region", { name: "İletişim" });
  await iletisim.getByRole("button", { name: "Telegram'dan bildirim al" }).click();
  const adres = await iletisim.getByRole("link", { name: "buradan aç" }).getAttribute("href");
  await yatayKaydirmaYok(page);
  const kod = new URL(adres!).searchParams.get("start");
  expect((await telegramaYaz(request, SOHBET, { metin: `/start ${kod}` })).at(-1)).toContain("Bağlandı.");
  await expect(iletisim.getByText("Telegram bağlandı.")).toBeVisible();
  await expect(iletisim.getByRole("button", { name: "Telegram bağlantısını kaldır" })).toBeVisible();

  // Yeni giriş kodu 60 saniyede bir verilir; çıkıştan sonra ekrana dönmek için oturum saklanır
  const oturum = await page.context().cookies();

  // Eksikle çıkınca mesaj Telegram'dan gider, e-posta gitmez
  await gunleriSec(page, "26 Temmuz", false);
  await formuIndir(page, "EK-1_04_dogum_tarihi_bos.pdf");
  await page.reload();
  await yukle(page, "EK-1 kabul formu", "EK-1 dosyası seç", "EK-1_04_dogum_tarihi_bos.pdf");
  await expect(kart(page, "EK-1 kabul formu").getByText("Düzeltme gerekiyor", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Çıkış yap" }).click();
  await expect(page).toHaveURL(/\/giris/);
  await expect.poll(async () => (await telegramMesajlari(request, SOHBET)).at(-1))
    .toContain("Başvurunuzda şunlar henüz tamam değil:");
  expect(await postalar(request, OGRENCI)).toHaveLength(0);

  // Öğrenci botu engeller: bağlantı kalkar, ekran yeniden bağlamayı önerir
  await telegramaYaz(request, SOHBET, { engelle: true });
  await page.context().addCookies(oturum);
  await page.goto("/basvurum");
  await expect(iletisim.getByText("Telegram bağlantınız kalktı")).toBeVisible();
  await expect(iletisim.getByRole("button", { name: "Telegram'dan bildirim al" })).toBeVisible();
  await yatayKaydirmaYok(page);
});

test.describe("geç başvuru ve pazartesi dışı başlangıç", () => {
  test.afterAll(async ({ request }) => {
    await bugunuAyarla(request, "2027-06-01");
  });

  test("10 günden az kala öğrenci uyarılır; pazartesi dışı günde sebep istenir", async ({ page, request }) => {
    await bugunuAyarla(request, "2027-06-28");
    await girisYap(page, "ogrenci10@ornek.test");
    await page.getByRole("link", { name: "Yeni başvuru" }).click();
    await page.getByRole("button", { name: "5 Temmuz", exact: true }).click();
    await expect(page.getByText("Stajınızın son günü")).toBeVisible();
    const uyari = page.getByText("Stajınız geçersiz sayılabilir", { exact: true });
    await expect(uyari).toBeVisible();
    await page.getByRole("button", { name: "19 Temmuz", exact: true }).click();
    await expect(page.getByText("Stajınızın son günü")).toBeVisible();
    await expect(uyari).toHaveCount(0);

    // Pazartesi dışı gün: önceden izin yok, sebep zorunlu
    await page.getByRole("button", { name: "Başka bir gün seç" }).click();
    await page.getByLabel("İstediğiniz başlangıç günü").fill("2027-07-06");
    await expect(page.getByText("Staj pazartesi başlamıyor", { exact: true })).toBeVisible();
    await expect(uyari).toBeVisible();
    await yatayKaydirmaYok(page);
    await page.getByRole("button", { name: "Günleri kaydet" }).click();
    await expect(page.getByText("Kaydedilemedi")).toBeVisible();     // sebepsiz kaydedilmez
    await page.getByLabel("Pazartesi başlamama sebebi (zorunlu)").fill("İşyeri pazartesi kapalı.");
    await page.getByRole("button", { name: "Günleri kaydet" }).click();
    await expect(page).toHaveURL(/\/basvurum\/belgeler$/);

    await page.goto("/basvurum");
    await expect(page.getByText("Stajınız geçersiz sayılabilir", { exact: true })).toBeVisible();
    await expect(page.getByText("Pazartesi dışı", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: /izin iste/i })).toHaveCount(0);
  });
});
