import { defineConfig } from "orval";

export default defineConfig({
  api: {
    input: { target: "../tests/snapshots/openapi.json" },
    output: {
      mode: "split",
      target: "./src/gen/api.ts",
      client: "react-query",
      httpClient: "fetch",
      mock: true,
      override: {
        mutator: {
          path: "./src/lib/fetcher.ts",
          name: "fetchClient",
        },
      },
    },
  },
});
