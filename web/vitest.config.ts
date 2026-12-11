import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config.ts";

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: "jsdom",
      // Turns off Node's native Web Storage so jsdom's localStorage serves tests; it also
      // silences the "--localstorage-file" warning MSW's cookieStore triggers at import.
      execArgv: ["--no-experimental-webstorage"],
      globals: true,
      setupFiles: ["./src/test/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
      exclude: ["src/api/generated/**"],
    },
  }),
);
