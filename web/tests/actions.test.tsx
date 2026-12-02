import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../src/App";
import contractMeta from "./fakes/contract/meta.json";
import { createFakeHttp, type FakeHttp, type Handler, type LoggedRequest } from "./fakes/http";
import { createFakeIdentity } from "./fakes/identity";

type Overrides = Record<string, unknown>;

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

function detail(id: number, title: string, over: Overrides = {}) {
  return { ...card(id, title, over), comments: [], runs: [], total_cost_usd: 0, ...over };
}

const TITLE = "Rapport solaire";
const SCHEDULE = { spent_usd: 1.25, daily_budget_usd: 8, source: "api_key", paused_until: null };
const RUNNING = [{ id: 7, card_id: 1, status: "running", cost_usd: null }];

/** Tableau d'une carte (n° 1) dont le détail vient de `over`, avec les routes d'action qui réussissent. */
function actionHttp(over: Overrides = {}, extra: Record<string, Handler> = {}): FakeHttp {
  return createFakeHttp({
    "GET /api/cards": { status: 200, body: { cards: [card(1, TITLE, over)] } },
    "GET /api/schedule": { status: 200, body: SCHEDULE },
    "GET /api/cards/1": { status: 200, body: detail(1, TITLE, over) },
    "POST /api/cards/1/move": { status: 200, body: card(1, TITLE, over) },
    "POST /api/cards/1/comments": {
      status: 201,
      body: { id: 50, card_id: 1, author: "user", body: "ok", created_at: "2026-12-01T10:05:00Z" },
    },
    "PATCH /api/cards/1": { status: 200, body: card(1, TITLE, over) },
    "DELETE /api/cards/1": { status: 204 },
    ...extra,
  });
}

function metaWith(change: (meta: typeof contractMeta) => void): Handler {
  const meta = structuredClone(contractMeta);
  change(meta);
  return { status: 200, body: meta };
}

function mount(http: FakeHttp) {
  window.history.replaceState({}, "", "/");
  const saveFile = vi.fn();
  render(<App fetch={http.fetch} identity={createFakeIdentity()} saveFile={saveFile} />);
  return saveFile;
}

async function openDrawer(title: string) {
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  await screen.findByText(title);
  await user.click(screen.getByText(title));
  const dialog = await screen.findByRole("dialog", { name: new RegExp(title) });
  return { user, dialog };
}

/** Noms des boutons du tiroir, hors « Fermer » et le panneau des exécutions. */
function buttonNames(dialog: HTMLElement): string[] {
  return within(dialog)
    .queryAllByRole("button")
    .map((button) => button.textContent?.trim() ?? "")
    .filter((name) => name !== "Fermer" && !name.startsWith("Exécutions"))
    .sort();
}

const changes = (http: FakeHttp): LoggedRequest[] => http.log.filter((r) => r.method !== "GET");
const reads = (http: FakeHttp, url: string) => http.log.filter((r) => r.method === "GET" && r.url === url).length;

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.useRealTimers();
  document.head.querySelectorAll("meta[name='csp-nonce'], style").forEach((node) => node.remove());
});

describe("boutons par statut, tirés de meta", () => {
  it.each([
    { name: "todo", over: {}, expected: ["Lancer", "Modifier", "Supprimer"] },
    {
      name: "needs_info",
      over: { status: "needs_info" },
      expected: ["Modifier", "Remettre à faire", "Répondre et relancer", "Supprimer"],
    },
    { name: "in_progress sans exécution", over: { status: "in_progress" }, expected: ["Supprimer"] },
    {
      name: "in_progress avec exécution",
      over: { status: "in_progress", runs: RUNNING },
      expected: ["Annuler", "Supprimer"],
    },
    {
      name: "in_review",
      over: { status: "in_review" },
      expected: ["Rejeter", "Supprimer", "Télécharger", "Valider"],
    },
    { name: "done", over: { status: "done" }, expected: ["Supprimer", "Télécharger"] },
    {
      name: "Échec",
      over: { status: "in_progress", failed: true, failure_reason: "timeout" },
      expected: ["Acquitter (À faire)", "Acquitter et lancer", "Modifier", "Supprimer"],
    },
  ])("affiche exactement les actions permises pour $name", async ({ over, expected }) => {
    mount(actionHttp(over));
    const { dialog } = await openDrawer(TITLE);

    await waitFor(() => expect(buttonNames(dialog)).toEqual(expected));
  });

  it("retire « Lancer » quand la transition todo vers in_progress disparaît de meta", async () => {
    const http = actionHttp({}, { "GET /api/meta": metaWith((m) => void (m.transitions.todo = [])) });
    mount(http);
    const { dialog } = await openDrawer(TITLE);

    await within(dialog).findByRole("button", { name: "Supprimer" });
    await waitFor(() => expect(reads(http, "/api/meta")).toBeGreaterThanOrEqual(1));
    expect(within(dialog).queryByRole("button", { name: "Lancer" })).toBeNull();
  });

  it("retire « Rejeter » quand in_review vers in_progress disparaît de meta", async () => {
    const http = actionHttp(
      { status: "in_review" },
      { "GET /api/meta": metaWith((m) => void (m.transitions.in_review = ["done"])) },
    );
    mount(http);
    const { dialog } = await openDrawer(TITLE);

    await within(dialog).findByRole("button", { name: "Valider" });
    expect(within(dialog).queryByRole("button", { name: "Rejeter" })).toBeNull();
  });

  it("retire « Acquitter et lancer » quand meta.acknowledge ne contient plus in_progress", async () => {
    const http = actionHttp(
      { status: "in_progress", failed: true, failure_reason: "timeout" },
      { "GET /api/meta": metaWith((m) => void (m.acknowledge = ["todo"])) },
    );
    mount(http);
    const { dialog } = await openDrawer(TITLE);

    await within(dialog).findByRole("button", { name: "Acquitter (À faire)" });
    expect(within(dialog).queryByRole("button", { name: "Acquitter et lancer" })).toBeNull();
  });
});

describe("déplacements", () => {
  it.each([
    { name: "Lancer", over: {}, target: "in_progress" },
    { name: "Remettre à faire", over: { status: "needs_info" }, target: "todo" },
    { name: "Annuler", over: { status: "in_progress", runs: RUNNING }, target: "todo" },
    { name: "Valider", over: { status: "in_review" }, target: "done" },
    { name: "Acquitter (À faire)", over: { status: "in_progress", failed: true, failure_reason: "x" }, target: "todo" },
    {
      name: "Acquitter et lancer",
      over: { status: "in_progress", failed: true, failure_reason: "x" },
      target: "in_progress",
    },
  ])("« $name » envoie le déplacement vers $target, puis relit le tableau", async ({ name, over, target }) => {
    const http = actionHttp(over);
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);
    const button = await within(dialog).findByRole("button", { name });
    const boardBefore = reads(http, "/api/cards");
    const detailBefore = reads(http, "/api/cards/1");

    await user.click(button);

    await waitFor(() => expect(changes(http).map((r) => `${r.method} ${r.url}`)).toEqual(["POST /api/cards/1/move"]));
    expect(JSON.parse(changes(http)[0]?.body ?? "null")).toEqual({ status: target });
    await waitFor(() => expect(reads(http, "/api/cards")).toBeGreaterThan(boardBefore));
    expect(reads(http, "/api/cards/1")).toBeGreaterThan(detailBefore);
  });

  it("répondre envoie le commentaire, puis le déplacement vers En cours, dans cet ordre", async () => {
    const http = actionHttp({ status: "needs_info" });
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);
    await user.type(await within(dialog).findByRole("textbox", { name: "Commentaire" }), "Voici la précision");

    await user.click(within(dialog).getByRole("button", { name: "Répondre et relancer" }));

    await waitFor(() => expect(changes(http)).toHaveLength(2));
    const [first, second] = changes(http);
    expect(`${first?.method} ${first?.url}`).toBe("POST /api/cards/1/comments");
    expect(JSON.parse(first?.body ?? "null")).toEqual({ body: "Voici la précision" });
    expect(`${second?.method} ${second?.url}`).toBe("POST /api/cards/1/move");
    expect(JSON.parse(second?.body ?? "null")).toEqual({ status: "in_progress" });
  });

  it("rejeter envoie le commentaire, puis le déplacement vers En cours, dans cet ordre", async () => {
    const http = actionHttp({ status: "in_review" });
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);
    await user.type(await within(dialog).findByRole("textbox", { name: "Commentaire" }), "Source manquante");

    await user.click(within(dialog).getByRole("button", { name: "Rejeter" }));

    await waitFor(() => expect(changes(http)).toHaveLength(2));
    const [first, second] = changes(http);
    expect(first?.url).toBe("/api/cards/1/comments");
    expect(JSON.parse(first?.body ?? "null")).toEqual({ body: "Source manquante" });
    expect(second?.url).toBe("/api/cards/1/move");
    expect(JSON.parse(second?.body ?? "null")).toEqual({ status: "in_progress" });
  });

  it.each([{ name: "vide", text: "" }, { name: "faite d'espaces", text: "   " }])(
    "rejeter avec un commentaire $name n'envoie aucune requête et le dit",
    async ({ text }) => {
      const http = actionHttp({ status: "in_review" });
      mount(http);
      const { user, dialog } = await openDrawer(TITLE);
      const box = await within(dialog).findByRole("textbox", { name: "Commentaire" });
      if (text !== "") await user.type(box, text);

      await user.click(within(dialog).getByRole("button", { name: "Rejeter" }));

      expect(await within(dialog).findByRole("alert")).toHaveTextContent(/commentaire/i);
      expect(changes(http)).toHaveLength(0);
    },
  );
});

describe("téléchargement du livrable", () => {
  const download = (disposition: string) =>
    actionHttp(
      { status: "in_review" },
      {
        "GET /api/cards/1/deliverable": {
          status: 200,
          body: "contenu",
          headers: { "Content-Disposition": disposition },
        },
      },
    );

  it("enregistre le fichier sous le nom donné par le serveur", async () => {
    const http = download('attachment; filename="rapport-solaire.md"');
    const saveFile = mount(http);
    const { user, dialog } = await openDrawer(TITLE);

    await user.click(await within(dialog).findByRole("button", { name: "Télécharger" }));

    await waitFor(() => expect(saveFile).toHaveBeenCalledTimes(1));
    expect(saveFile.mock.calls[0]?.[0]).toBeInstanceOf(Blob);
    expect(saveFile.mock.calls[0]?.[1]).toBe("rapport-solaire.md");
    expect(reads(http, "/api/cards/1/deliverable")).toBe(1);
  });

  it.each([
    { name: "chemin relatif", disposition: 'attachment; filename="../../etc/passwd"', saved: "passwd" },
    { name: "chemin Windows", disposition: 'attachment; filename="C:\\Windows\\evil.exe"', saved: "evil.exe" },
    { name: "nom vide après le dernier séparateur", disposition: 'attachment; filename="dossier/"', saved: "livrable" },
  ])("nettoie un nom hostile ($name)", async ({ disposition, saved }) => {
    const saveFile = mount(download(disposition));
    const { user, dialog } = await openDrawer(TITLE);

    await user.click(await within(dialog).findByRole("button", { name: "Télécharger" }));

    await waitFor(() => expect(saveFile).toHaveBeenCalledTimes(1));
    expect(saveFile.mock.calls[0]?.[1]).toBe(saved);
  });

  it("affiche « Aucun livrable pour cette carte » sur un 404, sans rien enregistrer", async () => {
    const http = actionHttp(
      { status: "done" },
      { "GET /api/cards/1/deliverable": { status: 404, body: { error: "not_found", detail: "Introuvable." } } },
    );
    const saveFile = mount(http);
    const { user, dialog } = await openDrawer(TITLE);

    await user.click(await within(dialog).findByRole("button", { name: "Télécharger" }));

    expect(await within(dialog).findByText("Aucun livrable pour cette carte")).toBeInTheDocument();
    expect(saveFile).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});

describe("suppression", () => {
  it("demande une confirmation : Annuler n'envoie aucune requête", async () => {
    const http = actionHttp();
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);

    await user.click(await within(dialog).findByRole("button", { name: "Supprimer" }));
    const confirmation = await screen.findByRole("alertdialog");
    await user.click(within(confirmation).getByRole("button", { name: "Annuler" }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(changes(http)).toHaveLength(0);
    expect(screen.getByRole("dialog", { name: new RegExp(TITLE) })).toBeInTheDocument();
  });

  it("confirmer appelle DELETE, ferme le tiroir et retire la carte du tableau", async () => {
    let cards: unknown[] = [card(1, TITLE)];
    const http = actionHttp(
      {},
      {
        "GET /api/cards": () => ({ status: 200, body: { cards } }),
        "DELETE /api/cards/1": () => {
          cards = [];
          return { status: 204 };
        },
      },
    );
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);

    await user.click(await within(dialog).findByRole("button", { name: "Supprimer" }));
    const confirmation = await screen.findByRole("alertdialog");
    await user.click(within(confirmation).getByRole("button", { name: "Supprimer" }));

    await waitFor(() => expect(changes(http).map((r) => `${r.method} ${r.url}`)).toEqual(["DELETE /api/cards/1"]));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(screen.queryByText(TITLE)).toBeNull());
    expect(window.location.pathname).toBe("/");
  });
});

describe("refus du serveur", () => {
  it.each([
    { status: 409, error: "conflict", detail: "Transition refusée : la carte est verrouillée." },
    { status: 422, error: "invalid_input", detail: "Donnée refusée par le serveur." },
    { status: 404, error: "not_found", detail: "Introuvable." },
  ])("un refus $status affiche son detail, garde le tiroir ouvert", async ({ status, error, detail: text }) => {
    const http = actionHttp({}, { "POST /api/cards/1/move": { status, body: { error, detail: text } } });
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);

    await user.click(await within(dialog).findByRole("button", { name: "Lancer" }));

    expect(await within(dialog).findByText(text)).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: new RegExp(TITLE) })).toBeInTheDocument();
  });

  it("garde la réponse saisie quand le déplacement est refusé", async () => {
    const http = actionHttp(
      { status: "needs_info" },
      { "POST /api/cards/1/move": { status: 409, body: { error: "conflict", detail: "Déplacement refusé." } } },
    );
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);
    const box = await within(dialog).findByRole("textbox", { name: "Commentaire" });
    await user.type(box, "Ma réponse");

    await user.click(within(dialog).getByRole("button", { name: "Répondre et relancer" }));

    expect(await within(dialog).findByText("Déplacement refusé.")).toBeInTheDocument();
    expect(within(dialog).getByRole("textbox", { name: "Commentaire" })).toHaveValue("Ma réponse");
  });

  it("affiche le detail hostile en texte, sans créer d'élément (I1)", async () => {
    const hostile = "<img src=x onerror=alert(1)><script>alert(2)</script>";
    const http = actionHttp({}, { "POST /api/cards/1/move": { status: 409, body: { error: "conflict", detail: hostile } } });
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);

    await user.click(await within(dialog).findByRole("button", { name: "Lancer" }));

    expect(await within(dialog).findByText(hostile)).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("script")).toBeNull();
  });
});

describe("modification", () => {
  async function openEdit(over: Overrides = {}, extra: Record<string, Handler> = {}) {
    const http = actionHttp(over, extra);
    mount(http);
    const { user, dialog } = await openDrawer(TITLE);
    await user.click(await within(dialog).findByRole("button", { name: "Modifier" }));
    const form = await screen.findByRole("button", { name: "Enregistrer" });
    return { http, user, form };
  }

  const patchBody = (http: FakeHttp): unknown => {
    const request = changes(http).find((r) => r.method === "PATCH");
    return request === undefined ? undefined : JSON.parse(request.body ?? "null");
  };

  it("préremplit le formulaire avec la carte", async () => {
    await openEdit({ params: { subject: "Énergie solaire" }, max_budget_usd: 2.5 });

    expect(screen.getByLabelText(/^Titre/)).toHaveValue(TITLE);
    expect(screen.getByLabelText(/^Sujet/)).toHaveValue("Énergie solaire");
    expect(screen.getByLabelText(/^Budget/)).toHaveValue("2.5");
  });

  it("n'envoie que le titre quand seul le titre change", async () => {
    const { http, user, form } = await openEdit();
    const title = screen.getByLabelText(/^Titre/);
    await user.clear(title);
    await user.type(title, "Nouveau titre");

    await user.click(form);

    await waitFor(() => expect(patchBody(http)).toEqual({ title: "Nouveau titre" }));
    expect(changes(http)).toHaveLength(1);
  });

  it("n'envoie que le paramètre changé, sous params", async () => {
    const { http, user, form } = await openEdit({ params: { subject: "Ancien sujet" } });
    const subject = screen.getByLabelText(/^Sujet/);
    await user.clear(subject);
    await user.type(subject, "Énergie éolienne");

    await user.click(form);

    await waitFor(() => expect(patchBody(http)).toEqual({ params: { subject: "Énergie éolienne" } }));
  });

  it("envoie le budget changé en nombre", async () => {
    const { http, user, form } = await openEdit();
    await user.type(screen.getByLabelText(/^Budget/), "5");

    await user.click(form);

    await waitFor(() => expect(patchBody(http)).toEqual({ max_budget_usd: 5 }));
  });

  it("un refus 422 affiche son detail, garde le tiroir ouvert et la saisie", async () => {
    const { user, form } = await openEdit(
      {},
      { "PATCH /api/cards/1": { status: 422, body: { error: "invalid_input", detail: "Valeur refusée par le serveur." } } },
    );
    const title = screen.getByLabelText(/^Titre/);
    await user.clear(title);
    await user.type(title, "Titre trop mal");

    await user.click(form);

    expect(await screen.findByText("Valeur refusée par le serveur.")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByLabelText(/^Titre/)).toHaveValue("Titre trop mal");
  });
});
