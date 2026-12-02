import { useSyncExternalStore } from "react";

export type Route = { name: "signin" } | { name: "board" } | { name: "card"; id: number } | { name: "admin" } | { name: "notFound" };

export function parseRoute(pathname: string): Route {
  if (pathname === "/connexion") return { name: "signin" };
  if (pathname === "/") return { name: "board" };
  if (pathname === "/administration") return { name: "admin" };
  const card = /^\/cartes\/([1-9][0-9]*)$/.exec(pathname);
  if (card) return { name: "card", id: Number(card[1]) };
  return { name: "notFound" };
}

function subscribe(listener: () => void): () => void {
  window.addEventListener("popstate", listener);
  window.addEventListener("app:navigate", listener);
  return () => {
    window.removeEventListener("popstate", listener);
    window.removeEventListener("app:navigate", listener);
  };
}

export function useRoute(): Route {
  const pathname = useSyncExternalStore(subscribe, () => window.location.pathname);
  return parseRoute(pathname);
}

export function navigate(path: string, options?: { replace?: boolean }): void {
  if (options?.replace) window.history.replaceState({}, "", path);
  else window.history.pushState({}, "", path);
  window.dispatchEvent(new Event("app:navigate"));
}
