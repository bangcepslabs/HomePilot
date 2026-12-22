import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8094",
        changeOrigin: true,
        configure: (proxy) => proxy.on("proxyReq", (proxyRequest) => {
          proxyRequest.setHeader("origin", "http://127.0.0.1:8094");
        }),
      },
      "/health": "http://127.0.0.1:8094",
      "/ready": "http://127.0.0.1:8094",
    },
  },
  test: {
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
    css: true,
    restoreMocks: true,
  },
});
