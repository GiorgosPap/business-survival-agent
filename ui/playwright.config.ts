import { defineConfig, devices } from "@playwright/test";
import { DEMO_BASE } from "./demoBase";

const DEMO_URL = `http://localhost:4173${DEMO_BASE}`;

// The demo build needs no backend: it replays the Runs in public/data/runs/.
export default defineConfig({
  testDir: "e2e",
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? "github" : "list",
  use: { baseURL: DEMO_URL, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npm run build:demo && npx vite preview --mode demo --port 4173 --strictPort",
    url: DEMO_URL,
    reuseExistingServer: !process.env.CI,
  },
});
