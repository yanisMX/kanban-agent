import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import { createFakeHttp, type FakeHttp, type Handler } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

type Overrides = Record<string, unknown>;

/** Carte telle que la renvoie `GET /api/cards` (forme du contrat). */
function card(id: number, title: string, over: Overrides = {}) {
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

function themeHttp(cards: unknown[], extra: Record<string, Handler> = {}): FakeHttp {
  return createFakeHttp({
    "GET /api/cards": () => ({ status: 200, body: { cards } }),
    "GET /api/schedule": { status: 200, body: SCHEDULE },
    ...extra,
  });
}

function mount(http: FakeHttp, path = "/") {
  window.history.replaceState({}, "", path);
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

/** L'élément ou l'un de ses descendants porte l'une des classes (jeton exact). */
function carries(root: Element, tokens: string[]): boolean {
  const selector = tokens.map((token) => `[class~="${token}"]`).join(", ");
  return root.matches(selector) || root.querySelector(selector) !== null;
}

const tileOf = (title: string): HTMLElement => {
  const tile = screen.getByText(title).closest("article");
  if (tile === null) throw new Error(`carte « ${title} » sans élément article`);
  return tile;
};

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.useRealTimers();
  document.head.querySelectorAll("meta[name='csp-nonce'], style").forEach((node) => node.remove());
});

describe("thème de la maquette v5 : couleurs des jetons", () => {
  it("met la carte créée en anneau sur l'accent, et pas les autres", async () => {
    const cards: unknown[] = [card(1, "Existante")];
    const http = themeHttp(cards, {
      "POST /api/cards": (request) => {
        const sent = JSON.parse(request.body ?? "{}") as { title: string };
        const created = card(2, sent.title);
        cards.push(created);
        return { status: 201, body: created };
      },
    });
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const buttons = await screen.findAllByRole("button", { name: "Nouvelle carte" });
    const first = buttons[0];
    if (first === undefined) throw new Error("aucun bouton « Nouvelle carte »");
    await user.click(first);
    const dialog = await screen.findByRole("dialog", { name: /Nouvelle carte/ });
    await user.type(within(dialog).getByLabelText(/^Titre/), "Rapport éolien");
    await user.type(within(dialog).getByLabelText(/^Description/), "Étudier l'éolien en mer");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: /^Type/ }), "create_report");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: /^Format/ }), "pdf");
    await user.click(within(dialog).getByRole("button", { name: /^Créer/ }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await screen.findByText("Rapport éolien");

    expect(carries(tileOf("Rapport éolien"), ["ring-accent"])).toBe(true);
    expect(carries(tileOf("Existante"), ["ring-accent"])).toBe(false);
  });

  it("colore une carte en Échec avec --bad, et pas une carte neutre", async () => {
    mount(
      themeHttp([
        card(1, "Carte ratée", { status: "in_progress", failed: true, failure_reason: "too_many_rejections" }),
        card(2, "Carte neutre"),
      ]),
    );
    await screen.findByText("Carte ratée");

    const bad = ["text-bad", "border-bad", "bg-bad-soft", "ring-bad"];
    expect(carries(tileOf("Carte ratée"), bad)).toBe(true);
    expect(carries(tileOf("Carte neutre"), bad)).toBe(false);
  });

  it("colore « Agent au travail » avec --agent", async () => {
    mount(themeHttp([card(1, "Carte active", { status: "in_progress", stage: "work" })]));

    const label = await screen.findByText(/Agent au travail — /);

    expect(label.closest('[class~="text-agent"]')).not.toBeNull();
  });
});

describe("thème de la maquette v5 : reprises de la review 10-3", () => {
  it("donne une marge horizontale à la barre du haut", async () => {
    const { container } = mount(themeHttp([card(1, "Carte")]));
    await screen.findByText("Carte");

    const header = container.querySelector("header");
    if (header === null) throw new Error("pas de barre du haut");

    expect(header.className).toMatch(/(^|\s)px-(\d|\[)/);
  });

  it("réserve le plein écran sous 900 px au tiroir, par une classe propre", async () => {
    const css = readFileSync(resolve(__dirname, "../src/styles/index.css"), "utf8");
    const selectors = [...css.matchAll(/([^{}]+)\{[^{}]*100dvh[^{}]*\}/g)].map((m) => m[1] ?? "");
    const classes = selectors.flatMap((selector) => [...selector.matchAll(/\.([\w-]+)/g)].map((m) => m[1] ?? ""));
    mount(themeHttp([card(1, "Rapport solaire")], { "GET /api/cards/1": { status: 200, body: { ...card(1, "Rapport solaire"), comments: [], runs: [], total_cost_usd: 0 } } }));
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await screen.findByText("Rapport solaire");
    await user.click(screen.getByText("Rapport solaire"));
    const dialog = await screen.findByRole("dialog", { name: /Rapport solaire/ });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(classes.length).toBeGreaterThan(0);
    expect(classes.some((name) => dialog.classList.contains(name))).toBe(true);
  });
});
