import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import { createFakeHttp, type FakeHttp, type Handler, type LoggedRequest } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

const ADMIN = { email: "admin@example.com", role: "admin" };
const MEMBER = { email: "proche@example.com", role: "member" };
const HOSTILE = "<img src=x onerror=alert(1)>@example.com";
const HOSTILE_DETAIL = "<script>alert('detail')</script> refusé";

declare module "vitest" {
  interface TaskMeta {
    factory_green_ok?: string;
  }
}

type Account = {
  id: number;
  email: string;
  role: string;
  status: string;
  daily_budget_usd: number;
  spent_today_usd: number;
};

function accounts(): [Account, Account] {
  return [
    { id: 1, email: "admin@example.com", role: "admin", status: "active", daily_budget_usd: 3, spent_today_usd: 0.5 },
    { id: 2, email: "proche@example.com", role: "member", status: "active", daily_budget_usd: 1, spent_today_usd: 0.25 },
  ];
}

function refusal(status: number, detail: string): Handler {
  return { status, body: { error: "refused", detail } };
}

interface Options {
  me?: { email: string; role: string };
  users?: Account[];
  invitations?: { id: number; email: string }[];
  settings?: { api_key_daily_budget_usd: number };
  /** Remplace une route d'administration (par exemple pour la faire refuser). */
  routes?: Record<string, Handler>;
}

/** Faux serveur d'administration avec état : les lectures suivantes voient les écritures. */
function adminHttp(options: Options = {}): FakeHttp {
  const users: Account[] = options.users ?? accounts();
  let invitations = options.invitations ?? [{ id: 5, email: "ami@example.com" }];
  let settings = options.settings ?? { api_key_daily_budget_usd: 5 };
  return createFakeHttp({
    "GET /api/me": { status: 200, body: options.me ?? ADMIN },
    "GET /api/cards": { status: 200, body: { cards: [] } },
    "GET /api/schedule": { status: 200, body: { spent_usd: 0, daily_budget_usd: 8, source: "api_key", paused_until: null } },
    "GET /api/admin/users": () => ({ status: 200, body: { users } }),
    "PATCH /api/admin/users/2": (request: LoggedRequest) => {
      const target = users.find((account) => account.id === 2);
      Object.assign(target ?? {}, JSON.parse(request.body ?? "{}"));
      return { status: 200, body: target };
    },
    "GET /api/admin/invitations": () => ({ status: 200, body: { invitations } }),
    "POST /api/admin/invitations": (request: LoggedRequest) => {
      const created = { id: 9, email: (JSON.parse(request.body ?? "{}") as { email: string }).email };
      invitations = [...invitations, created];
      return { status: 201, body: created };
    },
    "DELETE /api/admin/invitations/5": () => {
      invitations = invitations.filter((item) => item.id !== 5);
      return { status: 204 };
    },
    "GET /api/admin/settings": () => ({ status: 200, body: settings }),
    "PATCH /api/admin/settings": (request: LoggedRequest) => {
      settings = JSON.parse(request.body ?? "{}") as typeof settings;
      return { status: 200, body: settings };
    },
    ...options.routes,
  });
}

function mount(http: FakeHttp, path = "/administration") {
  window.history.replaceState({}, "", path);
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

function adminRequests(http: FakeHttp): LoggedRequest[] {
  return http.log.filter((request) => request.url.startsWith("/api/admin"));
}

async function pageReady() {
  return screen.findByRole("heading", { name: "Administration" });
}

/** Ligne (élément de liste) qui contient le texte donné. */
async function rowOf(text: string): Promise<HTMLElement> {
  // L'adresse de l'administrateur connecté figure aussi dans la barre du haut :
  // on garde le seul élément qui appartient à une ligne de liste.
  const row = (await screen.findAllByText(text)).map((el) => el.closest("li")).find((li) => li !== null);
  if (!row) throw new AssertionError(`aucune ligne ne contient « ${text} »`);
  return row;
}

class AssertionError extends Error {}

function lastBody(http: FakeHttp, method: string, url: string): unknown {
  const request = [...http.log].reverse().find((entry) => entry.method === method && entry.url === url);
  return request?.body === null || request === undefined ? undefined : JSON.parse(request.body);
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.useRealTimers();
});

describe("accès à l'administration (critère 28, I17)", () => {
  it("montre le lien « Administration » à un administrateur et ouvre la page", async () => {
    const http = adminHttp();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http, "/");

    await user.click(await screen.findByRole("link", { name: "Administration" }));

    expect(await pageReady()).toBeInTheDocument();
    expect(window.location.pathname).toBe("/administration");
  });

  it("ne montre aucun lien « Administration » à un proche", async ({ task }) => {
    task.meta.factory_green_ok = "contrôle : aucun lien n'existe avant le ticket, il ne doit pas apparaître pour un proche";
    const http = adminHttp({ me: MEMBER });
    mount(http, "/");

    expect(await screen.findByText(MEMBER.email)).toBeInTheDocument();

    expect(screen.queryByRole("link", { name: /administration/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /administration/i })).toBeNull();
  });

  it("affiche « Page introuvable » et n'appelle jamais /api/admin quand un proche ouvre la page", async ({ task }) => {
    task.meta.factory_green_ok = "contrôle : /administration est déjà « Page introuvable » avant le ticket, et doit le rester pour un proche";
    const http = adminHttp({ me: MEMBER });
    mount(http);

    expect(await screen.findByRole("heading", { name: "Page introuvable" })).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(screen.queryByRole("heading", { name: "Administration" })).toBeNull();
    expect(adminRequests(http)).toEqual([]);
  });
});

describe("comptes et invitations affichés (critère 29)", () => {
  it("liste chaque compte avec adresse, rôle, statut, dépense du jour et plafond", async () => {
    mount(adminHttp());
    await pageReady();

    const proche = within(await rowOf("proche@example.com"));
    expect(proche.getByText("Membre")).toBeInTheDocument();
    expect(proche.getByText(/actif/i)).toBeInTheDocument();
    expect(proche.getByText(/0,25\s\$/)).toBeInTheDocument();
    expect(proche.getByLabelText(/plafond/i)).toHaveDisplayValue(/^1([.,]0+)?$/);

    const admin = within(await rowOf("admin@example.com"));
    expect(admin.getByText(/administrateur/i)).toBeInTheDocument();
    expect(admin.getByText(/0,50\s\$/)).toBeInTheDocument();
    expect(admin.getByLabelText(/plafond/i)).toHaveDisplayValue(/^3([.,]0+)?$/);
  });

  it("liste les invitations et le plafond de la clé API", async () => {
    mount(adminHttp());
    await pageReady();

    const invitations = within(await screen.findByRole("region", { name: "Invitations" }));
    expect(await invitations.findByText("ami@example.com")).toBeInTheDocument();
    const key = within(await screen.findByRole("region", { name: "Clé API" }));
    await waitFor(() => expect(key.getByLabelText(/plafond/i)).toHaveDisplayValue(/^5([.,]0+)?$/));
  });

  it("affiche en texte une adresse hostile de compte ou d'invitation (I1)", async () => {
    mount(
      adminHttp({
        users: [{ ...accounts()[0] }, { ...accounts()[1], email: HOSTILE }],
        invitations: [{ id: 5, email: HOSTILE }],
      }),
    );
    await pageReady();

    expect((await screen.findAllByText(HOSTILE)).length).toBe(2);
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("[onerror]")).toBeNull();
  });
});

describe("actions d'administration (critère 29)", () => {
  it("invite une adresse : POST avec l'adresse, puis la liste la montre", async () => {
    const http = adminHttp();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    const region = within(await screen.findByRole("region", { name: "Invitations" }));
    await user.type(region.getByRole("textbox", { name: /adresse/i }), "nouvelle@example.com");
    await user.click(region.getByRole("button", { name: "Inviter" }));

    expect(await region.findByText("nouvelle@example.com")).toBeInTheDocument();
    const post = http.log.find((entry) => entry.method === "POST" && entry.url === "/api/admin/invitations");
    expect(post?.body && JSON.parse(post.body)).toEqual({ email: "nouvelle@example.com" });
  });

  it("retire une invitation : DELETE de la bonne invitation, puis elle disparaît", async () => {
    const http = adminHttp();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    const row = within(await rowOf("ami@example.com"));
    await user.click(row.getByRole("button", { name: "Retirer" }));

    await waitFor(() => expect(screen.queryByText("ami@example.com")).toBeNull());
    expect(http.log.some((entry) => entry.method === "DELETE" && entry.url === "/api/admin/invitations/5")).toBe(true);
  });

  it("désactive un compte : PATCH du seul statut « disabled », puis le compte se réactive", async () => {
    const http = adminHttp();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    await user.click(within(await rowOf("proche@example.com")).getByRole("button", { name: "Désactiver" }));

    expect(await within(await rowOf("proche@example.com")).findByRole("button", { name: "Réactiver" })).toBeInTheDocument();
    expect(lastBody(http, "PATCH", "/api/admin/users/2")).toEqual({ status: "disabled" });
    expect(within(await rowOf("proche@example.com")).queryByRole("button", { name: "Désactiver" })).toBeNull();
  });

  it("réactive un compte désactivé : PATCH du seul statut « active »", async () => {
    const http = adminHttp({ users: [accounts()[0], { ...accounts()[1], status: "disabled" }] });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    const row = within(await rowOf("proche@example.com"));
    expect(row.getByText(/désactivé/i)).toBeInTheDocument();
    await user.click(row.getByRole("button", { name: "Réactiver" }));

    expect(await within(await rowOf("proche@example.com")).findByRole("button", { name: "Désactiver" })).toBeInTheDocument();
    expect(lastBody(http, "PATCH", "/api/admin/users/2")).toEqual({ status: "active" });
  });

  it("change le plafond d'un compte : PATCH du seul plafond, en nombre", async () => {
    const http = adminHttp();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    const row = within(await rowOf("proche@example.com"));
    const field = row.getByLabelText(/plafond/i);
    await user.clear(field);
    await user.type(field, "2.5");
    await user.click(row.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(lastBody(http, "PATCH", "/api/admin/users/2")).toEqual({ daily_budget_usd: 2.5 }));
  });

  it("change le plafond de la clé API : PATCH de api_key_daily_budget_usd, en nombre", async () => {
    const http = adminHttp();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    const region = within(await screen.findByRole("region", { name: "Clé API" }));
    const field = await region.findByLabelText(/plafond/i);
    await waitFor(() => expect(field).toHaveDisplayValue(/^5([.,]0+)?$/));
    await user.clear(field);
    await user.type(field, "7");
    await user.click(region.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(lastBody(http, "PATCH", "/api/admin/settings")).toEqual({ api_key_daily_budget_usd: 7 }));
  });
});

describe("refus du serveur affichés avec leur detail (critère 29, I1)", () => {
  it("affiche le refus d'une invitation déjà envoyée (409)", async () => {
    const http = adminHttp({ routes: { "POST /api/admin/invitations": refusal(409, "Cette adresse est déjà invitée.") } });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    const region = within(await screen.findByRole("region", { name: "Invitations" }));
    await user.type(region.getByRole("textbox", { name: /adresse/i }), "ami@example.com");
    await user.click(region.getByRole("button", { name: "Inviter" }));

    expect(await screen.findByText("Cette adresse est déjà invitée.")).toBeInTheDocument();
  });

  it("affiche le refus de retirer une invitation consommée (409)", async () => {
    const http = adminHttp({
      routes: { "DELETE /api/admin/invitations/5": refusal(409, "Invitation déjà utilisée.") },
    });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    await user.click(within(await rowOf("ami@example.com")).getByRole("button", { name: "Retirer" }));

    expect(await screen.findByText("Invitation déjà utilisée.")).toBeInTheDocument();
    expect(screen.getByText("ami@example.com")).toBeInTheDocument();
  });

  it("affiche le refus de désactiver son propre compte et garde le compte actif (409)", async () => {
    const http = adminHttp({ routes: { "PATCH /api/admin/users/2": refusal(409, "Vous ne pouvez pas désactiver votre compte.") } });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    await user.click(within(await rowOf("proche@example.com")).getByRole("button", { name: "Désactiver" }));

    expect(await screen.findByText("Vous ne pouvez pas désactiver votre compte.")).toBeInTheDocument();
    expect(within(await rowOf("proche@example.com")).getByRole("button", { name: "Désactiver" })).toBeInTheDocument();
  });

  it("affiche le refus d'un plafond de compte invalide (422), avec un detail hostile en texte", async () => {
    const http = adminHttp({ routes: { "PATCH /api/admin/users/2": refusal(422, HOSTILE_DETAIL) } });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    const row = within(await rowOf("proche@example.com"));
    const field = row.getByLabelText(/plafond/i);
    await user.clear(field);
    await user.type(field, "-1");
    await user.click(row.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText(HOSTILE_DETAIL)).toBeInTheDocument();
    expect(document.querySelector("script")).toBeNull();
  });

  it("affiche le refus d'un plafond de clé API invalide (422)", async () => {
    const http = adminHttp({ routes: { "PATCH /api/admin/settings": refusal(422, "Le serveur refuse ce plafond.") } });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    mount(http);
    await pageReady();

    const region = within(await screen.findByRole("region", { name: "Clé API" }));
    const field = await region.findByLabelText(/plafond/i);
    await user.clear(field);
    await user.type(field, "-3");
    await user.click(region.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText("Le serveur refuse ce plafond.")).toBeInTheDocument();
    expect(http.log.some((entry) => entry.method === "PATCH" && entry.url === "/api/admin/settings")).toBe(true);
  });

  it("affiche le refus d'un accès interdit (403) quand la liste des comptes échoue", async () => {
    const http = adminHttp({ routes: { "GET /api/admin/users": refusal(403, "Accès réservé à l'administrateur.") } });
    mount(http);
    await pageReady();

    expect(await screen.findByText("Accès réservé à l'administrateur.")).toBeInTheDocument();
  });
});
