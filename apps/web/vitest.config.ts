import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
      "@truepnl/contracts": path.resolve(__dirname, "../../packages/contracts/ts/index.ts"),
      zod: path.resolve(__dirname, "./node_modules/zod"),
    },
  },
  server: {
    fs: {
      allow: [path.resolve(__dirname, "../..")],
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    include: [
      "src/**/*.{test,spec}.{ts,tsx}",
      "../../packages/contracts/ts/**/*.{test,spec}.{ts,tsx}",
    ],
    exclude: ["**/node_modules/**", ".next/**", "e2e/**"],
  },
});
