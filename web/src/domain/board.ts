import type { Card, Status } from "../api/types";
import { failureLabel, statusLabel } from "./labels";

export interface ColumnView {
  status: Status;
  label: string;
  cards: Card[];
  pending: Card[];
  count: number;
}

const COLUMNS: Status[] = ["todo", "in_progress", "in_review", "done"];

export function toColumns(cards: Card[]): ColumnView[] {
  return COLUMNS.map((status) => {
    const own = cards.filter((c) => c.status === status);
    const pending = status === "todo" ? cards.filter((c) => c.status === "needs_info") : [];
    return { status, label: statusLabel(status), cards: own, pending, count: own.length + pending.length };
  });
}

export interface Badge {
  kind: "failed" | "needs_info" | "in_review";
  label: string;
}

export function badgeOf(card: Card): Badge | null {
  if (card.failed) {
    const reason = card.failure_reason === null ? "" : ` · ${failureLabel(card.failure_reason)}`;
    return { kind: "failed", label: `Échec${reason}` };
  }
  if (card.status === "needs_info") return { kind: "needs_info", label: "Question du tri" };
  if (card.status === "in_review") return { kind: "in_review", label: "Prêt à valider" };
  return null;
}
