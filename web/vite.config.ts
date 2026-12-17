import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  root: "web",
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: { "/api": process.env.MELDCUT_API_URL || "http://127.0.0.1:8766" },
  },
  build: { outDir: "dist", emptyOutDir: true },
});
