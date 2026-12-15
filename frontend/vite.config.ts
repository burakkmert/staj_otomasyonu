import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// /api ile başlayan istekler arka uca gider. Böylece çerez aynı adreste kalır.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": process.env.API_HEDEF ?? "http://localhost:8000",
    },
  },
});
