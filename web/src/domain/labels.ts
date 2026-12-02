const STATUSES: Record<string, string> = {
  todo: "À faire",
  in_progress: "En cours",
  needs_info: "Précisions demandées",
  in_review: "En revue",
  done: "Terminé",
};
const TASK_TYPES: Record<string, string> = {
  create_report: "Rapport",
  benchmark: "Comparatif",
  market_study: "Étude de marché",
  case_study: "Étude de cas",
};
const FORMATS: Record<string, string> = { md: "Markdown", pdf: "PDF", docx: "Word" };
const DEPTHS: Record<string, string> = { summary: "Synthèse", in_depth: "Approfondi" };
const ACTORS: Record<string, string> = {
  user: "Vous",
  triage: "Tri",
  worker: "Agent",
  reviewer: "Relecteur",
};
const PHASES: Record<string, string> = { triage: "tri", work: "travail", review: "relecture" };
const FAILURES: Record<string, string> = {
  error: "erreur de l'agent",
  budget_exceeded: "budget dépassé",
  max_turns: "trop d'étapes",
  timeout: "trop long",
  too_many_rejections: "trop de rejets",
  interrupted: "interrompue",
};

function pick(table: Record<string, string>, value: string): string {
  return Object.hasOwn(table, value) ? (table[value] ?? value) : value;
}

export const statusLabel = (value: string): string => pick(STATUSES, value);
export const taskTypeLabel = (value: string): string => pick(TASK_TYPES, value);
export const formatLabel = (value: string): string => pick(FORMATS, value);
export const depthLabel = (value: string): string => pick(DEPTHS, value);
export const actorLabel = (value: string): string => pick(ACTORS, value);
export const phaseLabel = (value: string): string => pick(PHASES, value);
export const failureLabel = (value: string): string => pick(FAILURES, value);

/** Montant en dollars, à la française : 1,25 puis une espace insécable et le signe. */
export function money(value: number): string {
  return value.toFixed(2).replace(".", ",") + String.fromCharCode(160) + "$";
}

/** Heure locale « HH:MM » d'un instant ISO. */
export function localTime(iso: string): string {
  const date = new Date(iso);
  const two = (n: number) => String(n).padStart(2, "0");
  return `${two(date.getHours())}:${two(date.getMinutes())}`;
}

/** Âge court d'un instant ISO, comme la maquette : « à l'instant », « 5 min », « 3 h », « 2 j ». */
export function ago(iso: string, now: number = Date.now()): string {
  const minutes = Math.round((now - new Date(iso).getTime()) / 60_000);
  if (!Number.isFinite(minutes) || minutes < 1) return "à l'instant";
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.round(minutes / 60);
  return hours < 48 ? `${hours} h` : `${Math.round(hours / 24)} j`;
}
