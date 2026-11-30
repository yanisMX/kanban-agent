import type { AccountView, BudgetSettings, Card, CardDetail, CardPatch, Comment, Invitation, Me, Meta, NewCardPayload, Schedule, Status } from "./types";

export class ApiError extends Error {}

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

// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function createApiClient(_fetchFn: typeof fetch, _onUnauthorized: () => void): ApiClient {
  throw new Error("not implemented");
}
