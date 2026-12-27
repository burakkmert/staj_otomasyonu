// Service worker'ın güncelleme davranışı: eski önbellekler silinir, sayfa önce ağdan gelir, /api'ye dokunulmaz.
//   cd frontend; node --test testler/sw.test.ts
import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const ADRES = "https://staj.ornek.test";

function isciKur(surum: string, onbellekler: string[], agAcik = true) {
  const dinleyiciler: Record<string, (olay: any) => void> = {};
  const depo = new Set(onbellekler);
  const istekler: { url: string; cache?: string }[] = [];
  const cagrilar: string[] = [];
  const baglam = vm.createContext({
    URL,
    Response,
    Request: class { url: string; constructor(u: string) { this.url = u; } },
    caches: {
      keys: async () => [...depo],
      delete: async (ad: string) => depo.delete(ad),
      open: async (ad: string) => { depo.add(ad); return { add: async () => undefined }; },
      match: async () => "saklanan kabuk",
    },
    fetch: async (url: string, ayar?: { cache?: string }) => {
      istekler.push({ url, cache: ayar?.cache });
      if (!agAcik) throw new TypeError("ağ yok");
      return "ağdan gelen sayfa";
    },
    self: {
      location: { origin: ADRES },
      addEventListener: (ad: string, d: (olay: any) => void) => { dinleyiciler[ad] = d; },
      skipWaiting: () => { cagrilar.push("skipWaiting"); },
      clients: { claim: async () => { cagrilar.push("claim"); } },
    },
  });
  const kaynak = fs.readFileSync(new URL("../public/sw.js", import.meta.url), "utf-8");
  vm.runInContext(kaynak.replace('const SURUM = "__SURUM__";', `const SURUM = "${surum}";`), baglam);

  async function calistir(ad: string, olay: Record<string, unknown> = {}) {
    let bekle: unknown;
    let cevap: unknown;
    dinleyiciler[ad]({ ...olay, waitUntil: (s: unknown) => { bekle = s; }, respondWith: (s: unknown) => { cevap = s; } });
    await bekle;
    return cevap === undefined ? undefined : await cevap;
  }
  const getir = (yol: string, mode = "navigate") => calistir("fetch", { request: { method: "GET", url: ADRES + yol, mode } });
  return { calistir, getir, depo, istekler, cagrilar, dinleyiciler };
}

test("yeni sürüm hemen devreye girer ve eski önbellekleri siler", async () => {
  const isci = isciKur("2", ["staj-kabuk-v1", "staj-kabuk-1"]);
  await isci.calistir("install");
  await isci.calistir("activate");
  assert.deepEqual([...isci.depo], ["staj-kabuk-2"]);
  assert.deepEqual(isci.cagrilar, ["skipWaiting", "claim"]);
});

test("sayfa önce ağdan ve sunucuda doğrulanarak alınır; ağ yoksa saklanan kabuk açılır", async () => {
  const acik = isciKur("2", []);
  assert.equal(await acik.getir("/basvurum"), "ağdan gelen sayfa");
  assert.deepEqual(acik.istekler, [{ url: ADRES + "/basvurum", cache: "no-cache" }]);
  assert.equal(await isciKur("2", [], false).getir("/basvurum"), "saklanan kabuk");
});

test("/api ve derlenmiş dosyalar işçiden geçmez", async () => {
  const isci = isciKur("2", []);
  assert.equal(await isci.getir("/api/ben", "cors"), undefined);
  assert.equal(await isci.getir("/assets/index-abc.js", "no-cors"), undefined);
  assert.deepEqual(isci.istekler, []);
});

test("işçi sürümünü soran sayfaya söyler", () => {
  const isci = isciKur("42", []);
  let gelen = "";
  isci.dinleyiciler.message({ data: "surum", ports: [{ postMessage: (s: string) => { gelen = s; } }] });
  assert.equal(gelen, "42");
});
