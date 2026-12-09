import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "dist",
    rollupOptions: {
      input: {
        dashboard: fileURLToPath(new URL("./index.html", import.meta.url)),
        admin: fileURLToPath(new URL("./admin.html", import.meta.url)),
        apidocs: fileURLToPath(new URL("./apidocs.html", import.meta.url))
      }
    }
  },
  server: {
    port: 5173,
    host: "0.0.0.0",
    proxy: {
      "/api": { target: "http://127.0.0.1:8848", changeOrigin: true },
      "/ws": { target: "ws://127.0.0.1:8848", ws: true }
    }
  }
});
