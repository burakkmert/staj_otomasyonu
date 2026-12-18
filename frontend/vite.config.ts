import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// /api ile başlayan istekler arka uca gider. Böylece çerez aynı adreste kalır.
export default defineConfig({
  plugins: [react()],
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
});
