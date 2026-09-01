import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Frontend smoke tests (audit F-4). `next build` never touches this config;
// tsconfig excludes tests/ so production typechecking stays clean.
export default defineConfig({
  // Next's tsconfig pins jsx: "preserve", which Vite refuses to transform —
  // plugin-react compiles TSX for tests regardless of that tsconfig setting.
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "./src") },
  },
  test: {
    environment: "jsdom",
    globals: true,
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["./tests/setup.ts"],
  },
});
