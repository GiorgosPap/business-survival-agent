import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // The demo (`--mode demo`, or VITE_DEMO=1) is served from GitHub Pages at /business-survival-agent/.
  base: loadEnv(mode, process.cwd(), "").VITE_DEMO === "1" ? "/business-survival-agent/" : "/",
  server: {
    proxy: {
      // The Runs API (`uv run uvicorn api.main:app --factory --port 8000`) on the same origin, so no CORS.
      "/api": { target: "http://localhost:8000", rewrite: (path) => path.replace(/^\/api/, "") },
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts", "src/**/*.test.tsx", "scripts/**/*.test.ts"],
  },
}));
