import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  return {
    plugins: [react(), tailwindcss()],
    // Pre-bundled so View 1's hexmap never waits on on-demand dependency optimization.
    optimizeDeps: { include: ["d3-hexbin"] },
    server: {
      proxy: { "/api": env.VITE_API_PROXY || "http://127.0.0.1:8000" },
    },
    test: {
      environment: "jsdom",
      setupFiles: "./src/test/setup.ts",
      css: true,
      // The boundary workspace tests render the full five-view editor, whose View 5 is
      // drawn from the first render (it opens on the current entity), and reserve
      // several seconds inside findByRole waits. Under full-suite load they exceeded 15s.
      testTimeout: 30000,
      include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
    },
  };
});
