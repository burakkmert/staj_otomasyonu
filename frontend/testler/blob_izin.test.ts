// Node izin işlevinin fiş denetimi. Çalıştırma: cd frontend; node --test testler/blob_izin.test.ts
// Örnek fiş backend/tests/test_sunucusuz.py'deki ORNEK_FIS ile aynıdır: Python'un ürettiğini Node doğrular.

import assert from "node:assert/strict";
import { test } from "node:test";
import { fisCoz } from "../api/blob/izin.ts";

const GIZLI = "uydurma-gizli-anahtar-yalnizca-test";
const ORNEK_FIS =
  "eyJ5IjoiZ2VsZW4vYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWIiLCJrIjoxLCJoIjoiYmVsZ2UiLCJiIjozLCJ0IjoiRUstMSIsIm0iOjEwNDg1NzYwLCJzIjoyMDAwfQ.97d1f43e96344eb80538d4148fe0efc42ed061e7deb072dca63d8a93529dfa69";

test("Python'un ürettiği fiş doğrulanır", () => {
  const fis = fisCoz(ORNEK_FIS, GIZLI, 1000);
  assert.equal(fis.y, "gelen/" + "ab".repeat(16));
  assert.equal(fis.m, 10 * 1024 * 1024);
  assert.equal(fis.h, "belge");
});

test("yanlış anahtar, bozuk imza, süresi dolmuş fiş reddedilir", () => {
  assert.throws(() => fisCoz(ORNEK_FIS, "baska-anahtar", 1000));
  assert.throws(() => fisCoz(ORNEK_FIS.slice(0, -1) + "0", GIZLI, 1000));
  assert.throws(() => fisCoz(ORNEK_FIS, GIZLI, 10_000_000_000));
  assert.throws(() => fisCoz(null, GIZLI, 1000));
  assert.throws(() => fisCoz(ORNEK_FIS, "", 1000));
});

test("gövdesi değiştirilmiş fiş reddedilir", () => {
  const [govde, imza] = ORNEK_FIS.split(".");
  const v = JSON.parse(Buffer.from(govde, "base64url").toString());
  v.m = 10 ** 9;
  const sahte = Buffer.from(JSON.stringify(v)).toString("base64url") + "." + imza;
  assert.throws(() => fisCoz(sahte, GIZLI, 1000));
});
