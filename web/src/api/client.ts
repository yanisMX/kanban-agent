import type { AccountView, BudgetSettings, Card, CardDetail, CardPatch, Comment, Invitation, Me, Meta, NewCardPayload, Schedule, Status } from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail: string;

  constructor(status: number, code: string, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

export interface ApiClient {
  me(): Promise<Me>;
  meta(): Promise<Meta>;
  schedule(): Promise<Schedule>;
  openSession(idToken: string): Promise<Me>;
  closeSession(): Promise<void>;
  listCards(): Promise<Card[]>;
  getCard(id: number): Promise<CardDetail>;
  createCard(p: NewCardPayload): Promise<Card>;
  updateCard(id: number, p: CardPatch): Promise<Card>;
  moveCard(id: number, status: Status): Promise<Card>;
  addComment(id: number, body: string): Promise<Comment>;
  deleteCard(id: number): Promise<void>;
  deliverable(id: number): Promise<{ file: Blob; name: string }>;
  admin: {
    users(): Promise<AccountView[]>;
    updateUser(id: number, p: Record<string, unknown>): Promise<AccountView>;
    invitations(): Promise<Invitation[]>;
    invite(email: string): Promise<Invitation>;
    revoke(id: number): Promise<void>;
    settings(): Promise<BudgetSettings>;
    updateSettings(p: BudgetSettings): Promise<BudgetSettings>;
  };
}

const GENERIC_DETAIL = "Une erreur est survenue. Réessayez.";
const NETWORK_DETAIL = "Le serveur est injoignable. Réessayez.";

function deliverableName(disposition: string | null): string {
  const match = /filename="([^"]*)"/.exec(disposition ?? "");
  // eslint-disable-next-line no-control-regex
  const raw = (match?.[1] ?? "").replace(/[\u0000-\u001f\u007f]/g, "");
  const name = raw.split(/[/\\]/).pop() ?? "";
  return name === "" || name === "." || name === ".." ? "livrable" : name;
}

export function createApiClient(fetchFn: typeof fetch, onUnauthorized: () => void): ApiClient {
  async function send(method: string, path: string, body?: unknown): Promise<Response> {
    const headers: Record<string, string> = {};
    const init: RequestInit = { method, credentials: "same-origin", headers };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    let response: Response;
    try {
      response = await fetchFn(`/api${path}`, init);
    } catch {
      throw new ApiError(0, "network", NETWORK_DETAIL);
    }
    if (response.ok) return response;
    let code = "error";
    let detail = GENERIC_DETAIL;
    try {
      const payload = (await response.json()) as { error?: unknown; detail?: unknown };
      if (typeof payload.error === "string") code = payload.error;
      if (typeof payload.detail === "string" && payload.detail !== "") detail = payload.detail;
    } catch {
      // corps illisible : détail générique
    }
    if (response.status === 401) onUnauthorized();
    throw new ApiError(response.status, code, detail);
  }

  async function json<T>(method: string, path: string, body?: unknown): Promise<T> {
    return (await (await send(method, path, body)).json()) as T;
  }

  async function empty(method: string, path: string, body?: unknown): Promise<void> {
    await send(method, path, body);
  }

  return {
    me: () => json("GET", "/me"),
    meta: () => json("GET", "/meta"),
    schedule: () => json("GET", "/schedule"),
    openSession: (idToken) => json("POST", "/session", { id_token: idToken }),
    closeSession: () => empty("DELETE", "/session"),
    listCards: async () => ((await json("GET", "/cards")) as { cards: Card[] }).cards,
    getCard: (id) => json("GET", `/cards/${id}`),
    createCard: (p) => json("POST", "/cards", p),
    updateCard: (id, p) => json("PATCH", `/cards/${id}`, p),
    moveCard: (id, status) => json("POST", `/cards/${id}/move`, { status }),
    addComment: (id, body) => json("POST", `/cards/${id}/comments`, { body }),
    deleteCard: (id) => empty("DELETE", `/cards/${id}`),
    deliverable: async (id) => {
      const response = await send("GET", `/cards/${id}/deliverable`);
      return { file: await response.blob(), name: deliverableName(response.headers.get("Content-Disposition")) };
    },
    admin: {
      users: async () => ((await json("GET", "/admin/users")) as { users: AccountView[] }).users,
      updateUser: (id, p) => json("PATCH", `/admin/users/${id}`, p),
      invitations: async () =>
        ((await json("GET", "/admin/invitations")) as { invitations: Invitation[] }).invitations,
      invite: (email) => json("POST", "/admin/invitations", { email }),
      revoke: (id) => empty("DELETE", `/admin/invitations/${id}`),
      settings: () => json("GET", "/admin/settings"),
      updateSettings: (p) => json("PATCH", "/admin/settings", p),
    },
  };
}
