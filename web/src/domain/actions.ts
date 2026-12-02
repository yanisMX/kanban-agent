import type { Card, Meta, Status } from "../api/types";

export interface CardAction {
  label: string;
  to: Status;
  /** Vrai pour répondre ou rejeter : un commentaire accompagne le déplacement. */
  comment: "none" | "optional" | "required";
}

const LABELS: Record<string, string> = {
  "todo>in_progress": "Lancer",
  "needs_info>todo": "Remettre à faire",
  "needs_info>in_progress": "Répondre et relancer",
  "in_progress>todo": "Annuler",
  "in_review>done": "Valider",
  "in_review>in_progress": "Rejeter",
};

/** Transitions réservées à l'agent : jamais proposées. */
const AGENT_ONLY = new Set(["in_progress>needs_info", "in_progress>in_review"]);

/** Règles d'affichage seulement : le serveur tranche. */
export function actionsFor(card: Pick<Card, "status" | "failed">, meta: Meta, running: boolean): CardAction[] {
  if (card.failed) {
    const found: CardAction[] = [];
    if (meta.acknowledge.includes("todo")) found.push({ label: "Acquitter (À faire)", to: "todo", comment: "none" });
    if (meta.acknowledge.includes("in_progress")) found.push({ label: "Acquitter et lancer", to: "in_progress", comment: "none" });
    return found;
  }
  const found: CardAction[] = [];
  for (const target of meta.transitions[card.status] ?? []) {
    const key = `${card.status}>${target}`;
    if (AGENT_ONLY.has(key)) continue;
    const label = LABELS[key];
    if (label === undefined) continue;
    const comment = key === "in_review>in_progress" ? "required" : key === "needs_info>in_progress" ? "optional" : "none";
    found.push({ label, to: target as Status, comment });
  }
  if (running && card.status === "in_progress") found.push({ label: "Annuler", to: "todo", comment: "none" });
  return found;
}

export const canDownload = (card: Pick<Card, "status">): boolean => card.status === "in_review" || card.status === "done";

export const canEdit = (card: Pick<Card, "status" | "failed">): boolean =>
  card.failed || card.status === "todo" || card.status === "needs_info";
