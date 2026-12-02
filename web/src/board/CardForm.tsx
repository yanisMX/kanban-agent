import { useEffect, useState } from "react";
import type { FormEvent, JSX } from "react";
import { ApiError } from "../api/client";
import type { ApiClient } from "../api/client";
import type { Card, Meta } from "../api/types";
import { Sheet, SheetClose, SheetContent, SheetTitle } from "../components/ui/sheet";
import { EMPTY_VALUES, fieldErrorsFrom422, toCreatePayload, validateCardForm } from "../domain/cardForm";
import type { CardFormValues, FieldErrors, FieldName } from "../domain/cardForm";
import { depthLabel, formatLabel, taskTypeLabel } from "../domain/labels";

const FIELD_LABELS: Record<FieldName, string> = {
  title: "Titre",
  description: "Description",
  taskType: "Type",
  outputFormat: "Format",
  subject: "Sujet",
  goal: "Objectif",
  audience: "Public",
  depth: "Profondeur",
  budget: "Budget",
};

type MetaState = { state: "loading" } | { state: "failed" } | { state: "ready"; meta: Meta };

/** Tiroir de création : listes et bornes lues dans `GET /api/meta`. */
export function CardForm(props: {
  api: ApiClient;
  onClose: () => void;
  onCreated: (card: Card) => void;
}): JSX.Element {
  const { api, onClose, onCreated } = props;
  const [metaState, setMetaState] = useState<MetaState>({ state: "loading" });
  const [values, setValues] = useState<CardFormValues>(EMPTY_VALUES);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [other, setOther] = useState<string[]>([]);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    let active = true;
    api.meta().then(
      (meta) => active && setMetaState({ state: "ready", meta }),
      () => active && setMetaState({ state: "failed" }),
    );
    return () => {
      active = false;
    };
  }, [api]);

  const meta = metaState.state === "ready" ? metaState.meta : null;
  const limit = (key: string): number | undefined => meta?.limits[key];

  function set(name: FieldName, value: string): void {
    setValues((current) => ({ ...current, [name]: value }));
  }

  async function submit(event: FormEvent): Promise<void> {
    event.preventDefault();
    if (meta === null || sending) return;
    const found = validateCardForm(values, meta);
    setErrors(found);
    setOther([]);
    if (Object.keys(found).length > 0) return;
    setSending(true);
    try {
      onCreated(await api.createCard(toCreatePayload(values, meta)));
    } catch (error) {
      if (error instanceof ApiError && error.status === 422) {
        const parsed = fieldErrorsFrom422(error.detail);
        setErrors(parsed.fields);
        setOther(parsed.other);
      } else {
        setOther([error instanceof ApiError ? error.detail : "Une erreur est survenue. Réessayez."]);
      }
    } finally {
      setSending(false);
    }
  }

  function describe(name: FieldName, required: boolean) {
    const message = errors[name];
    return {
      id: `card-form-${name}`,
      "aria-required": required ? (true as const) : undefined,
      "aria-invalid": message === undefined ? undefined : (true as const),
      "aria-describedby": message === undefined ? undefined : `card-form-${name}-error`,
    };
  }

  function field(name: FieldName, control: JSX.Element, required = false): JSX.Element {
    return (
      <div key={name} className="flex flex-col gap-1">
        <label htmlFor={`card-form-${name}`} className="text-xs text-muted">
          {FIELD_LABELS[name]}
          {required ? " *" : ""}
        </label>
        {control}
        {errors[name] !== undefined && <p id={`card-form-${name}-error`} className="m-0 text-xs text-bad">{errors[name]}</p>}
      </div>
    );
  }

  function text(name: FieldName, maxKey: string, required = false): JSX.Element {
    return field(
      name,
      <input type="text" value={values[name]} maxLength={limit(maxKey)} onChange={(e) => set(name, e.target.value)} {...describe(name, required)} />,
      required,
    );
  }

  function select(name: FieldName, options: string[], label: (value: string) => string, required = false): JSX.Element {
    return field(
      name,
      <select value={values[name]} onChange={(e) => set(name, e.target.value)} {...describe(name, required)}>
        <option value="">Choisir…</option>
        {options.map((option) => (
          <option key={option} value={option}>
            {label(option)}
          </option>
        ))}
      </select>,
      required,
    );
  }

  const summary = [...Object.values(errors), ...other];

  return (
    <Sheet open onOpenChange={(open) => !open && onClose()}>
      <SheetContent aria-describedby={undefined}>
        <div className="mb-3 flex items-start justify-between gap-3 border-b border-line pb-3">
          <SheetTitle className="m-0 text-base font-semibold text-ink">Nouvelle carte</SheetTitle>
          <SheetClose className="rounded-[var(--radius)] border border-transparent px-2 py-1 text-muted hover:text-ink">Fermer</SheetClose>
        </div>
        {metaState.state === "failed" && <p className="text-sm text-bad">Impossible de charger le formulaire. Réessayez.</p>}
        {meta !== null && (
          <form noValidate onSubmit={(event) => void submit(event)} className="flex flex-col gap-3">
            <p className="m-0 text-xs text-muted">Les champs obligatoires sont marqués d'une étoile (*).</p>
            {summary.length > 0 && (
              <div role="alert" className="rounded-[var(--radius)] border border-bad bg-bad-soft p-2 text-sm text-bad">
                <ul>
                  {summary.map((message, index) => (
                    <li key={index}>{message}</li>
                  ))}
                </ul>
              </div>
            )}
            {text("title", "title_max_length", true)}
            {field(
              "description",
              <textarea
                value={values.description}
                maxLength={limit("description_max_length")}
                onChange={(e) => set("description", e.target.value)}
                {...describe("description", true)}
              />,
              true,
            )}
            {select("taskType", meta.task_types, taskTypeLabel, true)}
            {select("outputFormat", meta.output_formats, formatLabel, true)}
            {text("subject", "subject_max_length")}
            {text("goal", "goal_max_length")}
            {text("audience", "audience_max_length")}
            {select("depth", meta.depths, depthLabel)}
            {field(
              "budget",
              <input type="text" inputMode="decimal" value={values.budget} onChange={(e) => set("budget", e.target.value)} {...describe("budget", false)} />,
            )}
            <button type="submit" disabled={sending}>
              Créer la carte
            </button>
          </form>
        )}
      </SheetContent>
    </Sheet>
  );
}
