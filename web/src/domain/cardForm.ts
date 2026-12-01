import type { Card, CardPatch, Meta, NewCardPayload } from "../api/types";

export interface CardFormValues {
  title: string;
  description: string;
  taskType: string;
  outputFormat: string;
  subject: string;
  goal: string;
  audience: string;
  depth: string;
  budget: string;
}

export type FieldName = keyof CardFormValues;
export type FieldErrors = Partial<Record<FieldName, string>>;

export const EMPTY_VALUES: CardFormValues = {
  title: "",
  description: "",
  taskType: "",
  outputFormat: "",
  subject: "",
  goal: "",
  audience: "",
  depth: "",
  budget: "",
};

/** Budget saisi (virgule ou point) ; NaN si ce n'est pas un nombre. */
function parseBudget(text: string): number {
  const clean = text.trim().replace(",", ".");
  return clean === "" ? Number.NaN : Number(clean);
}

/** Règles d'affichage seulement : le serveur tranche. Aucune erreur = formulaire complet. */
export function validateCardForm(values: CardFormValues, meta: Meta): FieldErrors {
  const errors: FieldErrors = {};
  if (values.title.trim() === "") errors.title = "Le titre est obligatoire.";
  if (values.description.trim() === "") errors.description = "La description est obligatoire.";
  if (values.taskType === "") errors.taskType = "Choisissez un type.";
  if (values.outputFormat === "") errors.outputFormat = "Choisissez un format.";
  if (values.budget.trim() !== "") {
    const budget = parseBudget(values.budget);
    const minimum = meta.limits["max_budget_usd_exclusive_minimum"] ?? 0;
    if (!Number.isFinite(budget) || budget <= minimum) {
      errors.budget = "Le budget doit être un nombre supérieur à " + String(minimum) + ".";
    }
  }
  return errors;
}

/** Corps de `POST /api/cards` : seuls les champs remplis. */
export function toCreatePayload(values: CardFormValues, meta: Meta): NewCardPayload {
  const params: Record<string, unknown> = { task_type: values.taskType, output_format: values.outputFormat };
  const optional: [string, string][] = [
    ["subject", values.subject],
    ["goal", values.goal],
    ["audience", values.audience],
    ["depth", values.depth],
  ];
  for (const [key, value] of optional) if (value.trim() !== "") params[key] = value.trim();
  const payload: Record<string, unknown> = {
    role: meta.roles[0],
    title: values.title.trim(),
    description: values.description.trim(),
    params,
  };
  if (values.budget.trim() !== "") payload["max_budget_usd"] = parseBudget(values.budget);
  return payload;
}

const FIELD_OF_LOC: Record<string, FieldName> = {
  title: "title",
  description: "description",
  "params.task_type": "taskType",
  "params.output_format": "outputFormat",
  "params.subject": "subject",
  "params.goal": "goal",
  "params.audience": "audience",
  "params.depth": "depth",
  max_budget_usd: "budget",
};

const PREFIX = "Donnée invalide, ";

/** Lit `title : …`, `params.subject : …` dans le message du cœur ; le reste va dans `other`. */
export function fieldErrorsFrom422(detail: string): { fields: FieldErrors; other: string[] } {
  const fields: FieldErrors = {};
  if (!detail.startsWith(PREFIX)) return { fields, other: [detail] };
  const other: string[] = [];
  for (const part of detail.slice(PREFIX.length).split(" ; ")) {
    const cut = part.indexOf(" : ");
    const field = cut < 0 ? undefined : FIELD_OF_LOC[part.slice(0, cut)];
    if (field === undefined) other.push(part);
    else fields[field] ??= part.slice(cut + 3);
  }
  return { fields, other };
}

/** Valeurs du formulaire pour une carte existante. */
export function valuesFromCard(card: Card): CardFormValues {
  return {
    title: card.title,
    description: card.description,
    taskType: card.params.task_type ?? "",
    outputFormat: card.params.output_format ?? "",
    subject: card.params.subject ?? "",
    goal: card.params.goal ?? "",
    audience: card.params.audience ?? "",
    depth: card.params.depth ?? "",
    budget: card.max_budget_usd === null ? "" : String(card.max_budget_usd),
  };
}

/** Corps de `PATCH /api/cards/{id}` : seuls les champs changés ; un champ vidé part à `null`. */
export function toPatchPayload(card: Card, values: CardFormValues): CardPatch {
  const before = valuesFromCard(card);
  const patch: Record<string, unknown> = {};
  if (values.title.trim() !== before.title) patch["title"] = values.title.trim();
  if (values.description.trim() !== before.description) patch["description"] = values.description.trim();
  const params: Record<string, unknown> = {};
  const keys: [string, "taskType" | "outputFormat" | "subject" | "goal" | "audience" | "depth"][] = [
    ["task_type", "taskType"],
    ["output_format", "outputFormat"],
    ["subject", "subject"],
    ["goal", "goal"],
    ["audience", "audience"],
    ["depth", "depth"],
  ];
  for (const [key, field] of keys) {
    if (values[field].trim() !== before[field]) params[key] = values[field].trim() === "" ? null : values[field].trim();
  }
  if (Object.keys(params).length > 0) patch["params"] = params;
  if (values.budget.trim() !== before.budget) {
    patch["max_budget_usd"] = values.budget.trim() === "" ? null : parseBudget(values.budget);
  }
  return patch;
}
