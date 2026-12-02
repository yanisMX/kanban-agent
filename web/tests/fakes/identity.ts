import { vi } from "vitest";

import type { Identity } from "../../src/identity/types";

export function createFakeIdentity(): Identity {
  return {
    sendEmailLink: vi.fn(async () => undefined),
    completeEmailLink: vi.fn(async () => "jeton-de-test"),
    signInWithGoogle: vi.fn(async () => "jeton-de-test"),
  };
}
