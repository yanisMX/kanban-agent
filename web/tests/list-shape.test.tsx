import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import cardsFixture from "./fakes/contract/cards.json";
import invitationsFixture from "./fakes/contract/invitations.json";
import { createFakeHttp, type FakeHttp } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

declare module "vitest" {
  interface TaskMeta {
    factory_green_ok?: string;
  }
}

const ADMIN = { email: "admin@example.com", role: "admin" };
const SCHEDULE = { spent_usd: 0, daily_budget_usd: 8, source: "api_key", paused_until: null };

function mount(http: FakeHttp, path: string) {
  window.history.replaceState({}, "", path);
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

/** Faux serveur qui répond avec la forme du vrai : les listes sont enveloppées. */
function serverShapedHttp(cards: unknown[], invitations: unknown[] = []): FakeHttp {
  return createFakeHttp({
    "GET /api/me": { status: 200, body: ADMIN },
    "GET /api/cards": { status: 200, body: { cards } },
    "GET /api/schedule": { status: 200, body: SCHEDULE },
    "GET /api/admin/users": { status: 200, body: { users: [] } },
    "GET /api/admin/invitations": { status: 200, body: { invitations } },
    "GET /api/admin/settings": { status: 200, body: { api_key_daily_budget_usd: 5 } },
  });
}

const [FIXTURE_INVITATION] = invitationsFixture.invitations;

function invitation(id: number, email: string, consumedAt: string | null) {
  return { ...FIXTURE_INVITATION, id, email, consumed_at: consumedAt };
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.useRealTimers();
});

describe("liste des cartes à la forme du serveur (seam 2)", () => {
  it("affiche le tableau quand GET /api/cards répond {cards: [...]}", async () => {
    mount(serverShapedHttp(cardsFixture.cards), "/");

    const todo = await screen.findByRole("region", { name: /^À faire/ });
    expect(within(todo).getByText("Carte exemple")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /^À faire\s*1$/ })).toBeInTheDocument();
  });

  it("affiche l'état vide quand GET /api/cards répond {cards: []}", async () => {
    mount(serverShapedHttp([]), "/");

    expect(await screen.findByText(/Aucune carte pour l'instant/)).toBeInTheDocument();
  });
});

describe("invitation utilisée (story 48, seam 2)", () => {
  it("affiche « utilisée » et aucun bouton « Retirer » pour une invitation dont consumed_at est rempli", async () => {
    mount(
      serverShapedHttp([], [invitation(5, "ancienne@example.com", "2026-12-01T10:00:00Z")]),
      "/administration",
    );

    const region = within(await screen.findByRole("region", { name: "Invitations" }));
    const row = (await region.findByText("ancienne@example.com")).closest("li");
    if (row === null) throw new Error("l'invitation n'est pas dans une ligne de liste");
    expect(within(row).getByText(/utilisée/i)).toBeInTheDocument();
    expect(within(row).queryByRole("button", { name: "Retirer" })).toBeNull();
  });

  it("garde « Retirer » et aucune mention « utilisée » pour une invitation en attente", async ({ task }) => {
    task.meta.factory_green_ok = "contrôle : une invitation en attente garde son bouton, comme avant le ticket";
    mount(serverShapedHttp([], [invitation(6, "attente@example.com", null)]), "/administration");

    const region = within(await screen.findByRole("region", { name: "Invitations" }));
    const row = (await region.findByText("attente@example.com")).closest("li");
    if (row === null) throw new Error("l'invitation n'est pas dans une ligne de liste");
    expect(within(row).getByRole("button", { name: "Retirer" })).toBeInTheDocument();
    expect(within(row).queryByText(/utilisée/i)).toBeNull();
  });

  it("sépare une invitation utilisée d'une invitation en attente dans la même liste", async () => {
    mount(
      serverShapedHttp(
        [],
        [invitation(5, "ancienne@example.com", "2026-12-01T10:00:00Z"), invitation(6, "attente@example.com", null)],
      ),
      "/administration",
    );

    const region = within(await screen.findByRole("region", { name: "Invitations" }));
    await region.findByText("attente@example.com");
    expect(region.getAllByRole("button", { name: "Retirer" })).toHaveLength(1);
    expect(region.getAllByText(/utilisée/i)).toHaveLength(1);
  });
});
