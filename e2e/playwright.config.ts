// Uçtan uca testler. docker-compose.e2e.yml içindeki "playwright" kapsayıcısında çalışır;
// site ADRES ortam değişkeninden gelir. Belgeleri sahte okuyucu okur, dış servise gidilmez.
import { defineConfig, devices } from "@playwright/test";

// Her senaryo kendi uydurma öğrencisini kullanır; senaryolar sırayla, bir kez çalışır.

export default defineConfig({
  testDir: "./testler",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "rapor" }]],
  use: {
    baseURL: process.env.ADRES ?? "http://localhost:5174",
    locale: "tr-TR",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  outputDir: "sonuclar",
});
