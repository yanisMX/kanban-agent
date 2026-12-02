import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import { createFakeHttp, ME, type FakeHttp } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

function mount(http: FakeHttp, path = "/") {
  window.history.replaceState({}, "", path);
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

const signOutButton = () => screen.queryByRole("button", { name: "Se déconnecter" });
const signInHeading = () => screen.queryByRole("heading", { name: /connexion/i });

/** Note si un texte a été rendu à un instant quelconque, même bref. */
function watchForText(text: string) {
  const seen = { value: false };
  const check = () => {
    if (document.body.textContent?.includes(text)) seen.value = true;
  };
  const observer = new MutationObserver(check);
  observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  return { seen, stop: () => observer.disconnect() };
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.useRealTimers();
});

describe("session au démarrage", () => {
  it("n'affiche rien du tableau tant que GET /api/me n'a pas répondu", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    const http = createFakeHttp({
      "GET /api/me": async () => {
        await gate;
        return { status: 200, body: ME };
      },
    });
    const watch = watchForText(ME.email);
    mount(http);

    expect(await screen.findByRole("status")).toBeInTheDocument();
    expect(signOutButton()).toBeNull();
    expect(screen.queryByText(ME.email)).toBeNull();
    expect(signInHeading()).toBeNull();

    await act(async () => release());
    expect(await screen.findByText(ME.email)).toBeInTheDocument();
    expect(watch.seen.value).toBe(true);
    watch.stop();
  });

  it("affiche la page de connexion, jamais le tableau, sur un 401", async () => {
    const http = createFakeHttp({
      "GET /api/me": { status: 401, body: { error: "unauthorized", detail: "Connexion requise." } },
    });
    const watch = watchForText("Se déconnecter");
    mount(http);

    expect(await screen.findByRole("heading", { name: /connexion/i })).toBeInTheDocument();
    expect(signOutButton()).toBeNull();
    expect(screen.queryByText(/session expirée/i)).toBeNull();
    expect(watch.seen.value).toBe(false);
    watch.stop();
  });

  it("n'envoie plus aucune requête pendant 30 s après un 401 au démarrage", async () => {
    const http = createFakeHttp({ "GET /api/me": { status: 401, body: { error: "unauthorized", detail: "x" } } });
    mount(http);
    await screen.findByRole("heading", { name: /connexion/i });
    const before = http.log.length;

    await act(async () => {
      await vi.advanceTimersByTimeAsync(30_000);
    });

    expect(http.log).toHaveLength(before);
  });

  it("affiche l'adresse et « Se déconnecter » pour une session ouverte", async () => {
    mount(createFakeHttp());

    expect(await screen.findByText(ME.email)).toBeInTheDocument();
    expect(signOutButton()).toBeInTheDocument();
    expect(signInHeading()).toBeNull();
  });
});

describe("déconnexion et session expirée", () => {
  it("appelle DELETE /api/session puis revient à la page de connexion", async () => {
    const http = createFakeHttp();
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await screen.findByText(ME.email);

    await user.click(screen.getByRole("button", { name: "Se déconnecter" }));

    expect(await screen.findByRole("heading", { name: /connexion/i })).toBeInTheDocument();
    expect(http.log.filter((r) => r.method === "DELETE" && r.url === "/api/session")).toHaveLength(1);
    expect(signOutButton()).toBeNull();
    expect(screen.queryByText(ME.email)).toBeNull();
  });

  it("ramène à la connexion avec « Session expirée » sur un 401 d'une route /api", async () => {
    const http = createFakeHttp({
      "DELETE /api/session": { status: 401, body: { error: "unauthorized", detail: "Connexion requise." } },
    });
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await screen.findByText(ME.email);

    await user.click(screen.getByRole("button", { name: "Se déconnecter" }));

    expect(await screen.findByText(/session expirée/i)).toBeInTheDocument();
    expect(signInHeading()).toBeInTheDocument();
    expect(signOutButton()).toBeNull();
  });

  it("n'envoie plus aucune requête pendant 30 s après un 401", async () => {
    const http = createFakeHttp({
      "DELETE /api/session": { status: 401, body: { error: "unauthorized", detail: "Connexion requise." } },
    });
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await screen.findByText(ME.email);
    await user.click(screen.getByRole("button", { name: "Se déconnecter" }));
    await screen.findByText(/session expirée/i);
    const before = http.log.length;

    await act(async () => {
      await vi.advanceTimersByTimeAsync(30_000);
    });

    expect(http.log).toHaveLength(before);
  });
});

describe("requêtes vers l'API (I3)", () => {
  it("chaque requête a une adresse relative /api, credentials same-origin et aucun Authorization", async () => {
    const http = createFakeHttp();
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await screen.findByText(ME.email);
    await user.click(screen.getByRole("button", { name: "Se déconnecter" }));
    await waitFor(() => expect(http.log.some((r) => r.method === "DELETE")).toBe(true));

    expect(http.log.length).toBeGreaterThanOrEqual(2);
    for (const request of http.log) {
      expect(request.url).toMatch(/^\/api\//);
      expect(request.credentials).toBe("same-origin");
      expect(Object.keys(request.headers)).not.toContain("authorization");
    }
  });
});

describe("routage", () => {
  it("affiche « Page introuvable » pour un chemin inconnu", async () => {
    mount(createFakeHttp(), "/chemin-inconnu");

    expect(await screen.findByText("Page introuvable")).toBeInTheDocument();
  });

  it("n'affiche pas « Page introuvable » sur /", async () => {
    mount(createFakeHttp(), "/");
    await screen.findByText(ME.email);

    expect(screen.queryByText("Page introuvable")).toBeNull();
  });
});

describe("déconnexion en échec sur un appareil partagé", () => {
  it("garde la session et l'annonce quand DELETE /api/session répond 500", async () => {
    const http = createFakeHttp({
      "DELETE /api/session": { status: 500, body: { error: "internal", detail: "Erreur interne." } },
    });
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await screen.findByText(ME.email);

    await user.click(screen.getByRole("button", { name: "Se déconnecter" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/déconnexion impossible/i);
    expect(signOutButton()).toBeInTheDocument();
    expect(screen.getByText(ME.email)).toBeInTheDocument();
    expect(signInHeading()).toBeNull();
  });

  it("garde la session et l'annonce quand le réseau coupe pendant DELETE /api/session", async () => {
    const http = createFakeHttp({
      "DELETE /api/session": () => {
        throw new TypeError("Failed to fetch");
      },
    });
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await screen.findByText(ME.email);

    await user.click(screen.getByRole("button", { name: "Se déconnecter" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/déconnexion impossible/i);
    expect(signOutButton()).toBeInTheDocument();
  });
});

describe("message d'échec de déconnexion et session suivante", () => {
  it("n'affiche plus « Déconnexion impossible » à la personne qui se reconnecte après une expiration", async () => {
    let expired = false;
    const http = createFakeHttp({
      "DELETE /api/session": { status: 500, body: { error: "internal", detail: "Erreur interne." } },
      "GET /api/cards": () =>
        expired
          ? { status: 401, body: { error: "unauthorized", detail: "Connexion requise." } }
          : { status: 200, body: { cards: [] } },
      "POST /api/session": () => {
        expired = false;
        return { status: 200, body: ME };
      },
    });
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await screen.findByText(ME.email);
    await user.click(screen.getByRole("button", { name: "Se déconnecter" }));
    await screen.findByText(/déconnexion impossible/i);

    expired = true;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6_000);
    });
    await screen.findByText(/session expirée/i);
    await user.click(screen.getByRole("button", { name: /google/i }));

    expect(await screen.findByText(ME.email)).toBeInTheDocument();
    expect(screen.queryByText(/déconnexion impossible/i)).toBeNull();
  });
});
