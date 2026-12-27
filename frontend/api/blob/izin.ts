// Vercel Blob'a tarayıcıdan doğrudan yükleme için jeton veren küçük Node işlevi (yalnızca Vercel'de çalışır).
//
// Python arka uç büyük dosyayı göremez (Vercel'de istek gövdesi en çok 4,5 MB); Blob'un tarayıcıdan yükleme
// jetonu da yalnızca JavaScript kütüphanesiyle üretilebilir. Bu yüzden:
//   1. Arka uç (POST /api/yukleme/hazirla) oturumu ve iş kurallarını denetler, imzalı bir fiş verir.
//   2. Tarayıcı fişi bu işleve gönderir. Burada yalnızca fişin imzası, süresi ve adı denetlenir; jeton
//      fişteki adla, fişteki boyut sınırıyla ve izin verilen dosya türleriyle üretilir.
//   3. Dosyanın kendisi arka uçta yeniden denetlenir (POST /api/yukleme/tamamla).
// Fiş biçimi ve anahtar türetmesi backend/app/yukleme_izni.py ile aynıdır.

import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import { handleUpload, type HandleUploadBody } from "@vercel/blob/client";

export type Fis = { y: string; k: number; h: string; b: number | null; t: string | null; m: number; s: number };

const TURLER: Record<string, string[]> = {
  belge: ["application/pdf", "image/jpeg", "image/png"],
  sicil: ["application/pdf", "image/jpeg", "image/png"],
  kaynak: [
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    "application/octet-stream",
  ],
};

/** Fişi doğrular; geçersizse hata fırlatır. simdi: saniye. */
export function fisCoz(metin: string | null, gizli: string, simdi = Date.now() / 1000): Fis {
  if (!metin || !gizli) throw new Error("izin yok");
  const nokta = metin.indexOf(".");
  if (nokta < 1) throw new Error("izin geçersiz");
  const govde = metin.slice(0, nokta);
  const imza = Buffer.from(metin.slice(nokta + 1), "utf8");
  const anahtar = createHash("sha256").update(`yukleme-izni:${gizli}`).digest();
  const beklenen = Buffer.from(createHmac("sha256", anahtar).update(govde).digest("hex"), "utf8");
  if (imza.length !== beklenen.length || !timingSafeEqual(imza, beklenen)) throw new Error("izin geçersiz");
  const fis = JSON.parse(Buffer.from(govde, "base64url").toString("utf8")) as Fis;
  if (simdi > fis.s) throw new Error("izin süresi doldu");
  if (!/^gelen\/[0-9a-f]{32}$/.test(fis.y) || !(fis.h in TURLER) || !(fis.m > 0)) throw new Error("izin geçersiz");
  return fis;
}

export async function POST(request: Request): Promise<Response> {
  const gizli = process.env.JWT_GIZLI_ANAHTAR ?? "";
  try {
    const govde = (await request.json()) as HandleUploadBody;
    const sonuc = await handleUpload({
      request,
      body: govde,
      onBeforeGenerateToken: async (yol, yuk) => {
        const fis = fisCoz(yuk, gizli);
        if (yol !== fis.y) throw new Error("izin bu dosya adına değil");
        return {
          allowedContentTypes: TURLER[fis.h],
          maximumSizeInBytes: fis.m,
          addRandomSuffix: false,
          allowOverwrite: false,
          validUntil: Math.min(fis.s * 1000, Date.now() + 60 * 60 * 1000),
        };
      },
    });
    return Response.json(sonuc);
  } catch {
    // Ayrıntı verilmez: fişin neden geçersiz olduğu dışarıya söylenmez
    return Response.json({ error: "Yükleme izni verilmedi." }, { status: 400 });
  }
}
