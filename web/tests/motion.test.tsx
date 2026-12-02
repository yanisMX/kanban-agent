import { act, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import { createFakeHttp, type FakeHttp } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

declare module "vitest" {
  interface TaskMeta {
    factory_green_ok?: string;
  }
}

type Overrides = Record<string, unknown>;

/** Carte telle que la renvoie `GET /api/cards` (forme du contrat). */
function card(id: number, title: string, over: Overrides = {}) {
  return {
    id,
    role: "report",
    title,
    description: "Description",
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
    },
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    stage: null,
    retouch_count: 0,
    owner_id: 1,
    deleted_at: null,
    ...over,
  };
}

const SCHEDULE = { spent_usd: 1.25, daily_budget_usd: 8, source: "api_key", paused_until: null };

/** Les cartes renvoyées changent avec `state.cards` : un test les modifie entre deux lectures. */
function liveBoard(state: { cards: unknown[] }): FakeHttp {
  return createFakeHttp({
    "GET /api/cards": () => ({ status: 200, body: { cards: state.cards } }),
    "GET /api/schedule": { status: 200, body: SCHEDULE },
  });
}

/** jsdom n'a pas matchMedia : le test fixe `prefers-reduced-motion`. */
function setReducedMotion(reduce: boolean) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: (query: string) => ({
      matches: reduce && query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
    }),
  });
}

function mount(http: FakeHttp) {
  window.history.replaceState({}, "", "/");
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

const column = (name: RegExp) => screen.getByRole("region", { name });
const cardIn = (region: HTMLElement, title: string) => {
  const article = within(region).getByText(title).closest("article");
  if (article === null) throw new Error(`carte « ${title} » sans élément article`);
  return article;
};

/** Région d'annonce polie : le test la trouve par son attribut ARIA. */
function liveRegion(): HTMLElement {
  const region = document.querySelector<HTMLElement>('[aria-live="polite"]');
  expect(region, "région aria-live polie absente").not.toBeNull();
  return region as HTMLElement;
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  setReducedMotion(false);
});

afterEach(() => {
  Reflect.deleteProperty(window, "matchMedia");
  vi.useRealTimers();
});

describe("mouvement d'une carte entre colonnes", () => {
  async function moveAndCheck(reduce: boolean) {
    setReducedMotion(reduce);
    const state = { cards: [card(1, "Carte mobile", { status: "todo" })] };
    mount(liveBoard(state));
    await screen.findByRole("region", { name: /^À faire/ });
    // Le mouvement s'appuie sur une région d'annonce : sans elle, la fonction n'existe pas.
    liveRegion();

    state.cards = [card(1, "Carte mobile", { status: "in_progress" })];
    await advance(5_000);

    expect(within(column(/^En cours/)).getByText("Carte mobile")).toBeInTheDocument();
    expect(within(column(/^À faire/)).queryByText("Carte mobile")).toBeNull();
    expect(screen.getAllByText("Carte mobile")).toHaveLength(1);
    expect(screen.getAllByRole("article")).toHaveLength(1);
  }

  it("la carte change de colonne, présente une seule fois, avec animation permise", async () => {
    await moveAndCheck(false);
  });

  it("la carte change de colonne, présente une seule fois, sous prefers-reduced-motion", async () => {
    await moveAndCheck(true);
  });
});

describe("agent au travail", () => {
  it("affiche la phase « tri » d'une carte en phase de tri", async () => {
    mount(liveBoard({ cards: [card(1, "Carte triée", { status: "in_progress", stage: "triage" })] }));

    const tile = cardIn(await screen.findByRole("region", { name: /^En cours/ }), "Carte triée");
    expect(tile.textContent).toMatch(/Agent au travail\s*[—-]\s*tri/);
  });

  it("affiche la phase « travail » d'une carte en phase de travail", async () => {
    mount(liveBoard({ cards: [card(1, "Carte active", { status: "in_progress", stage: "work" })] }));

    const tile = cardIn(await screen.findByRole("region", { name: /^En cours/ }), "Carte active");
    expect(tile.textContent).toMatch(/Agent au travail\s*[—-]\s*travail/);
  });

  it("affiche la phase « relecture » d'une carte en phase de relecture", async () => {
    mount(liveBoard({ cards: [card(1, "Carte relue", { status: "in_progress", stage: "review" })] }));

    const tile = cardIn(await screen.findByRole("region", { name: /^En cours/ }), "Carte relue");
    expect(tile.textContent).toMatch(/Agent au travail\s*[—-]\s*relecture/);
  });

  it("affiche une barre de progression indéterminée (sans aria-valuenow)", async () => {
    mount(liveBoard({ cards: [card(1, "Carte active", { status: "in_progress", stage: "work" })] }));

    const tile = cardIn(await screen.findByRole("region", { name: /^En cours/ }), "Carte active");
    const bar = within(tile).getByRole("progressbar");
    expect(bar).not.toHaveAttribute("aria-valuenow");
  });

  it("garde le texte de phase mais retire la barre sous prefers-reduced-motion", async () => {
    setReducedMotion(true);
    mount(liveBoard({ cards: [card(1, "Carte active", { status: "in_progress", stage: "work" })] }));

    const tile = cardIn(await screen.findByRole("region", { name: /^En cours/ }), "Carte active");
    expect(tile.textContent).toMatch(/Agent au travail\s*[—-]\s*travail/);
    expect(within(tile).queryByRole("progressbar")).toBeNull();
  });

  it("n'affiche ni indicateur ni barre pour une carte sans stage", async ({ task }) => {
    task.meta.factory_green_ok = "caractérise l'absence d'indicateur sur une carte sans stage, vraie avant le ticket";
    mount(liveBoard({ cards: [card(1, "Carte calme", { status: "in_progress", stage: null })] }));

    const tile = cardIn(await screen.findByRole("region", { name: /^En cours/ }), "Carte calme");
    expect(tile.textContent).not.toMatch(/Agent au travail/);
    expect(within(tile).queryByRole("progressbar")).toBeNull();
  });

  it.each(["work", "triage"])("n'affiche ni indicateur ni barre pour une carte en échec au stage %s", async (stage) => {
    mount(liveBoard({ cards: [card(1, "Carte échouée", { status: "in_progress", failed: true, stage })] }));

    const tile = cardIn(await screen.findByRole("region", { name: /^En cours/ }), "Carte échouée");
    expect(tile.textContent).not.toMatch(/Agent au travail/);
    expect(within(tile).queryByRole("progressbar")).toBeNull();
  });

  it("affiche l'indicateur apparu à la lecture suivante, quand le stage arrive", async () => {
    const state = { cards: [card(1, "Carte lancée", { status: "in_progress", stage: null })] };
    mount(liveBoard(state));
    await screen.findByRole("region", { name: /^En cours/ });

    state.cards = [card(1, "Carte lancée", { status: "in_progress", stage: "triage" })];
    await advance(5_000);

    const tile = cardIn(column(/^En cours/), "Carte lancée");
    expect(tile.textContent).toMatch(/Agent au travail\s*[—-]\s*tri/);
    expect(within(tile).getByRole("progressbar")).toBeInTheDocument();
  });
});

describe("annonce des changements de statut", () => {
  it("n'annonce rien au premier chargement", async () => {
    mount(
      liveBoard({
        cards: [card(1, "Carte déjà là", { status: "in_progress" }), card(2, "Autre", { status: "done" })],
      }),
    );
    await screen.findByRole("region", { name: /^En cours/ });

    expect(liveRegion().textContent?.trim()).toBe("");
  });

  it("annonce, dans la région polie, la carte et sa nouvelle colonne", async () => {
    const state = { cards: [card(1, "Carte mobile", { status: "todo" })] };
    mount(liveBoard(state));
    await screen.findByRole("region", { name: /^À faire/ });

    state.cards = [card(1, "Carte mobile", { status: "in_progress" })];
    await advance(5_000);

    const text = liveRegion().textContent ?? "";
    expect(text).toContain("Carte mobile");
    expect(text).toContain("En cours");
  });

  it("annonce aussi sous prefers-reduced-motion", async () => {
    setReducedMotion(true);
    const state = { cards: [card(1, "Carte mobile", { status: "in_progress" })] };
    mount(liveBoard(state));
    await screen.findByRole("region", { name: /^En cours/ });

    state.cards = [card(1, "Carte mobile", { status: "in_review" })];
    await advance(5_000);

    const text = liveRegion().textContent ?? "";
    expect(text).toContain("Carte mobile");
    expect(text).toContain("En revue");
  });

  it("annonce chacune de deux cartes qui changent en même temps", async () => {
    const state = {
      cards: [card(1, "Première", { status: "todo" }), card(2, "Seconde", { status: "in_progress" })],
    };
    mount(liveBoard(state));
    await screen.findByRole("region", { name: /^À faire/ });

    state.cards = [card(1, "Première", { status: "in_progress" }), card(2, "Seconde", { status: "in_review" })];
    await advance(5_000);

    const text = liveRegion().textContent ?? "";
    expect(text).toContain("Première");
    expect(text).toContain("Seconde");
  });

  it("n'annonce rien quand une lecture ne change aucun statut", async () => {
    const state = { cards: [card(1, "Carte stable", { status: "in_progress" })] };
    mount(liveBoard(state));
    await screen.findByRole("region", { name: /^En cours/ });
    liveRegion();

    await advance(10_000);

    expect(liveRegion().textContent?.trim()).toBe("");
  });

  it("vide l'annonce à la lecture suivante quand aucun statut ne change", async ({ task }) => {
    task.meta.factory_green_ok = "comportement existant : le message est remplacé à chaque lecture";
    const state = { cards: [card(1, "Carte mobile", { status: "todo" })] };
    mount(liveBoard(state));
    await screen.findByRole("region", { name: /^À faire/ });

    state.cards = [card(1, "Carte mobile", { status: "in_progress" })];
    await advance(5_000);
    expect(liveRegion().textContent ?? "").toContain("Carte mobile");

    await advance(5_000);
    expect(liveRegion().textContent?.trim()).toBe("");
  });

  it("n'annonce pas l'arrivée d'une nouvelle carte comme un changement de statut", async () => {
    const state = { cards: [card(1, "Carte ancienne", { status: "todo" })] };
    mount(liveBoard(state));
    await screen.findByRole("region", { name: /^À faire/ });
    liveRegion();

    state.cards = [card(1, "Carte ancienne", { status: "todo" }), card(2, "Carte neuve", { status: "todo" })];
    await advance(5_000);

    expect(screen.getByText("Carte neuve")).toBeInTheDocument();
    expect(liveRegion().textContent ?? "").not.toContain("Carte neuve");
  });
});
