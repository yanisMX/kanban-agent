import { act, render, screen, within } from "@testing-library/react";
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

const SCHEDULE = { spent_usd: 1.25, daily_budget_usd: 8, source: "api_key", paused_until: null };

function boardHttp(cards: unknown[], schedule: Overrides = {}, extra: Record<string, Handler> = {}): FakeHttp {
  return createFakeHttp({
    "GET /api/cards": { status: 200, body: { cards } },
    "GET /api/schedule": { status: 200, body: { ...SCHEDULE, ...schedule } },
    ...extra,
  });
}

function mount(http: FakeHttp) {
  window.history.replaceState({}, "", "/");
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

function setVisibility(state: "visible" | "hidden", notify = true) {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => state });
  if (notify) document.dispatchEvent(new Event("visibilitychange"));
}

const cardsRequests = (http: FakeHttp) =>
  http.log.filter((r) => r.method === "GET" && r.url === "/api/cards").length;
const scheduleRequests = (http: FakeHttp) =>
  http.log.filter((r) => r.method === "GET" && r.url === "/api/schedule").length;

const column = (name: RegExp) => screen.getByRole("region", { name });
const cardIn = (region: HTMLElement, title: string) => {
  const article = within(region).getByText(title).closest("article");
  if (article === null) throw new Error(`carte « ${title} » sans élément article`);
  return article;
};

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  setVisibility("visible", false);
});

afterEach(() => {
  Reflect.deleteProperty(document, "visibilityState");
  vi.useRealTimers();
});

describe("colonnes et compteurs", () => {
  it("affiche les 4 colonnes dans l'ordre, chacune avec son compteur", async () => {
    mount(
      boardHttp([
        card(1, "Une à faire", { status: "todo" }),
        card(2, "Une en cours", { status: "in_progress" }),
        card(3, "Une en revue", { status: "in_review" }),
        card(4, "Une terminée A", { status: "done" }),
        card(5, "Une terminée B", { status: "done" }),
      ]),
    );

    await screen.findByRole("region", { name: /^À faire/ });
    const headings = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent ?? "");
    expect(headings).toEqual([
      expect.stringMatching(/^À faire\s*1$/),
      expect.stringMatching(/^En cours\s*1$/),
      expect.stringMatching(/^En revue\s*1$/),
      expect.stringMatching(/^Terminé\s*2$/),
    ]);
    expect(within(column(/^En cours/)).getByText("Une en cours")).toBeInTheDocument();
    expect(within(column(/^En revue/)).getByText("Une en revue")).toBeInTheDocument();
    expect(within(column(/^Terminé/)).getByText("Une terminée A")).toBeInTheDocument();
    expect(within(column(/^Terminé/)).getByText("Une terminée B")).toBeInTheDocument();
  });

  it("range les cartes needs_info dans « À faire », sous « Précisions demandées », et les compte", async () => {
    mount(
      boardHttp([
        card(1, "Carte à faire", { status: "todo" }),
        card(2, "Carte avec question", { status: "needs_info" }),
        card(3, "Autre question", { status: "needs_info" }),
      ]),
    );

    const todo = await screen.findByRole("region", { name: /^À faire/ });
    expect(screen.getByRole("heading", { name: /^À faire\s*3$/ })).toBeInTheDocument();
    const subHeading = within(todo).getByRole("heading", { name: /^Précisions demandées/ });
    const plain = within(todo).getByText("Carte à faire");
    const asked = within(todo).getByText("Carte avec question");
    const askedToo = within(todo).getByText("Autre question");
    const after = Node.DOCUMENT_POSITION_FOLLOWING;
    expect(plain.compareDocumentPosition(subHeading) & after).toBeTruthy();
    expect(subHeading.compareDocumentPosition(asked) & after).toBeTruthy();
    expect(subHeading.compareDocumentPosition(askedToo) & after).toBeTruthy();
  });

  it("n'affiche pas « Précisions demandées » sans carte needs_info", async () => {
    mount(boardHttp([card(1, "Carte à faire", { status: "todo" })]));

    await screen.findByRole("region", { name: /^À faire/ });
    expect(screen.getByText("Carte à faire")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Précisions demandées/ })).toBeNull();
  });
});

describe("contenu d'une carte", () => {
  it("affiche le titre, le type et le format en français", async () => {
    mount(boardHttp([card(7, "Comparer les VPS", { params: { task_type: "benchmark", output_format: "pdf" } })]));

    const region = await screen.findByRole("region", { name: /^À faire/ });
    const tile = cardIn(region, "Comparer les VPS");
    expect(within(tile).getByText("Comparatif")).toBeInTheDocument();
    expect(within(tile).getByText("PDF")).toBeInTheDocument();
  });

  it("affiche la valeur brute d'un type inconnu du front", async () => {
    mount(boardHttp([card(7, "Type nouveau", { params: { task_type: "audit_secu", output_format: "md" } })]));

    const region = await screen.findByRole("region", { name: /^À faire/ });
    expect(within(cardIn(region, "Type nouveau")).getByText("audit_secu")).toBeInTheDocument();
  });

  it("pose la pastille d'état : question du tri, prêt à valider, échec, et rien sinon", async () => {
    mount(
      boardHttp([
        card(1, "Carte question", { status: "needs_info" }),
        card(2, "Carte relue", { status: "in_review" }),
        card(3, "Carte ratée", { status: "in_progress", failed: true, failure_reason: "too_many_rejections" }),
        card(4, "Carte neutre", { status: "todo" }),
      ]),
    );

    const todo = await screen.findByRole("region", { name: /^À faire/ });
    expect(within(cardIn(todo, "Carte question")).getByText("Question du tri")).toBeInTheDocument();
    expect(within(cardIn(column(/^En revue/), "Carte relue")).getByText("Prêt à valider")).toBeInTheDocument();
    expect(within(cardIn(column(/^En cours/), "Carte ratée")).getByText(/Échec/)).toBeInTheDocument();
    const neutral = cardIn(todo, "Carte neutre");
    expect(within(neutral).queryByText("Question du tri")).toBeNull();
    expect(within(neutral).queryByText("Prêt à valider")).toBeNull();
    expect(within(neutral).queryByText(/Échec/)).toBeNull();
  });

  it("affiche un titre hostile comme du texte, sans créer d'élément (I1)", async () => {
    const img = "<img src=x onerror=alert(1)>";
    const script = "<script>window.__pwned = 1</script>";
    mount(boardHttp([card(1, img, { status: "todo" }), card(2, script, { status: "in_review" })]));

    await screen.findByRole("region", { name: /^À faire/ });
    expect(screen.getByText(img)).toBeInTheDocument();
    expect(screen.getByText(script)).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("script")).toBeNull();
    expect((window as unknown as { __pwned?: number }).__pwned).toBeUndefined();
  });
});

describe("état vide", () => {
  it("explique comment créer une première carte et propose « Nouvelle carte »", async () => {
    mount(boardHttp([]));

    expect(await screen.findByText(/première carte/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nouvelle carte" })).toBeInTheDocument();
  });

  it("n'affiche pas l'état vide quand il y a des cartes", async () => {
    mount(boardHttp([card(1, "Une carte", { status: "todo" })]));

    await screen.findByRole("region", { name: /^À faire/ });
    expect(screen.queryByText(/première carte/i)).toBeNull();
  });
});

describe("budget dans la barre du haut", () => {
  it("affiche la dépense du jour et le plafond", async () => {
    mount(boardHttp([], { spent_usd: 1.25, daily_budget_usd: 8 }));

    expect(await screen.findByText(/1,25\s\$\s*\/\s*8,00\s\$/)).toBeInTheDocument();
  });

  it("n'annonce aucune pause quand paused_until est absent", async () => {
    mount(boardHttp([], { paused_until: null }));

    await screen.findByText(/1,25\s\$\s*\/\s*8,00\s\$/);
    expect(screen.queryByText(/pause/i)).toBeNull();
  });

  it("annonce la fin de la pause en heure locale (TZ=UTC)", async () => {
    mount(boardHttp([], { paused_until: "2026-12-01T16:30:00+02:00" }));

    const pause = await screen.findByText(/pause/i);
    expect(pause.textContent).toMatch(/14:30/);
    expect(pause.textContent).not.toMatch(/16:30/);
  });
});

describe("rafraîchissement toutes les 5 s", () => {
  it("lit tout de suite, puis envoie 4 lectures des cartes et du budget en 15 s onglet visible", async () => {
    const http = boardHttp([card(1, "Une carte")]);
    mount(http);
    await screen.findByRole("region", { name: /^À faire/ });
    const cardsBefore = cardsRequests(http);
    const scheduleBefore = scheduleRequests(http);
    expect(cardsBefore).toBe(1);
    expect(scheduleBefore).toBe(1);

    await advance(15_000);

    expect(cardsRequests(http) - cardsBefore).toBe(3);
    expect(scheduleRequests(http) - scheduleBefore).toBe(3);
  });

  it("n'envoie aucune requête en 20 s onglet caché", async () => {
    const http = boardHttp([card(1, "Une carte")]);
    mount(http);
    await screen.findByRole("region", { name: /^À faire/ });

    setVisibility("hidden");
    await advance(100);
    const before = http.log.length;
    await advance(20_000);

    expect(http.log).toHaveLength(before);
  });

  it("lit aussitôt au retour de l'onglet, une seule fois", async () => {
    const http = boardHttp([card(1, "Une carte")]);
    mount(http);
    await screen.findByRole("region", { name: /^À faire/ });
    setVisibility("hidden");
    await advance(20_000);
    const before = cardsRequests(http);

    setVisibility("visible");
    await advance(100);

    expect(cardsRequests(http) - before).toBe(1);
  });

  it("reprend le rythme de 5 s après le retour de l'onglet", async () => {
    const http = boardHttp([card(1, "Une carte")]);
    mount(http);
    await screen.findByRole("region", { name: /^À faire/ });
    setVisibility("hidden");
    await advance(20_000);
    setVisibility("visible");
    await advance(100);
    const before = cardsRequests(http);

    await advance(10_000);

    expect(cardsRequests(http) - before).toBe(2);
  });

  it("n'envoie pas de lecture pendant qu'une lecture est en cours", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    const http = boardHttp([], {}, {
      "GET /api/cards": async () => {
        await gate;
        return { status: 200, body: { cards: [card(1, "Carte lente")] } };
      },
    });
    mount(http);
    await screen.findByText("eleve@example.com");

    await advance(15_000);
    expect(cardsRequests(http)).toBe(1);

    await act(async () => release());
    expect(await screen.findByText("Carte lente")).toBeInTheDocument();
  });

  it("remplace les cartes à la lecture suivante : la carte change de colonne, une seule fois", async () => {
    let status = "todo";
    const http = boardHttp([], {}, {
      "GET /api/cards": () => ({ status: 200, body: { cards: [card(1, "Carte mobile", { status })] } }),
    });
    mount(http);
    const todo = await screen.findByRole("region", { name: /^À faire/ });
    expect(within(todo).getByText("Carte mobile")).toBeInTheDocument();

    status = "in_progress";
    await advance(5_000);

    expect(within(column(/^En cours/)).getByText("Carte mobile")).toBeInTheDocument();
    expect(within(column(/^À faire/)).queryByText("Carte mobile")).toBeNull();
    expect(screen.getAllByText("Carte mobile")).toHaveLength(1);
    expect(screen.getByRole("heading", { name: /^En cours\s*1$/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /^À faire\s*0$/ })).toBeInTheDocument();
  });
});
