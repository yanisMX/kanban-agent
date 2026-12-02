import meta from "./contract/meta.json";

export interface Reply {
  status: number;
  body?: unknown;
  headers?: Record<string, string>;
}

export interface LoggedRequest {
  url: string;
  method: string;
  credentials: RequestCredentials | undefined;
  headers: Record<string, string>;
  body: string | null;
}

export type Handler = Reply | ((request: LoggedRequest) => Reply | Promise<Reply>);

export interface FakeHttp {
  fetch: typeof fetch;
  log: LoggedRequest[];
  set(route: string, handler: Handler): void;
}

export const ME = { email: "eleve@example.com", role: "member" };

/** Réponses du contrat, par « MÉTHODE /chemin ». Une route absente répond 404 `not_found`. */
export function createFakeHttp(routes: Record<string, Handler> = {}): FakeHttp {
  const table: Record<string, Handler> = {
    "GET /api/me": { status: 200, body: ME },
    "GET /api/meta": { status: 200, body: meta },
    "DELETE /api/session": { status: 204 },
    ...routes,
  };
  const log: LoggedRequest[] = [];
  const fakeFetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = (init?.method ?? "GET").toUpperCase();
    const headers: Record<string, string> = {};
    new Headers(init?.headers).forEach((value, name) => {
      headers[name.toLowerCase()] = value;
    });
    const request: LoggedRequest = {
      url,
      method,
      credentials: init?.credentials,
      headers,
      body: typeof init?.body === "string" ? init.body : null,
    };
    log.push(request);
    const handler = table[`${method} ${url.split("?")[0]}`];
    const reply: Reply = handler
      ? typeof handler === "function"
        ? await handler(request)
        : handler
      : { status: 404, body: { error: "not_found", detail: "Introuvable." } };
    const text = reply.body === undefined ? null : JSON.stringify(reply.body);
    return new Response(reply.status === 204 ? null : text, {
      status: reply.status,
      headers: { "Content-Type": "application/json", ...reply.headers },
    });
  }) as typeof fetch;
  return {
    fetch: fakeFetch,
    log,
    set(route, handler) {
      table[route] = handler;
    },
  };
}
