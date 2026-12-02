import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import { createFakeHttp, type FakeHttp, type Handler } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

type Overrides = Record<string, unknown>;

/** Carte telle que la renvoie `GET /api/cards` (forme du contrat). */
function card(id: number, title: string, over: Overrides = {}) {
  const { params, ...rest } = over;
  return {
    id,
    role: "report",
    title,
    description: "Description de la carte",
    status: "todo",
    failed: false,
    failure_reason: null,
    revision_count: 0,
    workflow_override: null,
    max_budget_usd: null,
    params: {
      task_type: "create_report",
      subject: null,
      goal: null,
      audience: null,
      depth: null,
      output_format: "md",
      ...(params as Overrides | undefined),
    },
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    stage: null,
    retouch_count: 0,
    owner_id: 1,
    deleted_at: null,
    ...rest,
  };
}

/** Réponse de `GET /api/cards/{id}` : la carte, son fil, ses exécutions, le coût total. */
function detail(id: number, title: string, over: Overrides = {}) {
  return { ...card(id, title, over), comments: [], runs: [], total_cost_usd: 0, ...over };
}

const SCHEDULE = { spent_usd: 1.25, daily_budget_usd: 8, source: "api_key", paused_until: null };

function drawerHttp(cards: unknown[], extra: Record<string, Handler> = {}): FakeHttp {
  return createFakeHttp({
    "GET /api/cards": { status: 200, body: { cards } },
    "GET /api/schedule": { status: 200, body: SCHEDULE },
    ...extra,
  });
}

function mount(http: FakeHttp, path = "/") {
  window.history.replaceState({}, "", path);
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

const detailRequests = (http: FakeHttp, id: number) =>
  http.log.filter((r) => r.method === "GET" && r.url === `/api/cards/${id}`).length;

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

/** Ouvre le tiroir par un clic sur le titre de la carte, rend la tuile et le tiroir. */
async function openDrawer(title: string) {
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  const tile = (await screen.findByText(title)).closest("article");
  if (tile === null) throw new Error(`carte « ${title} » sans élément article`);
  await user.click(screen.getByText(title));
  const dialog = await screen.findByRole("dialog", { name: new RegExp(title) });
  return { user, tile, dialog };
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.useRealTimers();
  document.head.querySelectorAll("meta[name='csp-nonce'], style").forEach((node) => node.remove());
});

describe("ouverture du tiroir", () => {
  it("ouvre le tiroir au clic sur une carte, avec titre, description et adresse /cartes/{id}", async () => {
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire", { description: "Étudier le solaire" }) },
    });
    mount(http);

    const { dialog } = await openDrawer("Rapport solaire");

    expect(await within(dialog).findByText("Étudier le solaire")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/cartes/1");
    expect(detailRequests(http, 1)).toBeGreaterThanOrEqual(1);
  });

  it("ouvre le tiroir directement sur l'adresse /cartes/{id}", async () => {
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire", { description: "Étudier le solaire" }) },
    });
    mount(http, "/cartes/1");

    const dialog = await screen.findByRole("dialog", { name: /Rapport solaire/ });
    expect(await within(dialog).findByText("Étudier le solaire")).toBeInTheDocument();
  });

  it("affiche « Carte introuvable » pour une carte que le serveur refuse (404)", async () => {
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/999": { status: 404, body: { error: "not_found", detail: "Introuvable." } },
    });
    mount(http, "/cartes/999");

    expect(await screen.findByText("Carte introuvable")).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: /Rapport solaire/ })).toBeNull();
  });
});

describe("contenu du détail", () => {
  it("affiche les paramètres remplis et omet les champs vides", async () => {
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": {
        status: 200,
        body: detail(1, "Rapport solaire", { params: { subject: "Énergie solaire", goal: null, audience: null, depth: null } }),
      },
    });
    mount(http);

    const { dialog } = await openDrawer("Rapport solaire");

    expect(await within(dialog).findByText("Énergie solaire")).toBeInTheDocument();
    expect(within(dialog).getByText("Sujet")).toBeInTheDocument();
    expect(within(dialog).queryByText("Objectif")).toBeNull();
    expect(within(dialog).queryByText("Public")).toBeNull();
    expect(within(dialog).queryByText("Profondeur")).toBeNull();
    expect(within(dialog).queryByText("Budget")).toBeNull();
  });

  it("nomme l'auteur de chaque message : Vous, Tri, Agent, Relecteur", async () => {
    const comments = [
      { id: 1, card_id: 1, author: "user", body: "Message de l'élève", created_at: "2026-12-01T10:00:00Z" },
      { id: 2, card_id: 1, author: "triage", body: "Question du tri", created_at: "2026-12-01T10:01:00Z" },
      { id: 3, card_id: 1, author: "worker", body: "Réponse de l'agent", created_at: "2026-12-01T10:02:00Z" },
      { id: 4, card_id: 1, author: "reviewer", body: "Avis du relecteur", created_at: "2026-12-01T10:03:00Z" },
    ];
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire", { comments }) },
    });
    mount(http);

    const { dialog } = await openDrawer("Rapport solaire");

    await within(dialog).findByText("Message de l'élève");
    expect(within(dialog).getByText("Vous")).toBeInTheDocument();
    expect(within(dialog).getByText("Tri")).toBeInTheDocument();
    expect(within(dialog).getByText("Agent")).toBeInTheDocument();
    expect(within(dialog).getByText("Relecteur")).toBeInTheDocument();
    expect(within(dialog).getByText("Réponse de l'agent")).toBeInTheDocument();
  });

  it("replie les exécutions sous le coût total et les déplie au clic", async () => {
    const runs = [{ id: 7, card_id: 1, status: "succeeded", cost_usd: 0.3 }];
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire", { runs, total_cost_usd: 0.42 }) },
    });
    mount(http);

    const { user, dialog } = await openDrawer("Rapport solaire");

    const toggle = await within(dialog).findByRole("button", { name: /Exécutions/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle.textContent).toMatch(/0,42/);
    expect(within(dialog).queryByText(/0,30/)).toBeNull();

    await user.click(toggle);

    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(await within(dialog).findByText(/0,30/)).toBeInTheDocument();
  });
});

describe("relecture du détail", () => {
  it("relit le détail toutes les 5 s et affiche le nouveau commentaire", async () => {
    const comments: unknown[] = [];
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": () => ({ status: 200, body: detail(1, "Rapport solaire", { comments }) }),
    });
    mount(http);

    const { dialog } = await openDrawer("Rapport solaire");
    await waitFor(() => expect(detailRequests(http, 1)).toBeGreaterThanOrEqual(1));
    const before = detailRequests(http, 1);
    comments.push({ id: 9, card_id: 1, author: "worker", body: "Arrivé après coup", created_at: "2026-12-01T10:05:00Z" });

    await advance(5_000);

    expect(detailRequests(http, 1)).toBe(before + 1);
    expect(await within(dialog).findByText("Arrivé après coup")).toBeInTheDocument();
  });

  it("n'envoie plus aucune lecture du détail après la fermeture", async () => {
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire") },
    });
    mount(http);
    const { user, dialog } = await openDrawer("Rapport solaire");
    await within(dialog).findByText("Description de la carte");

    await user.click(within(dialog).getByRole("button", { name: "Fermer" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const after = detailRequests(http, 1);

    await advance(15_000);

    expect(detailRequests(http, 1)).toBe(after);
  });
});

describe("fermeture et focus", () => {
  it("Échap ferme le tiroir, rend le focus à la carte et remet l'adresse à /", async () => {
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire") },
    });
    mount(http);
    const { user, tile, dialog } = await openDrawer("Rapport solaire");
    await within(dialog).findByText("Description de la carte");

    await user.keyboard("{Escape}");

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(tile.contains(document.activeElement)).toBe(true);
    expect(window.location.pathname).toBe("/");
  });

  it("« Fermer » ferme le tiroir, rend le focus à la carte et remet l'adresse à /", async () => {
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire") },
    });
    mount(http);
    const { user, tile, dialog } = await openDrawer("Rapport solaire");
    await within(dialog).findByText("Description de la carte");

    await user.click(within(dialog).getByRole("button", { name: "Fermer" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(tile.contains(document.activeElement)).toBe(true);
    expect(window.location.pathname).toBe("/");
  });

  it("garde le focus dans le tiroir tant qu'il est ouvert", async () => {
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire") },
    });
    mount(http);
    const { user, dialog } = await openDrawer("Rapport solaire");
    await within(dialog).findByText("Description de la carte");

    for (let i = 0; i < 8; i += 1) {
      await user.tab();
      expect(dialog.contains(document.activeElement)).toBe(true);
    }
  });
});

describe("texte hostile (I1)", () => {
  it("affiche en texte une description et des commentaires piégés, sans créer d'élément", async () => {
    const img = "<img src=x onerror=alert(1)>";
    const script = "<script>alert(2)</script>";
    const comments = [
      { id: 1, card_id: 1, author: "worker", body: img, created_at: "2026-12-01T10:00:00Z" },
      { id: 2, card_id: 1, author: "reviewer", body: script, created_at: "2026-12-01T10:01:00Z" },
    ];
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire", { description: img, comments }) },
    });
    mount(http);

    const { dialog } = await openDrawer("Rapport solaire");

    expect(await within(dialog).findByText(script)).toBeInTheDocument();
    expect(within(dialog).getAllByText(img)).toHaveLength(2);
    expect(dialog.querySelector("img, script")).toBeNull();
  });
});

describe("nonce de style (I7)", () => {
  it("donne à chaque <style> injecté le nonce de la balise <meta name=csp-nonce>", async () => {
    const meta = document.createElement("meta");
    meta.setAttribute("name", "csp-nonce");
    meta.setAttribute("content", "nonce-de-test-abc123");
    document.head.appendChild(meta);
    const http = drawerHttp([card(1, "Rapport solaire")], {
      "GET /api/cards/1": { status: 200, body: detail(1, "Rapport solaire") },
    });
    mount(http);

    const { dialog } = await openDrawer("Rapport solaire");
    await within(dialog).findByText("Description de la carte");

    const styles = Array.from(document.querySelectorAll("style"));
    expect(styles.length).toBeGreaterThan(0);
    for (const style of styles) expect(style.getAttribute("nonce")).toBe("nonce-de-test-abc123");
  });
});
