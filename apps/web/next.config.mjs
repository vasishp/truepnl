import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const isStandalone = process.env.NEXT_STANDALONE === "1";

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: isStandalone ? "standalone" : undefined,
  outputFileTracingRoot: path.resolve(__dirname, "../.."),
  experimental: {
    externalDir: true,
  },
  webpack: (config) => {
    config.resolve = config.resolve ?? {};
    config.resolve.alias = {
      ...(config.resolve.alias ?? {}),
      "@truepnl/contracts": path.resolve(
        __dirname,
        "../../packages/contracts/ts/index.ts",
      ),
      zod: path.resolve(__dirname, "./node_modules/zod"),
    };
    return config;
  },
};

export default nextConfig;
