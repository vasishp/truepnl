import fs from "node:fs";
import Module from "node:module";
import path from "node:path";
import { chromium, defineConfig } from "@playwright/test";

const webNodeModules = path.resolve(__dirname, "node_modules");
const existingNodePath = process.env["NODE_PATH"];
process.env["NODE_PATH"] = existingNodePath
  ? `${webNodeModules}${path.delimiter}${existingNodePath}`
  : webNodeModules;
const initPathsFn: unknown = Reflect.get(Module, "_initPaths");
if (typeof initPathsFn === "function") {
  initPathsFn.call(Module);
}

const SYSTEM_CHROME_MAC =
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

function resolveChromiumExecutablePath(): string | undefined {
  try {
    const bundled = chromium.executablePath();
    if (bundled && fs.existsSync(bundled)) {
      return undefined;
    }
  } catch {
    // Fall back to system Google Chrome if Playwright cache lookup fails
  }
  if (fs.existsSync(SYSTEM_CHROME_MAC)) {
    return SYSTEM_CHROME_MAC;
  }
  return undefined;
}

const fallbackExecutablePath = resolveChromiumExecutablePath();
const baseURL = process.env["PLAYWRIGHT_BASE_URL"] ?? "http://127.0.0.1:3000";

export default defineConfig({
  testDir: "./e2e",
  outputDir: "/tmp/truepnl-playwright-results",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 45_000,
  expect: {
    timeout: 10_000,
  },
  reporter: [["list"]],
  use: {
    baseURL,
    browserName: "chromium",
    headless: true,
    viewport: { width: 1440, height: 900 },
    actionTimeout: 10_000,
    navigationTimeout: 20_000,
    trace: "retain-on-failure",
    ...(fallbackExecutablePath !== undefined
      ? { launchOptions: { executablePath: fallbackExecutablePath } }
      : {}),
  },
});
