// Senaryoların ortak adımları. Bütün hesaplar ve belgeler uydurmadır (ornek_formlar/).
import fs from "node:fs";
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
  await page.getByLabel("Okul e-postanız").fill(ogrenciNo(eposta));
  await page.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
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
  await expect(page.getByRole("heading", { name: "Staj günlerinizi seçin" })).toBeVisible();
  await page.getByRole("button", { name: baslangic, exact: true }).click();
  await expect(page.getByRole("button", { name: baslangic, exact: true })).toHaveAttribute("aria-pressed", "true");
  if (cumartesi) await page.getByLabel("İşyerim cumartesi de çalışıyor").check();
  await expect(page.getByText("Stajınızın son günü")).toBeVisible();
  await yatayKaydirmaYok(page);
  await page.getByRole("button", { name: "Günleri kaydet" }).click();
  await expect(page).toHaveURL(/\/basvurum\/belgeler$/);
}

/** Belge kartı (EK-1 kabul formu, EK-2 ücret formu). */
export const kart = (page: Page, ad: string) => page.getByRole("region", { name: ad });

// --- sistemde doldurulan formlar ---------------------------------------------------------

type Alan = { durum: string; deger: string | null };
type OrnekForm = { dosya: string; belge: string; alanlar?: Record<string, Alan>; girilen?: Record<string, string | null> };
const BEKLENEN = JSON.parse(fs.readFileSync(path.join(ORNEK_FORMLAR, "beklenen.json"), "utf-8"));

/** Öğrencinin formda kendisinin yazdığı alanlar (hesaptan, staj günlerinden ve EK-1'den gelenler hariç). */
const OGRENCI_ALANLARI: Record<string, string[]> = {
  "EK-1": ["tc_kimlik_no", "uyruk", "dogum_tarihi", "onceki_stajlar", "telefon", "isyeri_adi", "faaliyet_alani",
    "isyeri_telefon", "faks", "isyeri_eposta", "calisan_sayisi", "muhendis_sayisi", "muhendis_alani", "yurt_disi",
    "ucret_aliyor_mu", "yetkili_ad", "yetkili_unvan", "yetkili_eposta", "yetkili_telefon"],
  "EK-2": ["vergi_no", "sgk_no", "vergi_dairesi", "firma_telefon", "firma_faks", "firma_adresi", "banka_sube", "iban",
    "ucret"],
};

export function ornekForm(dosya: string): OrnekForm {
  const form = [...BEKLENEN.formlar, ...(BEKLENEN.sistemden ?? [])].find((f: OrnekForm) => f.dosya === dosya);
  if (!form) throw new Error(`${dosya} beklenen.json'da yok`);
  return form;
}

/**
 * Örnek formdaki bilgiler, öğrencinin Formlar ekranında yazacağı biçimde. Sistemden indirilmiş
 * örneklerde "girilen" kullanılır; eski (elle doldurulmuş) örneklerde formda yazanlardan çıkarılır.
 * Formda boş kalan zorunlu bilgi (ör. doğum tarihi) için öğrenci sistemde bir değer yazmış sayılır:
 * belge yüklenince o alan "belgede boş" diye tutmaz.
 */
export function girilenler(dosya: string, degistir: Record<string, string> = {}): Record<string, string> {
  const form = ornekForm(dosya);
  const tur = form.belge === "EK-2" ? "EK-2" : "EK-1";
  const kaynak: Record<string, string> = {};
  if (form.girilen) {
    for (const [k, v] of Object.entries(form.girilen)) kaynak[k] = v ?? "";
  } else {
    for (const [k, a] of Object.entries(form.alanlar ?? {})) kaynak[k] = a.durum === "dolu" ? a.deger ?? "" : "";
    const m = /^(\d+)\s*\((.*)\)$/.exec(kaynak.muhendis_sayisi_alani ?? "");
    kaynak.muhendis_sayisi = m ? m[1] : kaynak.muhendis_sayisi_alani ?? "";
    kaynak.muhendis_alani = m ? m[2] : "";
    if (!kaynak.dogum_tarihi) kaynak.dogum_tarihi = "2005-01-01";
  }
  return { ...Object.fromEntries(OGRENCI_ALANLARI[tur].map((k) => [k, kaynak[k] ?? ""])), ...degistir };
}

/** EK-1'de öğrencinin yazdığı alanlar: ekrandaki bölümü ve etiketi. Evet/Hayır soruları kendi grubundadır. */
const EK1_EKRANDA: Record<string, [string, string]> = {
  tc_kimlik_no: ["Öğrencinin", "T.C. kimlik no"], uyruk: ["Öğrencinin", "Uyruğu"],
  dogum_tarihi: ["Öğrencinin", "Doğum tarihi"],
  onceki_stajlar: ["Öğrencinin", "Daha önce kabul edilen staj gün sayıları ve türleri"],
  telefon: ["Öğrencinin", "Telefon no"], isyeri_adi: ["Staj yapılan yerin", "Adı"],
  faaliyet_alani: ["Staj yapılan yerin", "Faaliyet alanı"], isyeri_telefon: ["Staj yapılan yerin", "Telefon no"],
  faks: ["Staj yapılan yerin", "Faks no"], isyeri_eposta: ["Staj yapılan yerin", "E-posta adresi"],
  calisan_sayisi: ["Staj yapılan yerin", "Çalışan sayısı"], muhendis_sayisi: ["Staj yapılan yerin", "Mühendis sayısı"],
  muhendis_alani: ["Staj yapılan yerin", "Mühendislerin alanı"],
  yetkili_ad: ["İşveren veya yetkilinin", "Adı soyadı"], yetkili_unvan: ["İşveren veya yetkilinin", "Görev unvanı"],
  yetkili_eposta: ["İşveren veya yetkilinin", "E-posta adresi"], yetkili_telefon: ["İşveren veya yetkilinin", "Telefon no"],
};
const EH_SORULARI: Record<string, string> = { yurt_disi: "Yurt dışı stajı mı?", ucret_aliyor_mu: "Ücret alıyor mu?" };
const kacis = (t: string) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Formlar ekranı bölüm bölüm ilerler: soldaki menüden bölüme geçer (zaten açıksa bir şey yapmaz). */
export async function bolumeGec(page: Page, bolum: string) {
  const grup = page.getByRole("group", { name: bolum, exact: true });
  if (await grup.isVisible()) return;
  await page.getByRole("navigation", { name: "Form bölümleri" })
    .getByRole("button", { name: new RegExp(`^${kacis(bolum)}`) }).click();
  await expect(grup).toBeVisible();
}

/** Formlar ekranındaki bir EK-1 alanının girdisi; önce alanın bölümüne geçilir. */
export async function ek1Girdisi(page: Page, anahtar: string) {
  const [bolum, etiket] = EK1_EKRANDA[anahtar];
  await bolumeGec(page, bolum);
  return page.getByRole("group", { name: bolum, exact: true })
    .getByRole("textbox", { name: new RegExp(`^${kacis(etiket)}( \\(boş bırakılabilir\\))?$`) });
}

/** EK-1'i Formlar ekranında klavyeyle doldurur (her alan yazılıp sonrakine geçilir). */
export async function ek1EkrandaDoldur(page: Page, degerler: Record<string, string>) {
  for (const [anahtar, deger] of Object.entries(degerler)) {
    if (!deger) continue;
    if (anahtar in EH_SORULARI) {
      await bolumeGec(page, "Staj yapılan yerin");
      await page.getByRole("group", { name: EH_SORULARI[anahtar] })
        .getByRole("radio", { name: deger === "E" ? "Evet" : "Hayır" }).check();
      continue;
    }
    const girdi = await ek1Girdisi(page, anahtar);
    await girdi.fill(deger);
    await girdi.press("Tab");
  }
}

/** Öğrencinin son başvurusunun numarası. */
export async function basvuruNo(page: Page): Promise<number> {
  const liste = await (await page.request.get("/api/basvurular")).json();
  return liste[liste.length - 1].id;
}

/**
 * Formu sistemde (API ile) doldurup indirir: yüklenecek belge bu sürüme bağlanır. Formlar ekranının
 * kendisi "sistemden" senaryosunda elle doldurulur; diğer senaryolarda bu kestirme kullanılır.
 */
export async function formuIndir(page: Page, dosya: string, degistir: Record<string, string> = {}) {
  const id = await basvuruNo(page);
  const tur = ornekForm(dosya).belge === "EK-2" ? "EK-2" : "EK-1";
  const kayit = await page.request.put(`/api/basvurular/${id}/formlar/${tur}`, { data: { degerler: girilenler(dosya, degistir) } });
  expect(kayit.ok(), await kayit.text()).toBe(true);
  const ekran = await (await page.request.get(`/api/basvurular/${id}/formlar/${tur}`)).json();
  expect(ekran.hatalar, `${dosya}: formda hatalı alan olmamalı`).toEqual({});
  const pdf = await page.request.get(`/api/basvurular/${id}/formlar/${tur}/pdf`);
  expect(pdf.ok(), await pdf.text()).toBe(true);
}

/** Kartın dosya seçme düğmesiyle belge yükler. */
export async function yukle(page: Page, kartAdi: string, dugme: string, dosya: string) {
  await kart(page, kartAdi).getByLabel(dugme).first().setInputFiles(ornek(dosya));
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
  await expect(page.getByRole("heading", { name: "Başvurunuz gönderildi" })).toBeVisible();
}

/**
 * Personel sekmesine e-postayı yazar. Kurum adresinde (@balikesir.edu.tr) "Kurum e-postam" kalır ve yalnız
 * ad.soyad kısmı yazılır; başka adreste (ör. uydurma @ornek.test hesapları) "Kişisel e-postam" seçilir.
 */
export async function personelEpostasiYaz(page: Page, eposta: string) {
  await page.getByLabel("Akademik / İdari personel", { exact: true }).check();
  const kurum = eposta.match(/^(.+)@balikesir\.edu\.tr$/i);
  if (kurum) {
    await page.getByLabel("Kurum e-postanız").fill(kurum[1]);
  } else {
    await page.getByRole("radio", { name: "Kişisel e-postam" }).click();
    await page.getByLabel("Kişisel e-postanız").fill(eposta);
  }
}

/** Öğretmen sekmesinden girer; hoca hesabı başvuru listesine gelir. */
export async function hocaGirisi(page: Page, eposta: string) {
  await page.goto("/giris");
  await personelEpostasiYaz(page, eposta);
  await page.getByRole("button", { name: "Doğrulama kodu gönder" }).click();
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
    if (m.Subject === "Staj sistemi giriş kodunuz" || m.To[0]?.Address !== alici) continue;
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
