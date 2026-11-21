import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Em desenvolvimento a API corre em FF_API_URL (por omissão http://127.0.0.1:8000).
const apiTarget = process.env.FF_API_URL || "http://127.0.0.1:8000";
const apiPaths = ["/incidents", "/metrics", "/traces", "/health"];

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: Object.fromEntries(apiPaths.map((p) => [p, { target: apiTarget, changeOrigin: true }])),
  },
});
