import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import { createFakeHttp, type FakeHttp } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

declare module "vitest" {
  interface TaskMeta {
    factory_green_ok?: string;
  }
}

const ADMIN = { email: "admin@example.com", role: "admin" };
const MEMBER = { email: "proche@example.com", role: "member" };
const SCHEDULE = { spent_usd: 1.25, daily_budget_usd: 8, source: "api_key", paused_until: null };

function card(id: number, title: string, status: string, over: Record<string, unknown> = {}) {
  return {
    id,
    role: "report",
    title,
    description: "Description de la carte",
    status,
    failed: false,
    failure_reason: null,
    revision_count: 0,
    workflow_override: null,
    max_budget_usd: null,
    params: { task_type: "create_report", subject: null, goal: null, audience: null, depth: null, output_format: "md" },
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    stage: null,
    retouch_count: 0,
    owner_id: 1,
    deleted_at: null,
    ...over,
  };
}

const CARDS = [
  card(1, "Rapport A", "todo"),
  card(2, "Rapport B", "in_review"),
  card(3, "Rapport C", "done"),
];

function boardHttp(me: { email: string; role: string }): FakeHttp {
  return createFakeHttp({
    "GET /api/me": { status: 200, body: me },
    "GET /api/cards": { status: 200, body: { cards: CARDS } },
    "GET /api/cards/1": { status: 200, body: { ...CARDS[0], comments: [], runs: [], total_cost_usd: 0 } },
    "GET /api/schedule": { status: 200, body: SCHEDULE },
    "GET /api/admin/users": { status: 200, body: { users: [] } },
    "GET /api/admin/invitations": { status: 200, body: { invitations: [] } },
    "GET /api/admin/settings": { status: 200, body: { api_key_daily_budget_usd: 5 } },
  });
}

/** jsdom n'a pas matchMedia : le test fixe la largeur de la fenêtre (requêtes min-width et max-width). */
function setWidth(width: number) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: (query: string) => {
      const max = /max-width:\s*([\d.]+)px/.exec(query);
      const min = /min-width:\s*([\d.]+)px/.exec(query);
      let matches = false;
      if (max) matches = width <= Number(max[1]);
      else if (min) matches = width >= Number(min[1]);
      return {
        matches,
        media: query,
        onchange: null,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
        addListener: () => undefined,
        removeListener: () => undefined,
        dispatchEvent: () => false,
      };
    },
  });
}

function mount(http: FakeHttp, path = "/") {
  window.history.replaceState({}, "", path);
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

const account = () => screen.queryByRole("button", { name: /compte/i });

async function findAccount(): Promise<HTMLElement> {
  return screen.findByRole("button", { name: /compte/i });
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  // jsdom n'a ni ResizeObserver ni la capture de pointeur que Radix utilise.
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  Element.prototype.hasPointerCapture = () => false;
  Element.prototype.releasePointerCapture = () => undefined;
  Element.prototype.scrollIntoView = () => undefined;
});

afterEach(() => {
  Reflect.deleteProperty(window, "matchMedia");
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("menu « Compte » sous 900 px", () => {
  it("montre un bouton « Compte » à 390 px et cache « Se déconnecter » tant que le menu est fermé", async () => {
    setWidth(390);
    mount(boardHttp(ADMIN));

    expect(await findAccount()).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Se déconnecter" })).toBeNull();
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("ouvre le menu au clic avec l'adresse, Tableau, Administration et Se déconnecter pour un admin", async () => {
    setWidth(390);
    mount(boardHttp(ADMIN));
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });

    await user.click(await findAccount());

    const menu = await screen.findByRole("menu");
    expect(within(menu).getByText(ADMIN.email)).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Tableau" })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Administration" })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Se déconnecter" })).toBeInTheDocument();
  });

  it("n'offre pas « Administration » à un proche", async () => {
    setWidth(390);
    mount(boardHttp(MEMBER));
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });

    await user.click(await findAccount());

    const menu = await screen.findByRole("menu");
    expect(within(menu).getByText(MEMBER.email)).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Tableau" })).toBeInTheDocument();
    expect(within(menu).queryByRole("menuitem", { name: "Administration" })).toBeNull();
    expect(within(menu).getByRole("menuitem", { name: "Se déconnecter" })).toBeInTheDocument();
  });

  it("« Se déconnecter » du menu ferme la session et ramène à la connexion", async () => {
    setWidth(390);
    const http = boardHttp(ADMIN);
    mount(http);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });

    await user.click(await findAccount());
    await user.click(await screen.findByRole("menuitem", { name: "Se déconnecter" }));

    await waitFor(() => expect(http.log.some((r) => r.method === "DELETE" && r.url === "/api/session")).toBe(true));
    await waitFor(() => expect(screen.queryByText("Rapport A")).toBeNull());
  });

  it("« Administration » du menu ouvre la page d'administration", async () => {
    setWidth(390);
    mount(boardHttp(ADMIN));
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });

    await user.click(await findAccount());
    await user.click(await screen.findByRole("menuitem", { name: "Administration" }));

    await waitFor(() => expect(window.location.pathname).toBe("/administration"));
  });

  it("« Tableau » du menu ramène au tableau depuis l'administration", async () => {
    setWidth(390);
    mount(boardHttp(ADMIN), "/administration");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });

    await user.click(await findAccount());
    await user.click(await screen.findByRole("menuitem", { name: "Tableau" }));

    await waitFor(() => expect(window.location.pathname).toBe("/"));
    expect(await screen.findByText("Rapport A")).toBeInTheDocument();
  });

  it("sépare les deux modes à 899 px (mobile) et 900 px (bureau)", async () => {
    setWidth(899);
    const first = mount(boardHttp(ADMIN));
    expect(await findAccount()).toBeInTheDocument();
    first.unmount();

    setWidth(900);
    mount(boardHttp(ADMIN));
    expect(await screen.findByText("Rapport A")).toBeInTheDocument();
    expect(account()).toBeNull();
  });
});

describe("menu « Compte » au clavier", () => {
  it("s'ouvre par Entrée, se parcourt aux flèches et rend le focus au bouton par Échap", async () => {
    setWidth(390);
    mount(boardHttp(ADMIN));
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const trigger = await findAccount();

    trigger.focus();
    await user.keyboard("{Enter}");

    const menu = await screen.findByRole("menu");
    const items = within(menu).getAllByRole("menuitem");
    await waitFor(() => expect(items).toContain(document.activeElement));
    const first = document.activeElement;

    await user.keyboard("{ArrowDown}");
    expect(items).toContain(document.activeElement);
    expect(document.activeElement).not.toBe(first);

    await user.keyboard("{ArrowUp}");
    expect(document.activeElement).toBe(first);

    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
    expect(document.activeElement).toBe(trigger);
  });

  it("annonce l'état du menu par aria-expanded", async () => {
    setWidth(390);
    mount(boardHttp(ADMIN));
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const trigger = await findAccount();

    expect(trigger).toHaveAttribute("aria-expanded", "false");
    trigger.focus();
    await user.keyboard("{Enter}");

    await screen.findByRole("menu");
    expect(trigger).toHaveAttribute("aria-expanded", "true");
  });
});

describe("au-dessus de 900 px", () => {
  it("ne montre aucun bouton « Compte » et garde « Se déconnecter » dans la barre", async ({ task }) => {
    task.meta.factory_green_ok = "contrôle : la barre du bureau existe déjà sans menu « Compte » et doit le rester";
    setWidth(1440);
    mount(boardHttp(ADMIN));

    expect(await screen.findByText("Rapport A")).toBeInTheDocument();
    expect(account()).toBeNull();
    expect(screen.getByRole("button", { name: "Se déconnecter" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Administration" })).toBeInTheDocument();
  });
});

describe("accessibilité", () => {
  it("donne un nom accessible à chaque bouton du tableau, du bureau et du téléphone", async ({ task }) => {
    task.meta.factory_green_ok = "contrôle : les boutons du tableau portent déjà un texte ; le test garde cette propriété";
    for (const width of [1440, 390]) {
      setWidth(width);
      const view = mount(boardHttp(ADMIN));
      expect(await screen.findByText("Rapport A")).toBeInTheDocument();

      const all = screen.getAllByRole("button");
      const named = screen.getAllByRole("button", { name: /\S/ });
      expect(named.length).toBe(all.length);
      view.unmount();
    }
  });

  it("donne un nom accessible à chaque bouton du tiroir ouvert", async ({ task }) => {
    task.meta.factory_green_ok = "contrôle : les boutons du tiroir portent déjà un nom ; le test garde cette propriété";
    setWidth(1440);
    mount(boardHttp(ADMIN), "/cartes/1");

    const dialog = await screen.findByRole("dialog", { name: /Rapport A/ });
    const all = within(dialog).getAllByRole("button");
    const named = within(dialog).getAllByRole("button", { name: /\S/ });
    expect(named.length).toBe(all.length);
  });

  it("permet le parcours Tab, Entrée, Échap : ouvrir une carte, rester dans le tiroir, fermer, retrouver la carte", async ({
    task,
  }) => {
    task.meta.factory_green_ok = "contrôle : le parcours au clavier existe depuis le ticket 06 et doit rester complet";
    setWidth(1440);
    mount(boardHttp(ADMIN));
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const opener = await screen.findByRole("button", { name: "Rapport A" });

    opener.focus();
    await user.keyboard("{Enter}");
    const dialog = await screen.findByRole("dialog", { name: /Rapport A/ });

    for (let i = 0; i < 12; i += 1) {
      await user.tab();
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }

    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Rapport A" }));
  });
});
