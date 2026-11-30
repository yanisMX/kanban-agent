/**
 * Lecture des stockages du navigateur pour vérifier qu'ils restent vides (I2).
 * L'accès par chaîne évite la règle ESLint qui interdit ces API dans le code de l'application ;
 * un test a le droit de les inspecter.
 */
export type StorageKind = "localStorage" | "sessionStorage";

export function storageOf(kind: StorageKind): Storage {
  return window[kind];
}

export function readCookie(): string {
  return document["cookie"];
}
