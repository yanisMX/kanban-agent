const KEY = "pending-email";

export function savePendingEmail(email: string): void {
  sessionStorage.setItem(KEY, email);
}

export function readPendingEmail(): string | null {
  return sessionStorage.getItem(KEY);
}

export function clearPendingEmail(): void {
  sessionStorage.removeItem(KEY);
}
