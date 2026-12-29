import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const apiProxyTarget = process.env.HOMEPILOT_API_PROXY_TARGET ?? "http://127.0.0.1:8094";
const apiProxyOrigin = new URL(apiProxyTarget).origin;

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: apiProxyTarget,
        changeOrigin: true,
        configure: (proxy) => proxy.on("proxyReq", (proxyRequest) => {
          proxyRequest.setHeader("origin", apiProxyOrigin);
        }),
      },
      "/health": apiProxyTarget,
      "/ready": apiProxyTarget,
    },
  },
  test: {
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
    css: true,
    restoreMocks: true,
  },
});
