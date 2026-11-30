import { describe, expect, it, vi } from "vitest";

import { createApiClient } from "../src/api/client";
import { createFakeHttp, ME } from "./fakes/http";

describe("createApiClient", () => {
  it("lit /api/me par une adresse relative, same-origin, sans Authorization", async () => {
    const http = createFakeHttp();
    const client = createApiClient(http.fetch, vi.fn());

    expect(await client.me()).toEqual(ME);

    expect(http.log).toHaveLength(1);
    expect(http.log[0]).toMatchObject({ url: "/api/me", method: "GET", credentials: "same-origin" });
    expect(Object.keys(http.log[0]?.headers ?? {})).not.toContain("authorization");
  });

  it("ouvre la session par POST /api/session avec le jeton dans le corps", async () => {
    const http = createFakeHttp({ "POST /api/session": { status: 200, body: ME } });
    const client = createApiClient(http.fetch, vi.fn());

    await client.openSession("jeton-1");

    expect(http.log[0]).toMatchObject({ url: "/api/session", method: "POST", credentials: "same-origin" });
    expect(JSON.parse(http.log[0]?.body ?? "null")).toEqual({ id_token: "jeton-1" });
  });

  it("signale un 401 par onUnauthorized et rejette en ApiError", async () => {
    const http = createFakeHttp({ "GET /api/me": { status: 401, body: { error: "unauthorized", detail: "Connexion requise." } } });
    const onUnauthorized = vi.fn();
    const client = createApiClient(http.fetch, onUnauthorized);

    await expect(client.me()).rejects.toMatchObject({ status: 401, code: "unauthorized" });

    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("traduit {error, detail} en ApiError sans appeler onUnauthorized", async () => {
    const http = createFakeHttp({
      "POST /api/cards/3/move": { status: 409, body: { error: "invalid_move", detail: "Déplacement interdit." } },
    });
    const onUnauthorized = vi.fn();
    const client = createApiClient(http.fetch, onUnauthorized);

    await expect(client.moveCard(3, "done")).rejects.toMatchObject({
      status: 409,
      code: "invalid_move",
      detail: "Déplacement interdit.",
    });
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("donne le statut 0 à un échec réseau", async () => {
    const failing = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }) as unknown as typeof fetch;
    const client = createApiClient(failing, vi.fn());

    await expect(client.me()).rejects.toMatchObject({ status: 0 });
  });

  it("donne un détail générique à un corps illisible", async () => {
    const broken = vi.fn(async () => new Response("<html>oups</html>", { status: 500 })) as unknown as typeof fetch;
    const client = createApiClient(broken, vi.fn());

    const error = await client.me().catch((e: unknown) => e);

    expect(error).toMatchObject({ status: 500 });
    expect((error as { detail: string }).detail).not.toContain("<html>");
    expect((error as { detail: string }).detail).not.toBe("");
  });

  it.each([
    ['attachment; filename="rapport.md"', "rapport.md"],
    ['attachment; filename="../../etc/passwd"', "passwd"],
    ['attachment; filename="C:\\temp\\rapport.pdf"', "rapport.pdf"],
    ['attachment; filename="rap\u0001port.md"', "rapport.md"],
    ["attachment", "livrable"],
  ])("nomme le livrable depuis %s", async (disposition, expected) => {
    const http = createFakeHttp();
    const fetchFn = (async () =>
      new Response("contenu", { status: 200, headers: { "Content-Disposition": disposition } })) as typeof fetch;
    void http;
    const client = createApiClient(fetchFn, vi.fn());

    const result = await client.deliverable(7);

    expect(result.name).toBe(expected);
  });
});
