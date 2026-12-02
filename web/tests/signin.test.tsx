import "@testing-library/jest-dom/vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import { IdentityFailure } from "../src/identity/types";
import type { Identity } from "../src/identity/types";
import { createFakeHttp, ME, type FakeHttp, type Handler } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";
import { readCookie, storageOf } from "./fakes/storage";
import { readPendingEmail, savePendingEmail } from "../src/auth/pendingEmail";

const UNAUTH: Handler = { status: 401, body: { error: "unauthorized", detail: "Connexion requise." } };
const PENDING_KEY_PROBE = "eleve@example.com";

/** Serveur où `GET /api/me` répond 401 jusqu'à l'ouverture de la session. */
function signedOutHttp(sessionReply: Handler = { status: 200, body: ME }): FakeHttp {
  let open = false;
  return createFakeHttp({
    "GET /api/me": () => (open ? { status: 200, body: ME } : (UNAUTH as { status: number })),
    "POST /api/session": async (request) => {
      const reply = typeof sessionReply === "function" ? await sessionReply(request) : sessionReply;
      if (reply.status === 200) open = true;
      return reply;
    },
  });
}

function mount(http: FakeHttp, identity: Identity = createFakeIdentity(), path = "/connexion") {
  window.history.replaceState({}, "", path);
  return render(<App fetch={http.fetch} identity={identity} saveFile={vi.fn()} />);
}

function user() {
  return userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
}

async function typeEmailAndSubmit(u: ReturnType<typeof user>, email = PENDING_KEY_PROBE) {
  await u.type(await screen.findByLabelText(/adresse e-mail/i), email);
  await u.click(screen.getByRole("button", { name: /recevoir un lien/i }));
}

function failWith(reason: string): Identity {
  const identity = createFakeIdentity();
  const error = new IdentityFailure(reason);
  identity.signInWithGoogle = vi.fn(async () => {
    throw error;
  });
  identity.completeEmailLink = vi.fn(async () => {
    throw error;
  });
  return identity;
}

const sessionPosts = (http: FakeHttp) => http.log.filter((r) => r.method === "POST" && r.url === "/api/session");

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  storageOf("sessionStorage").clear();
  storageOf("localStorage").clear();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("connexion par lien e-mail : envoi", () => {
  it("envoie le lien à l'adresse saisie, avec origine + /connexion, et confirme", async () => {
    const identity = createFakeIdentity();
    mount(signedOutHttp(), identity);
    const u = user();

    await typeEmailAndSubmit(u);

    await waitFor(() =>
      expect(identity.sendEmailLink).toHaveBeenCalledWith(PENDING_KEY_PROBE, `${window.location.origin}/connexion`),
    );
    expect(await screen.findByText(/lien envoyé/i)).toBeInTheDocument();
  });

  it("garde l'adresse dans sessionStorage le temps du retour (une seule clé)", async () => {
    mount(signedOutHttp());
    const u = user();

    await typeEmailAndSubmit(u);
    await screen.findByText(/lien envoyé/i);

    expect(storageOf("sessionStorage")).toHaveLength(1);
    expect(readPendingEmail()).toBe(PENDING_KEY_PROBE);
  });

  it("ignore ?continueUrl= de l'adresse (I5)", async () => {
    const identity = createFakeIdentity();
    mount(signedOutHttp(), identity, "/connexion?continueUrl=https://evil.example/pwn");
    const u = user();

    await typeEmailAndSubmit(u);

    await waitFor(() => expect(identity.sendEmailLink).toHaveBeenCalledTimes(1));
    const [, continueUrl] = vi.mocked(identity.sendEmailLink).mock.calls[0] ?? [];
    expect(continueUrl).toBe(`${window.location.origin}/connexion`);
  });
});

describe("connexion par lien e-mail : retour", () => {
  const LINK_PATH = "/connexion?apiKey=k&oobCode=SECRET123&mode=signIn&lang=fr";

  it("termine la connexion avec l'adresse gardée et le lien complet, puis ouvre la session", async () => {
    savePendingEmail(PENDING_KEY_PROBE);
    const identity = createFakeIdentity();
    const http = signedOutHttp();
    mount(http, identity, LINK_PATH);

    expect(await screen.findByText(ME.email)).toBeInTheDocument();
    expect(identity.completeEmailLink).toHaveBeenCalledWith(PENDING_KEY_PROBE, `${window.location.origin}${LINK_PATH}`);
    const posts = sessionPosts(http);
    expect(posts).toHaveLength(1);
    expect(JSON.parse(posts[0]?.body ?? "{}")).toEqual({ id_token: "jeton-de-test" });
  });

  it("remplace l'adresse par / sans oobCode et efface la clé de sessionStorage (I4)", async () => {
    savePendingEmail(PENDING_KEY_PROBE);
    mount(signedOutHttp(), createFakeIdentity(), LINK_PATH);

    await screen.findByText(ME.email);

    expect(window.location.pathname).toBe("/");
    expect(window.location.search).toBe("");
    expect(window.location.href).not.toContain("oobCode");
    expect(storageOf("sessionStorage")).toHaveLength(0);
  });

  it("laisse localStorage, sessionStorage et document.cookie vides après connexion (I2)", async () => {
    savePendingEmail(PENDING_KEY_PROBE);
    mount(signedOutHttp(), createFakeIdentity(), LINK_PATH);

    await screen.findByText(ME.email);

    expect(storageOf("localStorage")).toHaveLength(0);
    expect(storageOf("sessionStorage")).toHaveLength(0);
    expect(readCookie()).toBe("");
  });

  it("redemande l'adresse quand l'onglet ne la connaît plus, puis termine avec elle", async () => {
    const identity = createFakeIdentity();
    mount(signedOutHttp(), identity, LINK_PATH);
    const u = user();

    const field = await screen.findByLabelText(/adresse e-mail/i);
    expect(identity.completeEmailLink).not.toHaveBeenCalled();
    await u.type(field, "autre@example.com");
    await u.click(screen.getByRole("button", { name: /terminer la connexion/i }));

    expect(await screen.findByText(ME.email)).toBeInTheDocument();
    expect(identity.completeEmailLink).toHaveBeenCalledWith("autre@example.com", `${window.location.origin}${LINK_PATH}`);
  });

  it("affiche un message pour un lien invalide, sans ouvrir de session", async () => {
    savePendingEmail(PENDING_KEY_PROBE);
    const http = signedOutHttp();
    mount(http, failWith("invalid_link"), LINK_PATH);

    expect(await screen.findByRole("alert")).toHaveTextContent(/lien/i);
    expect(sessionPosts(http)).toHaveLength(0);
    expect(screen.queryByText(ME.email)).toBeNull();
  });
});

describe("connexion Google", () => {
  it("ouvre la session avec le jeton et affiche le tableau", async () => {
    const identity = createFakeIdentity();
    const http = signedOutHttp();
    mount(http, identity);
    const u = user();

    await u.click(await screen.findByRole("button", { name: /google/i }));

    expect(await screen.findByText(ME.email)).toBeInTheDocument();
    expect(identity.signInWithGoogle).toHaveBeenCalledTimes(1);
    expect(JSON.parse(sessionPosts(http)[0]?.body ?? "{}")).toEqual({ id_token: "jeton-de-test" });
    expect(storageOf("localStorage")).toHaveLength(0);
    expect(storageOf("sessionStorage")).toHaveLength(0);
    expect(readCookie()).toBe("");
  });

  it("n'affiche aucun message quand la fenêtre est fermée", async () => {
    const http = signedOutHttp();
    mount(http, failWith("cancelled"));
    const u = user();

    await u.click(await screen.findByRole("button", { name: /google/i }));

    await waitFor(() => expect(screen.getByRole("button", { name: /google/i })).toBeEnabled());
    expect(screen.queryByRole("alert")).toBeNull();
    expect(sessionPosts(http)).toHaveLength(0);
    expect(screen.getByRole("heading", { name: /connexion/i })).toBeInTheDocument();
  });

  it("affiche un message quand le service d'identité est indisponible", async () => {
    mount(signedOutHttp(), failWith("unavailable"));
    const u = user();

    await u.click(await screen.findByRole("button", { name: /google/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/indisponible/i);
  });
});

describe("refus de POST /api/session", () => {
  async function signInWithGoogle(http: FakeHttp) {
    mount(http);
    await user().click(await screen.findByRole("button", { name: /google/i }));
  }

  it("401 : « Connexion refusée », sur la page de connexion", async () => {
    await signInWithGoogle(signedOutHttp({ status: 401, body: { error: "unauthorized", detail: "Jeton invalide." } }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Connexion refusée");
    expect(screen.getByRole("heading", { name: /connexion/i })).toBeInTheDocument();
    expect(screen.queryByText(ME.email)).toBeNull();
  });

  it("403 access_denied : « Accès sur invitation »", async () => {
    await signInWithGoogle(signedOutHttp({ status: 403, body: { error: "access_denied", detail: "Refusé." } }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/accès sur invitation/i);
    expect(screen.getByRole("heading", { name: /connexion/i })).toBeInTheDocument();
  });

  it("503 : service d'identité indisponible, réessayez", async () => {
    await signInWithGoogle(signedOutHttp({ status: 503, body: { error: "unavailable", detail: "x" } }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/service d'identité indisponible, réessayez/i);
  });
});

describe("connexion par lien e-mail : retour refusé", () => {
  const LINK_PATH = "/connexion?apiKey=k&oobCode=SECRET123&mode=signIn&lang=fr";

  it("retire oobCode de l'adresse et oublie l'adresse en attente après un refus du serveur", async () => {
    savePendingEmail(PENDING_KEY_PROBE);
    mount(signedOutHttp({ status: 403, body: { error: "access_denied", detail: "Refusé." } }), createFakeIdentity(), LINK_PATH);

    expect(await screen.findByRole("alert")).toHaveTextContent(/accès sur invitation/i);
    expect(window.location.href).not.toContain("oobCode");
    expect(window.location.pathname).toBe("/connexion");
    expect(readPendingEmail()).toBeNull();
  });

  it("retire oobCode de l'adresse quand le lien est invalide", async () => {
    savePendingEmail(PENDING_KEY_PROBE);
    mount(signedOutHttp(), failWith("invalid_link"), LINK_PATH);

    expect(await screen.findByRole("alert")).toHaveTextContent(/invalide ou expiré/i);
    expect(window.location.href).not.toContain("oobCode");
    expect(readPendingEmail()).toBeNull();
  });
});

describe("connexion par lien e-mail : adresse redemandée puis refus", () => {
  it("revient au formulaire normal après un échec, sans réessayer un lien sans oobCode", async () => {
    const identity = failWith("invalid_link");
    mount(signedOutHttp(), identity, "/connexion?apiKey=k&oobCode=SECRET123&mode=signIn&lang=fr");
    const u = user();

    await u.type(await screen.findByLabelText(/adresse e-mail/i), "autre@example.com");
    await u.click(screen.getByRole("button", { name: /terminer la connexion/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/invalide ou expiré/i);
    expect(screen.queryByRole("button", { name: /terminer la connexion/i })).toBeNull();
    expect(screen.getByRole("button", { name: /recevoir un lien/i })).toBeInTheDocument();
  });
});
