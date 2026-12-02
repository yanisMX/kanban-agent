import { beforeEach, describe, expect, it, vi } from "vitest";

const calls: string[] = [];
const auth = { name: "auth" };
const user = { getIdToken: vi.fn(async () => { calls.push("getIdToken"); return "jeton-firebase"; }) };

vi.mock("firebase/app", () => ({
  initializeApp: vi.fn(() => ({ name: "app" })),
}));
vi.mock("firebase/auth", () => ({
  initializeAuth: vi.fn(() => auth),
  getAuth: vi.fn(() => auth),
  inMemoryPersistence: { type: "NONE" },
  browserPopupRedirectResolver: { name: "resolver" },
  GoogleAuthProvider: vi.fn(),
  sendSignInLinkToEmail: vi.fn(async () => undefined),
  isSignInWithEmailLink: vi.fn(() => true),
  signInWithEmailLink: vi.fn(async () => ({ user })),
  signInWithPopup: vi.fn(async () => ({ user })),
  signOut: vi.fn(async () => { calls.push("signOut"); }),
}));

import { IdentityFailure } from "../src/identity/types";

// Imports dynamiques : l'adaptateur et le SDK ne se chargent que par import() (règle ESLint, budget).
const appSdk = await import("firebase/app");
const authSdk = await import("firebase/auth");
const { createFirebaseIdentity } = await import("../src/identity/firebase");

const CONFIG = { apiKey: "cle-firebase-de-test", authDomain: "demo.firebaseapp.com", projectId: "demo" };

function configFetch(): typeof fetch & ReturnType<typeof vi.fn> {
  return vi.fn(async () => new Response(JSON.stringify(CONFIG), { status: 200 })) as never;
}

async function failureOf(run: () => Promise<unknown>): Promise<unknown> {
  try {
    await run();
  } catch (error) {
    return error;
  }
  throw new AssertionError("une IdentityFailure était attendue");
}

class AssertionError extends Error {}

beforeEach(() => {
  calls.length = 0;
  vi.clearAllMocks();
});

describe("createFirebaseIdentity : initialisation", () => {
  it("lit la configuration à /app-config.json et la passe à initializeApp", async () => {
    const fetchFn = configFetch();
    await createFirebaseIdentity(fetchFn).signInWithGoogle();

    expect(fetchFn).toHaveBeenCalledWith("/app-config.json", expect.anything());
    expect(appSdk.initializeApp).toHaveBeenCalledWith(CONFIG);
  });

  it("appelle initializeAuth avec inMemoryPersistence et jamais getAuth (I2)", async () => {
    await createFirebaseIdentity(configFetch()).signInWithGoogle();

    expect(authSdk.initializeAuth).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({
        persistence: authSdk.inMemoryPersistence,
        popupRedirectResolver: authSdk.browserPopupRedirectResolver,
      }),
    );
    expect(authSdk.getAuth).not.toHaveBeenCalled();
  });
});

describe("createFirebaseIdentity : jeton et déconnexion", () => {
  it("signInWithGoogle déconnecte le SDK avant de rendre le jeton", async () => {
    const token = await createFirebaseIdentity(configFetch()).signInWithGoogle();

    expect(token).toBe("jeton-firebase");
    expect(authSdk.signOut).toHaveBeenCalledTimes(1);
    expect(calls).toEqual(["getIdToken", "signOut"]);
  });

  it("completeEmailLink déconnecte le SDK avant de rendre le jeton", async () => {
    const link = "https://app.example/connexion?oobCode=abc&mode=signIn";
    const token = await createFirebaseIdentity(configFetch()).completeEmailLink("eleve@example.com", link);

    expect(token).toBe("jeton-firebase");
    expect(authSdk.signInWithEmailLink).toHaveBeenCalledWith(auth, "eleve@example.com", link);
    expect(calls).toEqual(["getIdToken", "signOut"]);
  });

  it("sendEmailLink demande un lien traité dans l'application", async () => {
    await createFirebaseIdentity(configFetch()).sendEmailLink("eleve@example.com", "https://app.example/connexion");

    expect(authSdk.sendSignInLinkToEmail).toHaveBeenCalledWith(auth, "eleve@example.com", {
      url: "https://app.example/connexion",
      handleCodeInApp: true,
    });
  });
});

describe("createFirebaseIdentity : codes d'erreur traduits en IdentityFailure", () => {
  const codes: [string, string][] = [
    ["auth/popup-closed-by-user", "cancelled"],
    ["auth/cancelled-popup-request", "cancelled"],
    ["auth/invalid-action-code", "invalid_link"],
    ["auth/expired-action-code", "invalid_link"],
    ["auth/network-request-failed", "unavailable"],
    ["auth/internal-error", "unavailable"],
  ];

  it.each(codes)("%s devient IdentityFailure(%s)", async (code, expected) => {
    const viaLink = code.includes("action-code");
    // Une seule erreur en file, sur le faux que le cas appelle : une erreur
    // non consommée passerait au cas suivant (clearAllMocks ne vide pas la file).
    const target = viaLink ? authSdk.signInWithEmailLink : authSdk.signInWithPopup;
    vi.mocked(target).mockRejectedValueOnce(Object.assign(new Error(code), { code }));
    const identity = createFirebaseIdentity(configFetch());
    const run = viaLink
      ? () => identity.completeEmailLink("eleve@example.com", "https://app.example/connexion?oobCode=x")
      : () => identity.signInWithGoogle();

    const error = await failureOf(run);

    expect(error).toBeInstanceOf(IdentityFailure);
    expect((error as Error).message).toBe(expected);
  });

  it("une configuration illisible devient IdentityFailure(unavailable)", async () => {
    const broken = vi.fn(async () => new Response("nope", { status: 500 })) as unknown as typeof fetch;

    const error = await failureOf(() => createFirebaseIdentity(broken).signInWithGoogle());

    expect(error).toBeInstanceOf(IdentityFailure);
    expect((error as Error).message).toBe("unavailable");
  });
});

describe("createFirebaseIdentity : déconnexion même en échec", () => {
  it("appelle signOut quand getIdToken lève, puis rejette en IdentityFailure", async () => {
    user.getIdToken.mockImplementationOnce(async () => {
      calls.push("getIdToken");
      throw new Error("réseau coupé");
    });

    const failure = await failureOf(() => createFirebaseIdentity(configFetch()).signInWithGoogle());

    expect(failure).toBeInstanceOf(IdentityFailure);
    expect(calls).toEqual(["getIdToken", "signOut"]);
  });
});

describe("createFirebaseIdentity : signOut qui échoue", () => {
  it("ne rend aucun jeton quand signOut rejette après un getIdToken réussi", async () => {
    vi.mocked(authSdk.signOut).mockImplementationOnce(async () => {
      calls.push("signOut");
      throw new Error("réseau coupé");
    });

    const failure = await failureOf(() => createFirebaseIdentity(configFetch()).signInWithGoogle());

    expect(failure).toBeInstanceOf(IdentityFailure);
    expect((failure as IdentityFailure).message).toBe("unavailable");
    expect(calls).toEqual(["getIdToken", "signOut"]);
  });
});
