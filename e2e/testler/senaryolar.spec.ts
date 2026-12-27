// Öğrencinin baştan sona başvurusu, örnek formlarla (ornek_formlar/beklenen.json). Öğrenci formu önce
// sistemde doldurup indirir (formuIndir); yüklenen örnek, girilen bilgilerle karşılaştırılır.
import { expect, test, type Page } from "@playwright/test";
import {
  bildirimTuru, bolumeGec, bugunuAyarla, ek1EkrandaDoldur, ek1Girdisi, formuIndir, girilenler, gunleriSec, girisYap, hocaGirisi, kart, onaylaVeGonder, personelEpostasiYaz, postaBekle, postalar, telegramaYaz,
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

test("giriş kodu erken yeniden istenince kırmızı hata yerine sayaçlı bilgi kutusu çıkıyor", async ({ page }) => {
  await page.goto("/giris");
  // Hiçbir senaryonun kullanmadığı uydurma numara; kod girilmediği için hesap açılmaz
  await page.getByLabel("Okul e-postanız").fill("202313709099");
  await page.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  await expect(page.getByLabel("6 haneli kod")).toBeVisible();
  await page.getByRole("button", { name: "Numarayı değiştir" }).click();
  await page.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  const kutu = page.locator(".kutu.bilgi").filter({ hasText: "Yeni kod için" });
  await expect(kutu).toContainText(/Yeni kod için \d+ saniye bekleyin/);
  await expect(page.locator(".kutu.hata")).toHaveCount(0);
  await expect(page.getByLabel("6 haneli kod")).toBeVisible();
  const ilk = await kutu.textContent();
  await expect(kutu).not.toHaveText(ilk!);                       // sayaç işliyor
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
    // İletişim: e-postalar mailto:, telefon tel: bağlantısı; her adresin ne için olduğu yazar
    await expect(page.getByRole("link", { name: "mfstaj@balikesir.edu.tr" })).toHaveAttribute("href", "mailto:mfstaj@balikesir.edu.tr");
    await expect(page.getByText("SGK ve sigorta işlemleri", { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: "0266 612 14 00" })).toHaveAttribute("href", "tel:+902666121400");
    await expect(page.getByText(/Oda/)).toHaveCount(0);
    await yatayKaydirmaYok(page);
  });
});

// --- Portal ve soru-cevap (sahte cevaplayıcı; dış servise gidilmez) ---

const YEMEK_SORUSU = "Staj yerinde yemek ücreti verilir mi?";
const YEMEK_CEVABI = "Yemek ücreti işyerinin kararıdır; komisyonun bu konuda bir kuralı yoktur.";
const CUMARTESI_SORUSU = "Cumartesi günleri stajdan sayılır mı?";
// Öğrencinin oturumu, komisyon cevapladıktan sonra "Sorularım"a bakmak için açık kalır.
let soranOgrenci: Page;

test.describe("portal ve soru-cevap (telefon genişliğinde)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("ana sayfa ve 15 adımlık staj süreci girişsiz açılıyor", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Staj Yönetim Sistemi", level: 1 })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Yaz stajı başvuruları 15 Temmuz 2027 tarihine kadar açık" })).toBeVisible();
    await expect(page.getByText("1 Haziran 2027 – 15 Temmuz 2027")).toBeVisible();
    await expect(page.getByText("Şu an duyuru yok.")).toBeVisible();
    for (const [ad, tur] of [["EK-1 kabul formu", "EK-1"], ["EK-1A kabul formu", "EK-1A"], ["EK-2 ücret formu", "EK-2"],
      ["Sicil fişi", "SICIL"], ["Staj defteri kapağı", "DEFTER-KAPAK"], ["Staj defteri sayfası", "DEFTER-SAYFA"]]) {
      await expect(page.getByRole("link", { name: `${ad} indir` })).toHaveAttribute("href", `/api/portal/formlar/${tur}`);
    }
    await expect(page.getByRole("link", { name: /EK-3.* indir/ })).toHaveCount(0);
    await yatayKaydirmaYok(page);

    await page.getByRole("link", { name: "Nasıl yapılır" }).click();
    await expect(page.getByRole("heading", { name: "15 adımda staj", level: 1 })).toBeVisible();
    await expect(page.locator("ol.surec > li")).toHaveCount(15);
    for (const bolum of ["Başvurudan önce", "Başvuru", "Staj sırasında", "Staj bitince"]) {
      await expect(page.getByRole("heading", { name: bolum, exact: true, level: 2 })).toBeVisible();
    }
    await expect(page.getByText("Zorunlu staj sayısı 2, bir stajın süresi 20 iş günüdür.")).toBeVisible();
    await expect(page.getByText(/staj başlangıcından en az 10 gün önce gönderin/)).toBeVisible();
    await expect(page.getByText(/incelemeye alana kadar başvurunuzu geri çekebilirsiniz/)).toBeVisible();
    await expect(page.getByText(/EK-1'in aslını komisyona elden teslim edin/)).toBeVisible();
    await expect(page.getByText(/güz yarıyılı başladıktan sonra 30 gün/)).toBeVisible();
    await expect(page.getByText(/pazartesi.*izin almanız gerekmez/i)).toBeVisible();
    await yatayKaydirmaYok(page);
  });

  test("girişsiz: staj sorusuna kaynaklı yapay zekâ cevabı geliyor, alakasız soru reddediliyor", async ({ page }) => {
    await page.goto("/");
    // Sağ alttaki pencereden sorulur
    await page.getByRole("button", { name: "Soru sor" }).click();
    const pencere = page.getByRole("dialog", { name: "Soru sor" });
    await pencere.getByLabel("Sorunuz").fill("Staj kaç iş günü sürüyor?");
    await pencere.getByRole("button", { name: "Gönder" }).click();
    await expect(pencere.getByText("Kaynak: Bölüm staj kuralları · 2. Süre ve gün sayımı")).toBeVisible();
    await expect(pencere.getByText(/20 iş günü/)).toBeVisible();
    await expect(pencere.getByText("Yapay zekâ cevabı, komisyon değiştirebilir veya onaylayabilir.")).toBeVisible();
    await yatayKaydirmaYok(page);
    await page.keyboard.press("Escape");
    await expect(pencere).toBeHidden();

    await page.goto("/soru-sor");
    await page.getByLabel("Sorunuz").fill("Yarın Balıkesir'de hava nasıl olacak?");
    await page.getByRole("button", { name: "Gönder" }).click();
    await expect(page.getByText("Bu soru stajla ilgili görünmüyor")).toBeVisible();
    await expect(page.getByText(/yalnızca staj sorularını cevaplar/)).toBeVisible();
    await expect(page.getByText(/^Kaynak:/)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Komisyona ilet" })).toHaveCount(0);
    await yatayKaydirmaYok(page);
  });

  test("öğrenci: kaynakta olmayan soru komisyona düşüyor; yapay zekâ cevabını komisyona iletebiliyor", async ({ browser }) => {
    soranOgrenci = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await girisYap(soranOgrenci, "ogrenci7@ornek.test");
    await soranOgrenci.goto("/soru-sor");
    await soranOgrenci.getByLabel("Sorunuz").fill(YEMEK_SORUSU);
    await soranOgrenci.getByRole("button", { name: "Gönder" }).click();
    await expect(soranOgrenci.getByText("Sorunuz komisyona iletildi.")).toBeVisible();
    const sorularim = soranOgrenci.getByRole("region", { name: "Sorularım" });
    await expect(sorularim.getByText(YEMEK_SORUSU)).toBeVisible();
    await expect(sorularim.getByText("Komisyonda")).toBeVisible();

    // Yapay zekâ cevabı tatmin etmezse öğrenci soruyu komisyona iletir
    await soranOgrenci.getByLabel("Sorunuz").fill(CUMARTESI_SORUSU);
    await soranOgrenci.getByRole("button", { name: "Gönder" }).click();
    const akis = soranOgrenci.getByRole("list", { name: "Sorduğunuz sorular" });
    await expect(akis.getByText("Yapay zekâ cevabı, komisyon değiştirebilir veya onaylayabilir.")).toBeVisible();
    await akis.getByRole("button", { name: "Komisyona ilet" }).click();
    await expect(akis.getByText("Sorunuz komisyona iletildi.")).toHaveCount(2);
    await expect(soranOgrenci.getByRole("button", { name: "Komisyona ilet" })).toHaveCount(0);
    await yatayKaydirmaYok(soranOgrenci);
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

  test("komisyona düşen soruyu cevaplıyor; ikinci öğrenci aynı soruda onaylı cevabı görüyor", async ({ browser }) => {
    await page.getByRole("link", { name: "Sorular", exact: true }).click();
    await expect(page.getByRole("heading", { name: /soru cevabınızı bekliyor/, level: 1 })).toBeVisible();
    const kart = page.getByRole("listitem").filter({ hasText: YEMEK_SORUSU });
    await expect(kart.getByText(/Melis Kurgu/)).toBeVisible();
    await kart.getByLabel("Cevabınız", { exact: true }).fill(YEMEK_CEVABI);
    await kart.getByRole("button", { name: "Cevabı gönder" }).click();
    await expect(page.getByText("Cevap kaydedildi ve yayımlandı.")).toBeVisible();
    // Öğrencinin ilettiği soru da bekleyenlerde, yapay zekâ cevabıyla
    const iletilen = page.getByRole("listitem").filter({ hasText: CUMARTESI_SORUSU });
    await expect(iletilen.getByText(/Neden komisyona düştü: Öğrenci gösterilen cevaptan tatmin olmadı/)).toBeVisible();
    await yatayKaydirmaYok(page);
    await page.getByRole("button", { name: /^Onaylı cevaplar/ }).click();
    await expect(page.getByRole("listitem").filter({ hasText: YEMEK_SORUSU }).getByText(YEMEK_CEVABI)).toBeVisible();

    // Soran öğrenci cevabı Sorularım'da görür
    await soranOgrenci.reload();
    const sorularim = soranOgrenci.getByRole("region", { name: "Sorularım" });
    await expect(sorularim.getByText(YEMEK_CEVABI)).toBeVisible();
    await expect(sorularim.getByText("Komisyon cevapladı")).toBeVisible();
    await soranOgrenci.close();

    // İkinci öğrenci aynı soruyu sorunca komisyonun onaylı cevabı gelir; cevap herkese açık listede de var
    const ikinci = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await girisYap(ikinci, "ogrenci16@ornek.test");
    await ikinci.goto("/soru-sor");
    const liste = ikinci.getByRole("region", { name: "Komisyonun cevapladığı sorular" });
    await liste.getByText(YEMEK_SORUSU).click();
    await expect(liste.getByText(YEMEK_CEVABI)).toBeVisible();
    await ikinci.getByLabel("Sorunuz").fill(YEMEK_SORUSU);
    await ikinci.getByRole("button", { name: "Gönder" }).click();
    const akis = ikinci.getByRole("list", { name: "Sorduğunuz sorular" });
    await expect(akis.getByText("Komisyonun onaylı cevabı")).toBeVisible();
    await expect(akis.getByText(YEMEK_CEVABI)).toBeVisible();
    await expect(akis.getByText("Yapay zekâ cevabı, komisyon değiştirebilir veya onaylayabilir.")).toHaveCount(0);
    await yatayKaydirmaYok(ikinci);
    await ikinci.close();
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
    await expect(misafir.getByText(/güz yarıyılı başladıktan sonra 45 gün/)).toBeVisible();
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

  test("panelden test e-postası gönderiyor; e-posta posta kutusuna düşüyor", async ({ request }) => {
    await page.getByRole("link", { name: "Yönetim paneli" }).click();
    const bolum = page.getByRole("region", { name: "E-posta ayarlarını dene" });
    await bolum.getByRole("button", { name: "Test e-postası gönder" }).click();
    await expect(bolum.getByText("Deneme e-postası gönderildi.")).toBeVisible();
    await expect(bolum.getByText(/Alıcı: baskan@ornek.test · Yöntem: SMTP mailpit-e2e:1025/)).toBeVisible();
    await expect.poll(async () => (await postalar(request, "baskan@ornek.test")).map((p) => p.konu))
      .toContain("Staj Yönetim Sistemi deneme e-postası");
  });

  test("panelde yapay zekâ sağlayıcısı görünüyor; bağlantı denemesi sonucu gösteriyor", async () => {
    await page.getByRole("link", { name: "Yönetim paneli" }).click();
    const bolum = page.getByRole("region", { name: "Yapay zekâ" });
    await expect(bolum.getByText("Sahte (deneme, dışarıya istek gitmez)")).toBeVisible();
    await bolum.getByRole("button", { name: "Bağlantıyı dene" }).click();
    await expect(bolum.getByText("Bağlantı çalışıyor")).toBeVisible();
    await expect(bolum.getByText(/Model cevap verdi/)).toBeVisible();
    // Sonuç gelince düğmede dönen simge kalmaz
    await expect(bolum.getByRole("button", { name: "Bağlantıyı dene" }).locator(".donuyor")).toHaveCount(0);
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
  // Bildirim ayarları menüdeki "Bildirimler" sayfasında
  await page.getByRole("region", { name: "İletişim" }).getByRole("link", { name: /Bildirim ayarları/ }).click();
  await expect(page.getByRole("heading", { name: "Bildirimler", level: 1 })).toBeVisible();
  await expect(page.getByText(`Bütün mesajlar ${OGRENCI} adresine gönderilir.`)).toBeVisible();
  const iletisim = page.getByRole("region", { name: "Telegram" });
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
  await page.getByRole("link", { name: "Başvurum" }).click();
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
  await page.goto("/bildirimler");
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

test.describe("staj sonu (telefon genişliğinde)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test.afterAll(async ({ request }) => {
    await bugunuAyarla(request, "2027-06-01");
  });

  test("öğrenci defteri ve vlogu yüklüyor, komisyon sicil fişini alıp stajı kapatıyor, danışman OBS'ye işliyor", async ({ page, browser, request }) => {
    // 01'in stajı (5 Temmuz - 2 Ağustos 2027) bitti; zamanlayıcı turu "Belgeler bekleniyor"a alır
    await bugunuAyarla(request, "2027-08-03");
    await bildirimTuru(request);

    await girisYap(page, "ogrenci1@ornek.test");
    await expect(page.getByRole("heading", { name: "Stajınız bitti; staj sonu belgelerini teslim edin" })).toBeVisible();
    await page.getByRole("link", { name: "Staj sonu belgeleri" }).click();
    await expect(page).toHaveURL(/\/basvurum\/staj-sonu$/);
    await expect(page.getByRole("heading", { name: "Stajınız bitti, 3 belgeniz kaldı" })).toBeVisible();
    // Son gün panelden gelir (önceki senaryo teslim süresini değiştirdi); kalan gün sistemin bugününden
    await expect(page.getByText(/^Son gün \d+ \S+ 2027 \S+, \d+ gününüz var\.$/)).toBeVisible();

    await yukle(page, "Staj defteri", "Staj defteri PDF dosyası seç", "staj_sonu/defter_01_hatasiz.pdf");
    await expect(kart(page, "Staj defteri").getByText("Tamam", { exact: true })).toBeVisible();
    await expect(kart(page, "Staj defteri").getByText("(22 sayfa)")).toBeVisible();
    await kart(page, "Vlog").getByLabel("Video bağlantısı").fill("https://video.ornek.test/izle/deniz-staj");
    await kart(page, "Vlog").getByRole("button", { name: "Bağlantıyı kaydet" }).click();
    await expect(kart(page, "Vlog").getByText("Tamam", { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Stajınız bitti, 1 belgeniz kaldı" })).toBeVisible();
    await expect(kart(page, "Sicil fişi").getByText("Teslim edilmedi")).toBeVisible();
    await yatayKaydirmaYok(page);

    // Komisyon başkanı zarfı teslim alır, sicil fişini yükler; ortalama ve geçme sınırı görünür
    const baskan = await browser.newPage();
    await hocaGirisi(baskan, "baskan@ornek.test");
    await baskan.getByRole("button", { name: /^Hepsi/ }).click();
    await baskan.getByRole("link", { name: "Deniz Uydurma başvurusunu incele" }).first().click();
    const stajSonu = kart(baskan, "Staj sonu");
    await expect(stajSonu.getByRole("link", { name: /Defteri aç \(22 sayfa, 20 staj günü\)/ })).toBeVisible();
    await expect(stajSonu.getByLabel("Zarfın teslim alındığı gün")).toHaveValue("2027-08-03");
    await stajSonu.getByRole("button", { name: "Teslim alındı" }).click();
    await expect(stajSonu.getByText("Zarf 3 Ağustos 2027 günü teslim alındı.")).toBeVisible();
    await yukle(baskan, "Sicil fişi", "Sicil fişini yükle", "staj_sonu/sicil_01_hatasiz.pdf");
    await expect(stajSonu.getByText(/Ortalama 3,6 \(A=4, B=3, C=2, D=1\); geçme sınırı 2\. Sınırın üstünde\./)).toBeVisible();

    // Belgeler tamam: komisyon stajı başarılı olarak kapatır
    await expect(stajSonu.getByLabel("Kabul edilen iş günü")).toHaveValue("20");
    await stajSonu.getByRole("button", { name: "Stajı kapat" }).click();
    await baskan.getByRole("dialog").getByRole("button", { name: "Stajı kapat" }).click();
    await expect(stajSonu.getByText("Staj başarılı: 20 iş günü kabul edildi")).toBeVisible();
    await expect(stajSonu.getByRole("button", { name: "Stajı kapat" })).toHaveCount(0);
    await baskan.close();

    // Öğrenci sonucu görür; sicil fişinin içeriği gösterilmez
    await page.reload();
    await expect(page.getByRole("heading", { name: "Stajınız başarıyla tamamlandı" })).toBeVisible();
    await expect(page.getByText("Staj komisyonu stajınızı 20 iş günü olarak kabul etti.")).toBeVisible();
    await expect(kart(page, "Sicil fişi").getByText("Komisyona ulaştı")).toBeVisible();
    await expect(page.getByText("Ortalama")).toHaveCount(0);
    await yatayKaydirmaYok(page);

    // Danışman başarılı stajı görür ve OBS'ye işlendi der
    const danisman = await browser.newPage();
    await hocaGirisi(danisman, "danisman@ornek.test");
    await danisman.getByRole("button", { name: /^Hepsi/ }).click();
    await danisman.getByRole("link", { name: "Deniz Uydurma başvurusunu incele" }).first().click();
    await expect(danisman.getByText("iş günü kabul edildi.")).toBeVisible();
    await danisman.getByRole("button", { name: "OBS'ye işlendi" }).click();
    await expect(danisman.getByText(/OBS'ye işlendi: Danışman Hoca \(deneme\)/)).toBeVisible();
    await danisman.close();
  });
});

test("kişisel e-posta: öğrenci kodu kişisel adresine ister, başvurusu komisyonda etiketli görünür", async ({ page, browser, request }) => {
  // Uydurma, kayıtlı olmayan numara ve uydurma kişisel adres; posta mailpit-e2e'ye düşer, dışarı çıkmaz
  const NUMARA = "202313709090";
  const KISISEL = "kisisel.uydurma@example.com";
  await page.goto("/giris");
  // Uyarı: okul e-postası Gereksiz'e düşebilir; gelmezse kişisel e-posta
  await expect(page.getByText("Hiç gelmezse kişisel e-postanızı seçin.", { exact: false })).toBeVisible();
  const form = page.locator("form");
  const kutular = form.getByRole("textbox");
  const yer = page.getByRole("radiogroup", { name: "Kod nereye gelsin?" });
  const okul = yer.getByRole("radio", { name: "Okul e-postam" });
  const kisisel = yer.getByRole("radio", { name: "Kişisel e-postam" });
  // Tek kutu: okulda numara ve sabit "@ogr..." eki
  await expect(okul).toBeChecked();                                                     // varsayılan
  await expect(kutular).toHaveCount(1);
  const okulKutusu = page.getByLabel("Okul e-postanız");
  await expect(okulKutusu).toHaveAttribute("inputmode", "numeric");
  await expect(form.getByText("@ogr.balikesir.edu.tr", { exact: true })).toBeVisible();
  await okulKutusu.fill("12ab34");
  await expect(okulKutusu).toHaveValue("1234");                                         // yalnız rakam
  // Görünen kutu: okulda ekli çerçeve, kişiselde girdinin kendisi
  const gorunenKutu = page.locator(".tek-kutu .ekli-girdi, .tek-kutu input[type=email]");
  const ilk = (await gorunenKutu.boundingBox())!;
  // Ok tuşlarıyla seçilir, odak grupta kalır; kutu temizlenir, yeri ve yüksekliği değişmez
  await okul.focus();
  await page.keyboard.press("ArrowRight");
  await expect(kisisel).toBeChecked();
  await expect(kisisel).toBeFocused();
  const kisiselKutu = page.getByLabel("Kişisel e-postanız");
  await expect(kisiselKutu).toHaveValue("");
  await expect(kisiselKutu).toHaveAttribute("type", "email");
  await expect(kutular).toHaveCount(1);
  const ikinciKutu = (await gorunenKutu.boundingBox())!;
  expect([ikinciKutu.y, ikinciKutu.height]).toEqual([ilk.y, ilk.height]);
  await page.keyboard.press("ArrowLeft");
  await expect(okul).toBeChecked();
  // Tıklayınca odak kutuya geçer
  await kisisel.click();
  await expect(kisiselKutu).toBeFocused();
  await kisiselKutu.fill(KISISEL);
  await page.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  // Adres henüz bağlı değil: kutunun yerinde numara adımı, yine tek kutu
  await expect(page.getByText("Bu e-posta henüz bir numaraya bağlı değil. Öğrenci numaranızı yazın.")).toBeVisible();
  await expect(kutular).toHaveCount(1);
  await expect(yer).toHaveCount(0);
  // Geri dönülebilir; adres kutuda durur
  await page.getByRole("button", { name: "Geri" }).click();
  await expect(kisiselKutu).toHaveValue(KISISEL);
  await page.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  await page.getByLabel("Öğrenci numarası").fill(NUMARA);
  await page.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  await expect(page.getByRole("status").filter({ hasText: `Kodu ${KISISEL} adresine gönderdik.` })).toBeVisible();
  // Kod kişisel adrese gitti (giriş kodu postası)
  await expect.poll(async () => {
    const liste = await (await request.get(`${process.env.POSTA_KUTUSU ?? "http://localhost:8026"}/api/v1/messages?limit=200`)).json();
    return liste.messages.some((m: { Subject: string; To: { Address: string }[] }) =>
      m.Subject === "Staj sistemi giriş kodunuz" && m.To[0]?.Address === KISISEL);
  }, { message: "giriş kodu kişisel adrese gitmeli" }).toBe(true);
  await page.getByLabel("6 haneli kod").fill("246810");
  await page.getByRole("button", { name: "Giriş yap" }).click();

  // İlk giriş: profil
  await expect(page.getByRole("heading", { name: "İlk giriş" })).toBeVisible();
  await page.getByLabel("Ad soyad").fill("Kişisel Uydurmaoğlu");
  await page.getByLabel("Öğrenci numarası").fill(NUMARA);
  await page.getByLabel("Cep telefonu").fill("0555 000 00 90");
  await page.getByRole("button", { name: "Kaydet ve devam et" }).click();
  await page.goto("/basvurum");
  await gunleriSec(page, "12 Temmuz", false);

  // Sonraki giriş: yalnız kişisel e-postayla (numara sorulmaz; büyük harfle yazılsa da olur)
  const ikinci = await browser.newPage();
  await ikinci.goto("/giris");
  await ikinci.getByRole("radio", { name: "Kişisel e-postam" }).click();
  await ikinci.getByLabel("Kişisel e-postanız").fill(KISISEL.toUpperCase());
  await ikinci.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  await expect(ikinci.getByRole("status").filter({ hasText: `Kodu ${KISISEL} adresine gönderdik.` })).toBeVisible();
  await ikinci.getByLabel("6 haneli kod").fill("246810");
  await ikinci.getByRole("button", { name: "Giriş yap" }).click();
  await expect(ikinci).not.toHaveURL(/\/giris/);
  await expect(ikinci.getByRole("heading", { name: "İlk giriş" })).toHaveCount(0);
  await ikinci.close();

  // Komisyon: başvuru "Öğrencide", sakin etiketle; inceleme ekranında da var
  const baskan = await browser.newPage();
  await hocaGirisi(baskan, "baskan@ornek.test");
  await baskan.getByRole("button", { name: /^Öğrencide/ }).click();
  const satir = baskan.getByRole("row").filter({ hasText: "Kişisel Uydurmaoğlu" });
  await expect(satir.getByText("Okul e-postası doğrulanmadı")).toBeVisible();
  await expect(baskan.getByRole("row").filter({ hasText: "Deniz Uydurma" }).getByText("Okul e-postası doğrulanmadı")).toHaveCount(0);
  await baskan.getByRole("link", { name: "Kişisel Uydurmaoğlu başvurusunu incele" }).click();
  await expect(baskan.getByText("Okul e-postası doğrulanmadı")).toBeVisible();
  await expect(baskan.getByText(`Öğrenci yalnızca kişisel e-postasıyla giriş yaptı (${KISISEL}).`)).toBeVisible();
  await yatayKaydirmaYok(baskan);

  // Yönetim paneli: başkan hesaba bağlı kişisel e-postayı görür
  await baskan.getByRole("link", { name: "Yönetim paneli" }).click();
  const kart_ = baskan.getByRole("region", { name: "Öğrenci girişi", exact: true });
  await expect(kart_.getByRole("switch", { name: /Kişisel e-postayla öğrenci girişi/ })).toBeChecked();
  await kart_.getByLabel("Öğrenci numarası").fill(NUMARA);
  await kart_.getByRole("button", { name: "Hesabı göster" }).click();
  const kisiselSatir = kart_.locator("dd").filter({ hasText: KISISEL });
  await expect(kisiselSatir).toBeVisible();
  await expect(kart_.getByText("Doğrulanmadı", { exact: true })).toBeVisible();
  // Başkan kişisel e-postayı sıfırlar (onay penceresiyle)
  await kisiselSatir.getByRole("button", { name: "Kişisel e-postayı sıfırla" }).click();
  await baskan.getByRole("dialog").getByRole("button", { name: "Sıfırla" }).click();
  await expect(kart_.getByText("Bağlı değil")).toBeVisible();
  await expect(kart_.getByText("Kişisel e-posta kaldırıldı.", { exact: false })).toBeVisible();
  await yatayKaydirmaYok(baskan);
  await baskan.close();
});

test("personel kişisel e-postası: başkan panelden ekler, hoca bu adresle girer ve kod oraya gider", async ({ page, browser, request }) => {
  // Uydurma adres; posta mailpit-e2e'ye düşer, dışarı çıkmaz
  const KISISEL = "danisman.uydurma@example.com";
  await hocaGirisi(page, "baskan@ornek.test");
  await page.getByRole("link", { name: "Yönetim paneli" }).click();
  const kart_ = page.getByRole("region", { name: "Personel e-postaları" });
  const satir = kart_.getByRole("listitem", { name: "Danışman Hoca (deneme)" });
  await expect(satir.getByText("Kurum: danisman@ornek.test")).toBeVisible();
  await expect(satir.getByText("Eklenmedi")).toBeVisible();
  await satir.getByRole("button", { name: "Danışman Hoca (deneme) kişisel e-postasını değiştir" }).click();
  await satir.getByRole("textbox", { name: "Kişisel e-posta" }).fill("Danisman.Uydurma@Example.com");
  await satir.getByRole("button", { name: "Kaydet" }).click();
  // Onay penceresi değişikliği gösterir
  const pencere = page.getByRole("dialog");
  await expect(pencere.getByText(`kişisel e-posta yok → ${KISISEL}`, { exact: false })).toBeVisible();
  await pencere.getByRole("button", { name: "Kaydet" }).click();
  await expect(satir.getByText(`Kişisel: ${KISISEL}`)).toBeVisible();
  await expect(kart_.getByText(`artık ${KISISEL} adresiyle de girebilir`, { exact: false })).toBeVisible();
  await yatayKaydirmaYok(page);

  // Hoca giriş ekranına kişisel adresini (büyük harfle) yazar; kod bu adrese gider
  const hoca = await browser.newPage();
  await hoca.goto("/giris");
  await hoca.getByLabel("Akademik / İdari personel", { exact: true }).check();
  // Öğrenci sekmesiyle aynı düzen: tek kutu, altında "Kod nereye gelsin?" (varsayılan kurum), sabit ek
  const segment = hoca.getByRole("radiogroup", { name: "Kod nereye gelsin?" });
  const kurumSecimi = segment.getByRole("radio", { name: "Kurum e-postam" });
  const kisiselSecimi = segment.getByRole("radio", { name: "Kişisel e-postam" });
  await expect(kurumSecimi).toHaveAttribute("aria-checked", "true");
  const kurumKutusu = hoca.getByLabel("Kurum e-postanız");
  await expect(kurumKutusu).toBeFocused();
  await expect(kurumKutusu).toHaveAttribute("placeholder", "ad.soyad");
  await expect(hoca.getByText("@balikesir.edu.tr", { exact: true })).toBeVisible();
  await expect(hoca.getByText("Hesabınızda kayıtlı kurum ya da kişisel e-posta.")).toHaveCount(0);
  // Görünen kutu: kurumda ekli çerçeve, kişiselde girdinin kendisi
  const gorunenKutu = hoca.locator(".tek-kutu .ekli-girdi, .tek-kutu input[type=email]");
  const kurumKutusuYeri = (await gorunenKutu.boundingBox())!;
  // Tam adres yapıştırılırsa ek ayıklanır
  await kurumKutusu.fill("Ad.Soyad@Balikesir.edu.tr");
  await expect(kurumKutusu).toHaveValue("Ad.Soyad");
  // Ok tuşu seçimi değiştirir, odak grupta kalır; seçim değişince kutu temizlenir
  await kurumSecimi.focus();
  await hoca.keyboard.press("ArrowRight");
  await expect(kisiselSecimi).toHaveAttribute("aria-checked", "true");
  await expect(kisiselSecimi).toBeFocused();
  const kutu = hoca.getByLabel("Kişisel e-postanız");
  await expect(kutu).toHaveValue("");
  await expect(kutu).toHaveAttribute("type", "email");
  await expect(hoca.getByText("@balikesir.edu.tr", { exact: true })).toHaveCount(0);
  // Kutunun yeri ve yüksekliği değişmez
  const kutuYeri = (await gorunenKutu.boundingBox())!;
  expect([kutuYeri.y, kutuYeri.height]).toEqual([kurumKutusuYeri.y, kurumKutusuYeri.height]);
  // Tıklamayla seçince odak kutuya geçer
  await kurumSecimi.click();
  await expect(kurumKutusu).toBeFocused();
  await kisiselSecimi.click();
  await expect(kutu).toBeFocused();
  await expect(hoca.getByText("Gelen kutunuzda görünmüyorsa Gereksiz klasörünü kontrol edin.", { exact: false })).toBeVisible();
  await kutu.fill(KISISEL.toUpperCase());
  await hoca.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  await expect(hoca.getByRole("status").filter({ hasText: `Kodu ${KISISEL} adresine gönderdik.` })).toBeVisible();
  // Kod kişisel adrese gitti (giriş kodu postaları postalar() yardımcısında sayılmaz; doğrudan posta kutusuna bakılır)
  await expect.poll(async () => {
    const liste = await (await request.get(`${process.env.POSTA_KUTUSU ?? "http://localhost:8026"}/api/v1/messages?limit=200`)).json();
    return liste.messages.some((m: { Subject: string; To: { Address: string }[] }) =>
      m.Subject === "Staj sistemi giriş kodunuz" && m.To[0]?.Address === KISISEL);
  }, { message: "giriş kodu personelin kişisel adresine gitmeli" }).toBe(true);
  await hoca.getByLabel("6 haneli kod").fill("246810");
  await hoca.getByRole("button", { name: "Giriş yap" }).click();
  await expect(hoca).toHaveURL(/\/hoca\/basvurular$/);
  await hoca.close();

  // Kayıtlı olmayan okul dışı adres: bugünkü gibi reddedilir
  const yabanci = await browser.newPage();
  await yabanci.goto("/giris");
  await personelEpostasiYaz(yabanci, "kimse.uydurma@example.com");
  await yabanci.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  await expect(yabanci.getByText("Okul e-posta adresinizle giriş yapın. Öğrenciyseniz öğrenci numaranızla girin.")).toBeVisible();
  await yabanci.close();

  // Kurum seçiliyken gönderilen adres: yazılan + "@balikesir.edu.tr" (kayıtsız uydurma adres; kod üretilmez)
  const kurumlu = await browser.newPage();
  await kurumlu.goto("/giris");
  await personelEpostasiYaz(kurumlu, "kimse.uydurma@balikesir.edu.tr");
  const istek = kurumlu.waitForRequest((r) => r.url().endsWith("/api/giris/kod-iste"));
  await kurumlu.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
  expect((await istek).postDataJSON()).toEqual({ eposta: "kimse.uydurma@balikesir.edu.tr" });
  await kurumlu.close();
});

test("Bilgilerim: öğrenci adını düzeltir, indirdiği formu yeniden indirmesi gerektiğini görür", async ({ page }) => {
  await girisYap(page, "ogrenci6@ornek.test");
  await gunleriSec(page, "19 Temmuz", false);
  await formuIndir(page, "EK-1_06_kase_yok.pdf");

  // Kişi kartından Bilgilerim açılır; numara ve okul e-postası salt okunur
  await page.getByRole("navigation", { name: "Ana menü" }).getByRole("link", { name: /Kaan Sahteoğlu/ }).click();
  await expect(page).toHaveURL(/\/bilgilerim$/);
  await expect(page.getByRole("heading", { name: "Bilgilerim" })).toBeVisible();
  const hesap = page.getByRole("region", { name: "Hesap", exact: true });
  await expect(hesap.getByText("ogrenci6@ornek.test", { exact: true })).toBeVisible();
  await expect(hesap.getByText("202313709006", { exact: true })).toBeVisible();

  // Biçim hatası: tek sözcük
  const ad = page.getByRole("textbox", { name: "Ad soyad", exact: true });
  await ad.fill("Kaan");
  await page.getByRole("button", { name: "Kaydet" }).click();
  await expect(page.getByText(/Ad soyad yalnızca harf ve boşluktan oluşmalı/)).toBeVisible();

  await ad.fill("Kaan Düzeltmeoğlu");
  await page.getByRole("button", { name: "Kaydet" }).click();
  await expect(page.getByText("Bilgileriniz kaydedildi; formu yeniden indirmeniz gerekiyor")).toBeVisible();
  await expect(page.getByText(/EK-1 formunu yeniden indirip imzalatın/)).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Ana menü" }).getByText("Kaan Düzeltmeoğlu")).toBeVisible();
  await yatayKaydirmaYok(page);

  // Formlar ekranında da var olan uyarı ve yeni ad
  await page.getByRole("link", { name: "Formlara git" }).click();
  await expect(page).toHaveURL(/\/basvurum\/formlar$/);
  await expect(page.getByText("Bilgiler değişti; formu yeniden indirip imzalatmanız gerekiyor").first()).toBeVisible();
  await expect(page.getByRole("group", { name: "Öğrencinin", exact: true }).getByRole("textbox", { name: "Adı soyadı" }))
    .toHaveValue("Kaan Düzeltmeoğlu");
});
