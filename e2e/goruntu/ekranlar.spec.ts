// Ana ekranların görüntüleri: masaüstü (1440) ve telefon (390), açık ve koyu tema. Test değildir; arayüzü
// gözle karşılaştırmak için docs/arayuz/ altına PNG yazar (git'e girmez). Veri uydurma öğrencilerle (12, 15-17; 13 uçtan uca testlerden)
// API üzerinden hazırlanır; aynı ortamda ikinci kez çalışınca hazır veriyi kullanır.
import fs from "node:fs";
import path from "node:path";
import { expect, test, type APIRequestContext, type Browser, type BrowserContext } from "@playwright/test";
import { girilenler, ornek, ornekForm } from "../testler/yardimci";

const KLASOR = process.env.GORUNTU_KLASORU ?? "/arayuz";
const ASAMA = process.env.GORUNTU_ASAMA ?? "sonrasi";
const KOD = "246810";
const BOYUTLAR = { masaustu: { width: 1440, height: 900 }, telefon: { width: 390, height: 844 } } as const;
const TEMALAR = ["acik", "koyu"] as const;

type Oturum = { durum: Awaited<ReturnType<BrowserContext["storageState"]>> };

async function giris(browser: Browser, kimlik: { ogrenci_no?: string; eposta?: string }): Promise<Oturum> {
  const ctx = await browser.newContext();
  const istek = await ctx.request.post("/api/giris/kod-iste", { data: kimlik });
  expect([200, 429]).toContain(istek.status());
  const gir = await ctx.request.post("/api/giris/kod-gir", { data: { ...kimlik, kod: KOD } });
  expect(gir.ok(), await gir.text()).toBe(true);
  const durum = await ctx.storageState();
  await ctx.close();
  return { durum };
}

async function sonBasvuru(r: APIRequestContext): Promise<{ id: number } | undefined> {
  const liste = await (await r.get("/api/basvurular")).json();
  return liste.length ? liste[liste.length - 1] : undefined;
}

async function basvuruAc(r: APIRequestContext, baslangic: string, cumartesi = false) {
  const c = await r.post("/api/basvurular", { data: { staj_turu: "yaz", kacinci_staj: 1, baslangic, cumartesi } });
  expect(c.ok(), await c.text()).toBe(true);
  return (await c.json()).id as number;
}

async function formuIndir(r: APIRequestContext, id: number, dosya: string, degistir: Record<string, string> = {}) {
  const tur = ornekForm(dosya).belge === "EK-2" ? "EK-2" : "EK-1";
  expect((await r.put(`/api/basvurular/${id}/formlar/${tur}`, { data: { degerler: girilenler(dosya, degistir) } })).ok()).toBe(true);
  if (Object.keys(degistir).length === 0) expect((await r.get(`/api/basvurular/${id}/formlar/${tur}/pdf`)).ok()).toBe(true);
}

async function yukleVeBekle(r: APIRequestContext, id: number, dosya: string, tur = "EK-1") {
  const c = await r.post(`/api/basvurular/${id}/belgeler/${tur}`, {
    multipart: { dosya: { name: path.basename(dosya), mimeType: "application/pdf", buffer: fs.readFileSync(ornek(dosya)) } },
  });
  expect(c.ok(), await c.text()).toBe(true);
  await expect.poll(async () => (await (await r.get(`/api/basvurular/${id}`)).json()).belgeler[tur]?.okuma_durumu,
    { timeout: 60_000 }).toBe("okundu");
}

/** Oturumla (ya da oturumsuz) bir adresin dört görüntüsünü çeker. */
async function cek(browser: Browser, ad: string, adres: string, oturum?: Oturum, hazir?: string) {
  for (const [boyutAdi, boyut] of Object.entries(BOYUTLAR)) {
    for (const tema of TEMALAR) {
      const ctx = await browser.newContext({
        viewport: boyut, colorScheme: tema === "koyu" ? "dark" : "light", reducedMotion: "reduce",
        storageState: oturum?.durum,
      });
      const page = await ctx.newPage();
      await page.goto(adres);
      await page.waitForLoadState("networkidle");
      if (hazir) await page.getByText(hazir, { exact: false }).first().waitFor({ timeout: 15_000 }).catch(() => undefined);
      await page.waitForTimeout(400);
      await page.screenshot({ path: path.join(KLASOR, `${ASAMA}-${ad}-${boyutAdi}-${tema}.png`), fullPage: true });
      await ctx.close();
    }
  }
}

test("ekran görüntüleri", async ({ browser, playwright }) => {
  fs.mkdirSync(KLASOR, { recursive: true });
  const baseURL = test.info().project.use.baseURL;
  const istekci = async (o: Oturum) => playwright.request.newContext({ baseURL, storageState: o.durum });

  // Herkese açık
  await cek(browser, "01-giris", "/giris");
  await cek(browser, "02-portal", "/");

  // 15: başvurusu yok
  const bos = await giris(browser, { ogrenci_no: "202313709015" });
  await cek(browser, "03-ana-sayfa-bos", "/basvurum", bos);
  await cek(browser, "04-staj-gunleri", "/basvurum/staj-gunleri", bos, "son günü");

  // 16: form yarım, T.C. kimlik no hatalı
  const yarim = await giris(browser, { ogrenci_no: "202313709016" });
  const r16 = await istekci(yarim);
  if (!(await sonBasvuru(r16))) {
    const id = await basvuruAc(r16, "2027-07-05");
    await formuIndir(r16, id, "EK-1_01_hatasiz_ucretsiz.pdf", { tc_kimlik_no: "12345678901", yetkili_unvan: "" });
  }
  await cek(browser, "05-ana-sayfa-form", "/basvurum", yarim);
  await cek(browser, "06-formlar", "/basvurum/formlar", yarim, "T.C.");

  // 17: belgedeki başlangıç günü sistemdekiyle tutmuyor (örnek 18 salı başlıyor, sistemde pazartesi)
  const tutmuyor = await giris(browser, { ogrenci_no: "202313709017" });
  const r17 = await istekci(tutmuyor);
  if (!(await sonBasvuru(r17))) {
    const id = await basvuruAc(r17, "2027-07-05");
    await formuIndir(r17, id, "EK-1_18_izinsiz_sali_baslangici.pdf");
    await yukleVeBekle(r17, id, "EK-1_18_izinsiz_sali_baslangici.pdf");
  }
  await cek(browser, "07-belgeler-tutmuyor", "/basvurum/belgeler", tutmuyor, "Sistemde");
  await cek(browser, "08-ana-sayfa-sorun", "/basvurum", tutmuyor);

  // 12: ücretli staj, EK-1 ve EK-2 tamam, EK-3 onayı bekliyor (sistemden indirilmiş örnek 32)
  const ek3 = await giris(browser, { ogrenci_no: "202313709012" });
  const r12 = await istekci(ek3);
  if (!(await sonBasvuru(r12))) {
    const id = await basvuruAc(r12, "2027-07-12", true);
    await formuIndir(r12, id, "sistemden/EK-1_32_ucretli_imzali.pdf");
    await yukleVeBekle(r12, id, "sistemden/EK-1_32_ucretli_imzali.pdf");
    await formuIndir(r12, id, "sistemden/EK-2_32_ucretli_imzali.pdf");
    await yukleVeBekle(r12, id, "sistemden/EK-2_32_ucretli_imzali.pdf", "EK-2");
  }
  await cek(browser, "09-ana-sayfa-ek3", "/basvurum", ek3);
  await cek(browser, "10-belgeler-tamam", "/basvurum/belgeler", ek3, "Tamam");
  await cek(browser, "11-ek3", "/basvurum/ek3", ek3, "EK-3 öğrenci bilgileri");
  await cek(browser, "11b-formlar-indirildi", "/basvurum/formlar", ek3, "İndirildi");

  // 13: uçtan uca testlerin (33) gönderdiği, elle değiştirilmiş alanı olan başvuru. Önce testler çalışmış olmalı.
  const gitti = await giris(browser, { ogrenci_no: "202313709013" });
  const r13 = await istekci(gitti);
  const gidenId = (await sonBasvuru(r13))?.id;
  expect(gidenId, "önce uçtan uca testler çalıştırılmalı (33 numaralı senaryo)").toBeTruthy();
  await cek(browser, "12-sonuc", "/basvurum/sonuc", gitti);
  await cek(browser, "13-ana-sayfa-komisyonda", "/basvurum", gitti);

  // Komisyon başkanı
  const baskan = await giris(browser, { eposta: "baskan@ornek.test" });
  await cek(browser, "14-hoca-basvurular", "/hoca/basvurular", baskan);
  await cek(browser, "15-hoca-inceleme", `/hoca/basvurular/${gidenId}`, baskan, "tutmayan");
  await cek(browser, "16-toplu-islem", "/hoca/toplu-islem", baskan);
  await cek(browser, "17-yonetim-paneli", "/hoca/yonetim", baskan);
  await cek(browser, "18-hoca-sorular", "/hoca/sorular", baskan);

  // Staj bürosu ve danışman
  await cek(browser, "19-buro", "/hoca/toplu-islem", await giris(browser, { eposta: "buro@ornek.test" }));
  await cek(browser, "20-danisman", "/hoca/basvurular", await giris(browser, { eposta: "danisman@ornek.test" }));

  for (const r of [r16, r17, r12, r13]) await r.dispose();
});
