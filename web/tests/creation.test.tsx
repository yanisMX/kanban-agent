import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import meta from "./fakes/contract/meta.json";
import { createFakeHttp, type FakeHttp, type Handler, type LoggedRequest } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

type Overrides = Record<string, unknown>;
type User = ReturnType<typeof userEvent.setup>;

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

function creationHttp(cards: unknown[], extra: Record<string, Handler> = {}): FakeHttp {
  return createFakeHttp({
    "GET /api/cards": () => ({ status: 200, body: { cards } }),
    "GET /api/schedule": { status: 200, body: SCHEDULE },
    ...extra,
  });
}

function mount(http: FakeHttp) {
  window.history.replaceState({}, "", "/");
  return render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={vi.fn()} />);
}

const posts = (http: FakeHttp): LoggedRequest[] =>
  http.log.filter((r) => r.method === "POST" && r.url === "/api/cards");

/** Clique « Nouvelle carte » (le bouton de l'état vide et celui de la barre peuvent coexister). */
async function openCreation() {
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  const buttons = await screen.findAllByRole("button", { name: "Nouvelle carte" });
  const first = buttons[0];
  if (first === undefined) throw new Error("aucun bouton « Nouvelle carte »");
  await user.click(first);
  const dialog = await screen.findByRole("dialog", { name: /Nouvelle carte/ });
  return { user, dialog };
}

const titleField = (dialog: HTMLElement) => within(dialog).getByLabelText(/^Titre/);
const descriptionField = (dialog: HTMLElement) => within(dialog).getByLabelText(/^Description/);
const typeField = (dialog: HTMLElement) => within(dialog).getByRole("combobox", { name: /^Type/ });
const formatField = (dialog: HTMLElement) => within(dialog).getByRole("combobox", { name: /^Format/ });
const depthField = (dialog: HTMLElement) => within(dialog).getByRole("combobox", { name: /^Profondeur/ });
const subjectField = (dialog: HTMLElement) => within(dialog).getByLabelText(/^Sujet/);
const goalField = (dialog: HTMLElement) => within(dialog).getByLabelText(/^Objectif/);
const audienceField = (dialog: HTMLElement) => within(dialog).getByLabelText(/^Public/);
const budgetField = (dialog: HTMLElement) => within(dialog).getByLabelText(/^Budget/);
const submitButton = (dialog: HTMLElement) => within(dialog).getByRole("button", { name: /^Créer/ });

/** Remplit les quatre champs obligatoires. */
async function fillRequired(user: User, dialog: HTMLElement, title = "Rapport éolien") {
  await user.type(titleField(dialog), title);
  await user.type(descriptionField(dialog), "Étudier l'éolien en mer");
  await user.selectOptions(typeField(dialog), "create_report");
  await user.selectOptions(formatField(dialog), "pdf");
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.useRealTimers();
  document.head.querySelectorAll("meta[name='csp-nonce'], style").forEach((node) => node.remove());
});

describe("ouverture du tiroir de création", () => {
  it("ouvre un tiroir de création depuis « Nouvelle carte », sur un tableau qui a déjà des cartes", async () => {
    const http = creationHttp([card(1, "Existante")]);
    mount(http);

    const { dialog } = await openCreation();

    expect(within(dialog).getByRole("heading", { name: /Nouvelle carte/ })).toBeInTheDocument();
    expect(titleField(dialog)).toBeInTheDocument();
  });

  it("ouvre aussi le tiroir depuis l'état vide", async () => {
    const http = creationHttp([]);
    mount(http);

    const { dialog } = await openCreation();

    expect(descriptionField(dialog)).toBeInTheDocument();
  });

  it("marque titre, description, type et format comme obligatoires, et l'annonce en tête", async () => {
    const http = creationHttp([card(1, "Existante")]);
    mount(http);

    const { dialog } = await openCreation();

    expect(within(dialog).getByText(/champs obligatoires/i)).toBeInTheDocument();
    for (const field of [titleField(dialog), descriptionField(dialog), typeField(dialog), formatField(dialog)]) {
      expect(field).toHaveAttribute("aria-required", "true");
    }
    for (const field of [
      subjectField(dialog),
      goalField(dialog),
      audienceField(dialog),
      depthField(dialog),
      budgetField(dialog),
    ]) {
      expect(field).not.toHaveAttribute("aria-required", "true");
    }
  });

  it("laisse type et format sur « Choisir… », sans valeur par défaut", async () => {
    const http = creationHttp([card(1, "Existante")]);
    mount(http);

    const { dialog } = await openCreation();

    expect(typeField(dialog)).toHaveDisplayValue("Choisir…");
    expect(formatField(dialog)).toHaveDisplayValue("Choisir…");
    expect(depthField(dialog)).toHaveDisplayValue("Choisir…");
  });

  it("ferme le tiroir de création avec Échap, sans envoyer de requête de création", async () => {
    const http = creationHttp([card(1, "Existante")]);
    mount(http);
    const { user } = await openCreation();

    await user.keyboard("{Escape}");

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts(http)).toHaveLength(0);
  });
});

describe("listes et bornes venues du serveur (GET /api/meta)", () => {
  it("affiche dans les listes les valeurs de meta, y compris une valeur ajoutée à la fixture", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "GET /api/meta": {
        status: 200,
        body: {
          ...meta,
          task_types: [...meta.task_types, "white_paper"],
          output_formats: [...meta.output_formats, "epub"],
          depths: [...meta.depths, "deep_dive"],
        },
      },
    });
    mount(http);

    const { dialog } = await openCreation();

    expect(within(typeField(dialog)).getByRole("option", { name: "white_paper" })).toBeInTheDocument();
    expect(within(formatField(dialog)).getByRole("option", { name: "epub" })).toBeInTheDocument();
    expect(within(depthField(dialog)).getByRole("option", { name: "deep_dive" })).toBeInTheDocument();
    expect(within(typeField(dialog)).getByRole("option", { name: "Rapport" })).toBeInTheDocument();
    expect(within(formatField(dialog)).getByRole("option", { name: "PDF" })).toBeInTheDocument();
    expect(within(depthField(dialog)).getByRole("option", { name: "Synthèse" })).toBeInTheDocument();
  });

  it("n'offre pas une valeur retirée de meta", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "GET /api/meta": {
        status: 200,
        body: { ...meta, task_types: ["benchmark"], output_formats: ["md"] },
      },
    });
    mount(http);

    const { dialog } = await openCreation();

    expect(within(typeField(dialog)).queryByRole("option", { name: "Rapport" })).toBeNull();
    expect(within(typeField(dialog)).getByRole("option", { name: "Comparatif" })).toBeInTheDocument();
    expect(within(formatField(dialog)).queryByRole("option", { name: "PDF" })).toBeNull();
  });

  it("limite titre et description aux longueurs de meta.limits", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "GET /api/meta": {
        status: 200,
        body: { ...meta, limits: { ...meta.limits, title_max_length: 5, description_max_length: 8 } },
      },
    });
    mount(http);
    const { user, dialog } = await openCreation();

    await user.type(titleField(dialog), "abcdefghijkl");
    await user.type(descriptionField(dialog), "abcdefghijkl");

    expect(titleField(dialog)).toHaveValue("abcde");
    expect(descriptionField(dialog)).toHaveValue("abcdefgh");
  });

  it("limite sujet, objectif et public aux longueurs de meta.limits", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "GET /api/meta": {
        status: 200,
        body: {
          ...meta,
          limits: { ...meta.limits, subject_max_length: 3, goal_max_length: 4, audience_max_length: 6 },
        },
      },
    });
    mount(http);
    const { user, dialog } = await openCreation();

    await user.type(subjectField(dialog), "abcdefghij");
    await user.type(goalField(dialog), "abcdefghij");
    await user.type(audienceField(dialog), "abcdefghij");

    expect(subjectField(dialog)).toHaveValue("abc");
    expect(goalField(dialog)).toHaveValue("abcd");
    expect(audienceField(dialog)).toHaveValue("abcdef");
  });
});

describe("formulaire incomplet : aucune requête (F-014, entrée exposée)", () => {
  it("refuse un formulaire vide : aucune requête, un message sous chaque champ obligatoire et un résumé", async () => {
    const http = creationHttp([card(1, "Existante")]);
    mount(http);
    const { user, dialog } = await openCreation();

    await user.click(submitButton(dialog));

    expect(posts(http)).toHaveLength(0);
    expect(await within(dialog).findByRole("alert")).toBeInTheDocument();
    for (const field of [titleField(dialog), descriptionField(dialog), typeField(dialog), formatField(dialog)]) {
      expect(field).toHaveAttribute("aria-invalid", "true");
      expect(field).toHaveAccessibleDescription();
    }
    for (const field of [subjectField(dialog), goalField(dialog), audienceField(dialog), depthField(dialog)]) {
      expect(field).not.toHaveAttribute("aria-invalid", "true");
    }
  });

  it("ne signale que le champ manquant quand les trois autres sont remplis", async () => {
    const http = creationHttp([card(1, "Existante")]);
    mount(http);
    const { user, dialog } = await openCreation();
    await user.type(titleField(dialog), "Rapport éolien");
    await user.type(descriptionField(dialog), "Étudier l'éolien en mer");
    await user.selectOptions(formatField(dialog), "pdf");

    await user.click(submitButton(dialog));

    expect(posts(http)).toHaveLength(0);
    expect(await within(dialog).findByRole("alert")).toBeInTheDocument();
    expect(typeField(dialog)).toHaveAttribute("aria-invalid", "true");
    expect(titleField(dialog)).not.toHaveAttribute("aria-invalid", "true");
    expect(descriptionField(dialog)).not.toHaveAttribute("aria-invalid", "true");
    expect(formatField(dialog)).not.toHaveAttribute("aria-invalid", "true");
  });

  it("traite un titre fait d'espaces comme vide", async () => {
    const http = creationHttp([card(1, "Existante")]);
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog, "     ");

    await user.click(submitButton(dialog));

    expect(posts(http)).toHaveLength(0);
    expect(titleField(dialog)).toHaveAttribute("aria-invalid", "true");
  });

  it("refuse un budget nul : borne exclusive de meta.limits, aucune requête", async () => {
    const http = creationHttp([card(1, "Existante")]);
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);
    await user.type(budgetField(dialog), "0");

    await user.click(submitButton(dialog));

    expect(posts(http)).toHaveLength(0);
    expect(budgetField(dialog)).toHaveAttribute("aria-invalid", "true");
    expect(await within(dialog).findByRole("alert")).toBeInTheDocument();
  });
});

describe("refus du serveur (422)", () => {
  const DETAIL =
    "Donnée invalide, title : String should have at least 1 character ; " +
    "params.subject : String should have at most 1000 characters ; " +
    "max_budget_usd : Input should be greater than 0";

  it("affiche chaque message sous le champ cité et dans le résumé", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "POST /api/cards": { status: 422, body: { error: "invalid_input", detail: DETAIL } },
    });
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);

    await user.click(submitButton(dialog));

    const summary = await within(dialog).findByRole("alert");
    expect(posts(http)).toHaveLength(1);
    expect(summary.textContent).toMatch(/at least 1 character/);
    expect(summary.textContent).toMatch(/at most 1000 characters/);
    expect(summary.textContent).toMatch(/greater than 0/);
    expect(titleField(dialog)).toHaveAttribute("aria-invalid", "true");
    expect(titleField(dialog)).toHaveAccessibleDescription(/at least 1 character/);
    expect(subjectField(dialog)).toHaveAttribute("aria-invalid", "true");
    expect(subjectField(dialog)).toHaveAccessibleDescription(/at most 1000 characters/);
    expect(budgetField(dialog)).toHaveAttribute("aria-invalid", "true");
    expect(budgetField(dialog)).toHaveAccessibleDescription(/greater than 0/);
    expect(descriptionField(dialog)).not.toHaveAttribute("aria-invalid", "true");
  });

  it("garde le tiroir ouvert et la saisie après un 422", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "POST /api/cards": { status: 422, body: { error: "invalid_input", detail: DETAIL } },
    });
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);

    await user.click(submitButton(dialog));
    await within(dialog).findByRole("alert");

    expect(screen.getByRole("dialog", { name: /Nouvelle carte/ })).toBe(dialog);
    expect(titleField(dialog)).toHaveValue("Rapport éolien");
    expect(descriptionField(dialog)).toHaveValue("Étudier l'éolien en mer");
    expect(typeField(dialog)).toHaveDisplayValue("Rapport");
    expect(formatField(dialog)).toHaveDisplayValue("PDF");
  });

  it("affiche dans le résumé, en texte, un refus qui ne cite aucun champ", async () => {
    const hostile = "Champ inconnu dans le corps. <img src=x onerror=alert(1)>";
    const http = creationHttp([card(1, "Existante")], {
      "POST /api/cards": { status: 422, body: { error: "invalid_input", detail: hostile } },
    });
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);

    await user.click(submitButton(dialog));

    const summary = await within(dialog).findByRole("alert");
    expect(summary.textContent).toContain(hostile);
    expect(dialog.querySelector("img")).toBeNull();
    expect(screen.getByRole("dialog", { name: /Nouvelle carte/ })).toBe(dialog);
  });
});

describe("corps de POST /api/cards", () => {
  it("n'envoie aucune clé pour un champ vide", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "POST /api/cards": { status: 201, body: card(2, "Rapport éolien") },
    });
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);

    await user.click(submitButton(dialog));

    await waitFor(() => expect(posts(http)).toHaveLength(1));
    const request = posts(http)[0];
    expect(request?.credentials).toBe("same-origin");
    expect(JSON.parse(request?.body ?? "null")).toEqual({
      role: "report",
      title: "Rapport éolien",
      description: "Étudier l'éolien en mer",
      params: { task_type: "create_report", output_format: "pdf" },
    });
  });

  it("n'envoie pas un champ facultatif fait d'espaces", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "POST /api/cards": { status: 201, body: card(2, "Rapport éolien") },
    });
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);
    await user.type(subjectField(dialog), "    ");
    await user.type(goalField(dialog), "  ");

    await user.click(submitButton(dialog));

    await waitFor(() => expect(posts(http)).toHaveLength(1));
    const body = JSON.parse(posts(http)[0]?.body ?? "null") as { params: Record<string, unknown> };
    expect(body.params).toEqual({ task_type: "create_report", output_format: "pdf" });
  });

  it("envoie les champs facultatifs remplis, la profondeur choisie et le budget en nombre", async () => {
    const http = creationHttp([card(1, "Existante")], {
      "POST /api/cards": { status: 201, body: card(2, "Rapport éolien") },
    });
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);
    await user.type(subjectField(dialog), "Éolien en mer");
    await user.type(goalField(dialog), "Décider d'un investissement");
    await user.type(audienceField(dialog), "Comité");
    await user.selectOptions(depthField(dialog), "in_depth");
    await user.type(budgetField(dialog), "2.5");

    await user.click(submitButton(dialog));

    await waitFor(() => expect(posts(http)).toHaveLength(1));
    expect(JSON.parse(posts(http)[0]?.body ?? "null")).toEqual({
      role: "report",
      title: "Rapport éolien",
      description: "Étudier l'éolien en mer",
      max_budget_usd: 2.5,
      params: {
        task_type: "create_report",
        output_format: "pdf",
        subject: "Éolien en mer",
        goal: "Décider d'un investissement",
        audience: "Comité",
        depth: "in_depth",
      },
    });
  });
});

describe("création réussie", () => {
  function createdBoard() {
    const cards: unknown[] = [card(1, "Existante")];
    return creationHttp(cards, {
      "POST /api/cards": (request) => {
        const sent = JSON.parse(request.body ?? "{}") as { title: string };
        const created = card(2, sent.title);
        cards.push(created);
        return { status: 201, body: created };
      },
    });
  }

  it("ferme le tiroir et montre la nouvelle carte dans « À faire »", async () => {
    const http = createdBoard();
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);

    await user.click(submitButton(dialog));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const todo = await screen.findByRole("region", { name: /À faire/ });
    expect(await within(todo).findByText("Rapport éolien")).toBeInTheDocument();
    expect(within(todo).getByText("Existante")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
  });

  it("annonce la nouvelle carte dans la région polie", async () => {
    const http = createdBoard();
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);

    await user.click(submitButton(dialog));

    await waitFor(() => {
      const live = document.querySelector("[aria-live='polite']");
      expect(live?.textContent ?? "").toMatch(/Rapport éolien.*créée/);
    });
  });

  it("n'envoie qu'une création, même après le rafraîchissement suivant", async () => {
    const http = createdBoard();
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);

    await user.click(submitButton(dialog));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await vi.advanceTimersByTimeAsync(5_000);

    expect(posts(http)).toHaveLength(1);
  });
});

describe("mise en évidence de la nouvelle carte (spec 27, story 44)", () => {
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

  afterEach(() => {
    Reflect.deleteProperty(window, "matchMedia");
  });

  function createdBoard() {
    const cards: unknown[] = [card(1, "Existante")];
    return creationHttp(cards, {
      "POST /api/cards": (request) => {
        const sent = JSON.parse(request.body ?? "{}") as { title: string };
        const created = card(2, sent.title);
        cards.push(created);
        return { status: 201, body: created };
      },
    });
  }

  async function createAndFindTile(reduce: boolean) {
    setReducedMotion(reduce);
    const http = createdBoard();
    mount(http);
    const { user, dialog } = await openCreation();
    await fillRequired(user, dialog);
    await user.click(submitButton(dialog));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const todo = await screen.findByRole("region", { name: /À faire/ });
    const created = (await within(todo).findByText("Rapport éolien")).closest("article");
    const existing = within(todo).getByText("Existante").closest("article");
    if (created === null || existing === null) throw new Error("tuile sans élément article");
    return { created, existing };
  }

  it("met la tuile créée en évidence, de façon visible et accessible, et pas les autres", async () => {
    const { created, existing } = await createAndFindTile(false);

    expect(created).toHaveAttribute("data-highlighted", "true");
    expect(within(created).getByText("Nouvelle")).toBeInTheDocument();
    expect(existing).not.toHaveAttribute("data-highlighted", "true");
    expect(within(existing).queryByText("Nouvelle")).toBeNull();
  });

  it("retire la mise en évidence après un délai", async () => {
    const { created } = await createAndFindTile(false);
    expect(created).toHaveAttribute("data-highlighted", "true");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    const todo = screen.getByRole("region", { name: /À faire/ });
    const tile = within(todo).getByText("Rapport éolien").closest("article");
    expect(tile).not.toHaveAttribute("data-highlighted", "true");
    expect(within(todo).queryByText("Nouvelle")).toBeNull();
  });

  it("anime la mise en évidence par défaut", async () => {
    const { created } = await createAndFindTile(false);

    expect(created).toHaveAttribute("data-highlight-animated", "true");
  });

  it("garde la mise en évidence mais sans animation sous prefers-reduced-motion", async () => {
    const { created } = await createAndFindTile(true);

    expect(created).toHaveAttribute("data-highlighted", "true");
    expect(within(created).getByText("Nouvelle")).toBeInTheDocument();
    expect(created).not.toHaveAttribute("data-highlight-animated", "true");
  });
});
