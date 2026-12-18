import { defineConfig, devices } from "@playwright/test";

// The demo build needs no backend: it replays the Runs in public/data/runs/.
export default defineConfig({
  testDir: "e2e",
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? "github" : "list",
  use: { baseURL: "http://localhost:4173/business-survival-agent/", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npm run build:demo && npx vite preview --mode demo --port 4173 --strictPort",
    url: "http://localhost:4173/business-survival-agent/",
    reuseExistingServer: !process.env.CI,
  },
});
