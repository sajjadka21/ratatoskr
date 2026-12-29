import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    exclude: [
      "**/node_modules/**",
      "**/dist/**",
      "target/**",
      "browser-extension/**",
      "sync-worker/**",
      "scripts/**/*.node.mjs",
    ],
  },
});
