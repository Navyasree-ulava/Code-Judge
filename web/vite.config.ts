import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The browser calls /api/... on this server, which passes it on to FastAPI.
// One address for both means no cross-origin (CORS) setup is needed.
const proxy = {
  "/api": {
    target: process.env.API_URL ?? "http://127.0.0.1:8000",
    rewrite: (path: string) => path.replace(/^\/api/, ""),
  },
};

export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", proxy },
  preview: { host: "127.0.0.1", proxy },
  build: { chunkSizeWarningLimit: 4000 }, // the editor and 3D scene load only when needed
});
