import { defineConfig } from "@playwright/test";

const API_URL = "http://127.0.0.1:8001";
const WEB_URL = "http://127.0.0.1:4180";
const python = process.platform === "win32" ? ".venv\\Scripts\\python" : "python";

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000, // one test judges up to three programs
  expect: { timeout: 30_000 }, // judging takes a few seconds
  workers: 2,
  fullyParallel: true,
  use: {
    baseURL: WEB_URL,
    actionTimeout: 10_000,
    // Use the browser that Windows already has. Elsewhere use Playwright's own.
    channel: process.platform === "win32" ? "msedge" : undefined,
    screenshot: "only-on-failure",
  },
  // Starts the whole system with its own database, then stops it afterwards.
  webServer: [
    { command: `${python} -m tests.e2e_server`, cwd: "..", url: `${API_URL}/problems`, timeout: 60_000 },
    {
      command: "npm run build && npm run preview -- --port 4180 --strictPort",
      url: WEB_URL,
      env: { API_URL },
    },
  ],
});
