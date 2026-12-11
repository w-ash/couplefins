import { defineConfig } from "orval";

export default defineConfig({
  couplefins: {
    input: { target: "./openapi.json" },
    output: {
      mode: "tags-split",
      target: "src/api/generated",
      schemas: "src/api/generated/model",
      client: "react-query",
      mock: true,
      override: {
        mutator: { path: "src/api/client.ts", name: "customFetch" },
        fetch: { includeHttpResponseReturnType: false },
        query: { useSuspenseQuery: false },
      },
    },
  },
});
