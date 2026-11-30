export type Route = { name: "signin" } | { name: "board" } | { name: "card"; id: number } | { name: "admin" } | { name: "notFound" };

// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function parseRoute(_pathname: string): Route {
  throw new Error("not implemented");
}

export function useRoute(): Route {
  throw new Error("not implemented");
}

// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function navigate(_path: string, _options?: { replace?: boolean }): void {
  throw new Error("not implemented");
}
