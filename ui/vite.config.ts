import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";
import { DEMO_BASE } from "./demoBase";

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // The demo (`--mode demo`, or VITE_DEMO=1) is served from GitHub Pages.
  base: loadEnv(mode, process.cwd(), "").VITE_DEMO === "1" ? DEMO_BASE : "/",
  server: {
    proxy: {
      // The Runs API (`uv run uvicorn api.main:app --factory --port 8000`) on the same origin, so no CORS.
      "/api": { target: process.env.API_URL ?? "http://localhost:8000", rewrite: (path) => path.replace(/^\/api/, "") },
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts", "src/**/*.test.tsx", "scripts/**/*.test.ts", "lint/**/*.test.ts"],
    setupFiles: ["src/test-setup.ts"],
  },
}));
