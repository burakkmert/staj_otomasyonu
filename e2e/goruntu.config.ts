// Arayüz ekran görüntüleri (test değil). Her ana ekranı masaüstünde (1440) ve telefonda (390), açık ve koyu
// temada çeker; görüntüler GORUNTU_KLASORU'na (docs/arayuz) yazılır. Veriyi uydurma öğrencilerle
// uçtan uca ortamında kendisi hazırlar; dış servise gidilmez.
//
//   docker compose -f docker-compose.yml -f docker-compose.e2e.yml --profile e2e run --rm \
//     -v ./docs/arayuz:/arayuz -e GORUNTU_ASAMA=sonrasi playwright npx playwright test -c goruntu.config.ts
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./goruntu",
  timeout: 300_000,
  expect: { timeout: 15_000 },
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.ADRES ?? "http://localhost:5174",
    locale: "tr-TR",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  outputDir: "sonuclar/goruntu",
});
