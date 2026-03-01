/**
 * Shared MSW node server for integration tests.
 * Uses Orval-generated handlers — no handwritten mock payload drift.
 */
import { setupServer } from "msw/node";
import { getAgentRuntimeMock } from "@/gen/api.msw";

export const server = setupServer(...getAgentRuntimeMock());
