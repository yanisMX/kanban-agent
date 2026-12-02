import { IdentityFailure } from "./types";
import type { Identity } from "./types";

const CANCELLED = new Set(["auth/popup-closed-by-user", "auth/cancelled-popup-request"]);
const INVALID_LINK = new Set(["auth/invalid-action-code", "auth/expired-action-code"]);

function translate(error: unknown): IdentityFailure {
  if (error instanceof IdentityFailure) return error;
  const code = typeof error === "object" && error !== null ? (error as { code?: unknown }).code : undefined;
  if (typeof code === "string" && CANCELLED.has(code)) return new IdentityFailure("cancelled");
  if (typeof code === "string" && INVALID_LINK.has(code)) return new IdentityFailure("invalid_link");
  return new IdentityFailure("unavailable");
}

export function createFirebaseIdentity(fetchFn: typeof fetch): Identity {
  async function load() {
    const response = await fetchFn("/app-config.json", { credentials: "same-origin" });
    if (!response.ok) throw new IdentityFailure("unavailable");
    const config = (await response.json()) as Record<string, string>;
    const [{ initializeApp }, sdk] = await Promise.all([import("firebase/app"), import("firebase/auth")]);
    const auth = sdk.initializeAuth(initializeApp(config), {
      persistence: sdk.inMemoryPersistence,
      popupRedirectResolver: sdk.browserPopupRedirectResolver,
    });
    return { sdk, auth };
  }

  async function run<T>(action: (loaded: Awaited<ReturnType<typeof load>>) => Promise<T>): Promise<T> {
    try {
      return await action(await load());
    } catch (error) {
      throw translate(error);
    }
  }

  async function tokenOf(
    loaded: Awaited<ReturnType<typeof load>>,
    user: { getIdToken(): Promise<string> },
  ): Promise<string> {
    // La session Firebase ne survit jamais à l'échange, même si getIdToken lève (appareil partagé).
    try {
      return await user.getIdToken();
    } finally {
      await loaded.sdk.signOut(loaded.auth);
    }
  }

  return {
    sendEmailLink: (email, continueUrl) =>
      run(({ sdk, auth }) => sdk.sendSignInLinkToEmail(auth, email, { url: continueUrl, handleCodeInApp: true })),
    completeEmailLink: (email, link) =>
      run(async (loaded) => tokenOf(loaded, (await loaded.sdk.signInWithEmailLink(loaded.auth, email, link)).user)),
    signInWithGoogle: () =>
      run(async (loaded) =>
        tokenOf(
          loaded,
          (await loaded.sdk.signInWithPopup(loaded.auth, new loaded.sdk.GoogleAuthProvider(), loaded.sdk.browserPopupRedirectResolver))
            .user,
        ),
      ),
  };
}
