import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// /api ile başlayan istekler arka uca gider. Böylece çerez aynı adreste kalır.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Docker'da Windows klasöründen gelen değişiklikler ancak yoklamayla görülür.
    watch: process.env.DOSYA_YOKLAMA ? { usePolling: true, interval: 500 } : undefined,
    proxy: {
      "/api": process.env.API_HEDEF ?? "http://localhost:8000",
    },
  },
});
