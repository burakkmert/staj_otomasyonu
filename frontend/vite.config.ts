import fs from "node:fs";
import path from "node:path";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

/** Derlenen sw.js'e sürümü yazar; sayfadaki __SURUM__ ile aynı değerdir. */
function surumluIsci(surum: string): Plugin {
  let cikti = "dist";
  return {
    name: "surumlu-isci",
    apply: "build",
    configResolved(ayar) { cikti = path.resolve(ayar.root, ayar.build.outDir); },
    closeBundle() {
      const dosya = path.join(cikti, "sw.js");
      const icerik = fs.readFileSync(dosya, "utf-8");
      const yer = 'const SURUM = "__SURUM__";';
      if (!icerik.includes(yer)) throw new Error("sw.js içinde sürüm yer tutucusu yok");
      fs.writeFileSync(dosya, icerik.replace(yer, `const SURUM = ${JSON.stringify(surum)};`));
    },
  };
}

// /api ile başlayan istekler arka uca gider. Böylece çerez aynı adreste kalır.
export default defineConfig(({ command }) => {
  // Her derleme yeni bir sürümdür. Geliştirmede sw.js olduğu gibi sunulur; sayfa da aynı yer tutucuyu görür.
  const surum = command === "build" ? String(Date.now()) : "__SURUM__";
  return {
    plugins: [react(), surumluIsci(surum)],
    define: { __SURUM__: JSON.stringify(surum) },
    server: {
      port: 5173,
      // Uçtan uca testlerde tarayıcı siteye kapsayıcı adıyla (frontend-e2e) gelir.
      allowedHosts: process.env.VITE_IZINLI_ADRES ? [process.env.VITE_IZINLI_ADRES] : undefined,
      // Docker'da Windows klasöründen gelen değişiklikler ancak yoklamayla görülür.
      watch: process.env.DOSYA_YOKLAMA ? { usePolling: true, interval: 500 } : undefined,
      proxy: {
        // xfwd: arka uç girişsiz chatbot sorularını IP başına sayabilsin diye gerçek adresi iletir.
        "/api": { target: process.env.API_HEDEF ?? "http://localhost:8000", xfwd: true },
      },
    },
  };
});
