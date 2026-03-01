#!/usr/bin/env node
/**
 * Perf budget check: static analysis of virtualization + live stream setup.
 * Runs in CI without a live server.
 */
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const ROOT = path.resolve(fileURLToPath(import.meta.url), "../..");

function check(label, condition) {
  if (!condition) {
    console.error(`FAIL: ${label}`);
    process.exit(1);
  }
  console.log(`PASS: ${label}`);
}

// 1. @tanstack/react-virtual installed
const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8"));
check("@tanstack/react-virtual in dependencies", "@tanstack/react-virtual" in (pkg.dependencies ?? {}));

// 2. RunsScreen uses VList
const runsScreen = fs.readFileSync(path.join(ROOT, "src/features/runs/RunsScreen.tsx"), "utf8");
check("RunsScreen uses VList component", runsScreen.includes("VList"));
check("RunsScreen uses infinite query", runsScreen.includes("useInfiniteQuery") || runsScreen.includes("useRuns"));

// 3. useRunEvents hook exists
check("useRunEvents hook file exists", fs.existsSync(path.join(ROOT, "src/features/runs/live/useRunEvents.ts")));

// 4. QueryClient staleTime configured
const providers = fs.readFileSync(path.join(ROOT, "src/app/providers.tsx"), "utf8");
check("QueryClient has staleTime configured", providers.includes("staleTime"));

// 5. MSW server setup exists
check("MSW server setup exists", fs.existsSync(path.join(ROOT, "src/test/msw/server.ts")));

console.log("\nAll perf budget checks passed.");
