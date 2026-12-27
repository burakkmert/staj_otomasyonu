// Arka ucun ürettiği Blob yükleme jetonu, @vercel/blob kütüphanesinin kendi ürettiğiyle bayt bayt aynı mı?
// Çalıştırma: cd frontend; node --test testler/blob_jeton.test.ts
// ORNEK_JETON backend/tests/test_sunucusuz.py'deki ORNEK_JETON ile aynıdır (Python üretir). @vercel/blob
// yükseltildiğinde bu test yeniden çalıştırılmalı: jeton biçimi değişirse burada düşer.

import assert from "node:assert/strict";
import { test } from "node:test";
import { getPayloadFromClientToken, handleUpload } from "@vercel/blob/client";
import { blobHatasiAgdanMi } from "../src/yuklemeHatasi.ts";

const OKUMA_YAZMA = "vercel_blob_rw_UydurmaDepo1_uydurmagizlideger0123456789";
const YOL = "gelen/" + "ab".repeat(16);
const ORNEK_JETON =
  "vercel_blob_client_UydurmaDepo1_Njg4NDRiNDgzY2RiZTg2ZTY5YTE5YThlZmQ4ODQwZGM5OWJiZjg5NGE0Y2Y1YjE4MDY4ODU2ZmFjYmJlNGMxOS5leUpoYkd4dmQyVmtRMjl1ZEdWdWRGUjVjR1Z6SWpwYkltRndjR3hwWTJGMGFXOXVMM0JrWmlJc0ltbHRZV2RsTDJwd1pXY2lMQ0pwYldGblpTOXdibWNpWFN3aWJXRjRhVzExYlZOcGVtVkpia0o1ZEdWeklqb3hNRFE0TlRjMk1Dd2lZV1JrVW1GdVpHOXRVM1ZtWm1sNElqcG1ZV3h6WlN3aVlXeHNiM2RQZG1WeWQzSnBkR1VpT21aaGJITmxMQ0oyWVd4cFpGVnVkR2xzSWpveU1EQXdNREF3TURBd0xDSndZWFJvYm1GdFpTSTZJbWRsYkdWdUwyRmlZV0poWW1GaVlXSmhZbUZpWVdKaFltRmlZV0poWW1GaVlXSmhZbUZpSW4wPQ==";

test("Python'un ürettiği jeton kütüphanenin handleUpload'ıyla aynı", async () => {
  const sonuc = await handleUpload({
    token: OKUMA_YAZMA,
    request: new Request("https://ornek.test/api/yukleme/jeton", { method: "POST" }),
    body: { type: "blob.generate-client-token", payload: { pathname: YOL, clientPayload: "fis", multipart: false } },
    onBeforeGenerateToken: async () => ({
      allowedContentTypes: ["application/pdf", "image/jpeg", "image/png"],
      maximumSizeInBytes: 10 * 1024 * 1024,
      addRandomSuffix: false,
      allowOverwrite: false,
      validUntil: 2_000_000_000,
    }),
  });
  assert.equal(sonuc.type, "blob.generate-client-token");
  assert.equal("clientToken" in sonuc && sonuc.clientToken, ORNEK_JETON);
  const yuk = getPayloadFromClientToken(ORNEK_JETON);
  assert.equal(yuk.pathname, YOL);
  assert.equal(yuk.maximumSizeInBytes, 10 * 1024 * 1024);
});

test("ağ hatası bağlantı, sunucu reddi sunucu hatası sayılır", () => {
  assert.equal(blobHatasiAgdanMi(new TypeError("Failed to fetch"), true), true);
  assert.equal(blobHatasiAgdanMi(new Error("Failed to  retrieve the client token"), true), false);
  assert.equal(blobHatasiAgdanMi({ name: "BlobError" }, true), false);
  assert.equal(blobHatasiAgdanMi(new Error("x"), false), true);
  assert.equal(blobHatasiAgdanMi(null, true), false);
});
