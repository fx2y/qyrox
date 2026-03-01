import "@testing-library/jest-dom";
import { vi } from "vitest";

// Mock Next.js navigation so screens render outside App Router in Vitest/jsdom.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  usePathname: () => "/runs",
  useSearchParams: () => new URLSearchParams(),
}));
