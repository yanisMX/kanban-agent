import { useState } from "react";
import type { FormEvent, JSX } from "react";
import { ApiError } from "../api/client";
import type { ApiClient } from "../api/client";
import type { CardDetail, Meta } from "../api/types";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "../components/ui/alert-dialog";
import { actionsFor, canDownload, canEdit } from "../domain/actions";
import type { CardAction } from "../domain/actions";
import { fieldErrorsFrom422, toPatchPayload, validateCardForm, valuesFromCard } from "../domain/cardForm";
import type { CardFormValues, FieldName } from "../domain/cardForm";
import { depthLabel, formatLabel, taskTypeLabel } from "../domain/labels";

const GENERIC = "Une erreur est survenue. Réessayez.";
const message = (error: unknown): string => (error instanceof ApiError ? error.detail : GENERIC);

const EDIT_LABELS: Record<FieldName, string> = {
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

/** Ton d'un bouton d'action, tiré de la transition et non du libellé (maquette v5 : primaire, danger, ordinaire). */
function toneOf(card: CardDetail, action: CardAction): string | undefined {
  if (card.status === "in_progress" && action.to === "todo") return "btn-danger";
  if (action.to === "done" || action.to === "in_progress") return action.comment === "required" ? undefined : "btn-primary";
  return undefined;
}

/** Mode modification : `PATCH` des seuls champs changés. */
function EditForm(props: {
  api: ApiClient;
  card: CardDetail;
  meta: Meta;
  onSaved: () => void;
  onCancel: () => void;
}): JSX.Element {
  const { api, card, meta } = props;
  const [values, setValues] = useState<CardFormValues>(() => valuesFromCard(card));
  const [errors, setErrors] = useState<string[]>([]);
  const [sending, setSending] = useState(false);

  const set = (name: FieldName, value: string): void => setValues((current) => ({ ...current, [name]: value }));

  async function submit(event: FormEvent): Promise<void> {
    event.preventDefault();
    if (sending) return;
    // Type et format viennent de la carte (liste fermée) : le serveur tranche.
    const checked = validateCardForm(values, meta);
    delete checked.taskType;
    delete checked.outputFormat;
    const found = Object.values(checked);
    setErrors(found);
    if (found.length > 0) return;
    const patch = toPatchPayload(card, values);
    if (Object.keys(patch).length === 0) {
      props.onCancel();
      return;
    }
    setSending(true);
    try {
      await api.updateCard(card.id, patch);
      props.onSaved();
    } catch (error) {
      if (error instanceof ApiError && error.status === 422) {
        const parsed = fieldErrorsFrom422(error.detail);
        setErrors([...Object.values(parsed.fields), ...parsed.other]);
      } else {
        setErrors([message(error)]);
      }
    } finally {
      setSending(false);
    }
  }

  function text(name: FieldName): JSX.Element {
    return (
      <div key={name} className="flex flex-col gap-1">
        <label htmlFor={`card-edit-${name}`} className="text-xs text-muted">{EDIT_LABELS[name]}</label>
        <input id={`card-edit-${name}`} type="text" value={values[name]} onChange={(e) => set(name, e.target.value)} />
      </div>
    );
  }

  function select(name: FieldName, options: string[], label: (value: string) => string, optional: boolean): JSX.Element {
    return (
      <div key={name} className="flex flex-col gap-1">
        <label htmlFor={`card-edit-${name}`} className="text-xs text-muted">{EDIT_LABELS[name]}</label>
        <select id={`card-edit-${name}`} value={values[name]} onChange={(e) => set(name, e.target.value)}>
          {optional && <option value="">Choisir…</option>}
          {options.map((option) => (
            <option key={option} value={option}>
              {label(option)}
            </option>
          ))}
        </select>
      </div>
    );
  }

  return (
    <form noValidate onSubmit={(event) => void submit(event)} className="mt-3 flex flex-col gap-3">
      {errors.length > 0 && (
        <div role="alert">
          <ul>
            {errors.map((error, index) => (
              <li key={index}>{error}</li>
            ))}
          </ul>
        </div>
      )}
      {text("title")}
      <div>
        <label htmlFor="card-edit-description" className="text-xs text-muted">Description</label>
        <textarea
          id="card-edit-description"
          value={values.description}
          onChange={(e) => set("description", e.target.value)}
        />
      </div>
      {select("taskType", meta.task_types, taskTypeLabel, false)}
      {select("outputFormat", meta.output_formats, formatLabel, false)}
      {text("subject")}
      {text("goal")}
      {text("audience")}
      {select("depth", meta.depths, depthLabel, true)}
      {text("budget")}
      <button type="submit" disabled={sending}>
        Enregistrer
      </button>
      <button type="button" className="btn-ghost" onClick={props.onCancel}>
        Annuler la modification
      </button>
    </form>
  );
}

/** Actions d'une carte ouverte : déplacements, réponse, livrable, modification, suppression. */
export function CardActions(props: {
  api: ApiClient;
  card: CardDetail;
  meta: Meta | null;
  saveFile: (file: Blob, name: string) => void;
  onChanged: () => Promise<void>;
  onDeleted: () => void;
}): JSX.Element {
  const { api, card, meta, saveFile } = props;
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);

  const running = card.runs.some((run) => run.status === "running");
  const actions = meta === null ? [] : actionsFor(card, meta, running);
  const withComment = actions.some((action) => action.comment !== "none");

  async function guarded(work: () => Promise<void>): Promise<void> {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (failure) {
      setError(message(failure));
    } finally {
      setBusy(false);
    }
  }

  function run(action: CardAction): Promise<void> {
    const text = comment.trim();
    if (action.comment === "required" && text === "") {
      setError("Un commentaire est obligatoire pour rejeter.");
      return Promise.resolve();
    }
    return guarded(async () => {
      if (text !== "" && action.comment !== "none") await api.addComment(card.id, text);
      await api.moveCard(card.id, action.to);
      setComment("");
      await props.onChanged();
    });
  }

  function download(): Promise<void> {
    return guarded(async () => {
      try {
        const { file, name } = await api.deliverable(card.id);
        saveFile(file, name);
      } catch (failure) {
        if (failure instanceof ApiError && failure.status === 404) setError("Aucun livrable pour cette carte");
        else throw failure;
      }
    });
  }

  if (editing && meta !== null) {
    return (
      <EditForm
        api={api}
        card={card}
        meta={meta}
        onCancel={() => setEditing(false)}
        onSaved={() => {
          setEditing(false);
          void props.onChanged();
        }}
      />
    );
  }

  const reply = actions.find((action) => action.comment !== "none");
  const others = actions.filter((action) => action !== reply);

  return (
    <div>
      {error !== null && <p role="alert" className="mb-2 mt-0 text-sm text-bad">{error}</p>}
      {withComment && (
        <div className="reply-row">
          <label htmlFor="card-comment" className="sr-only">Commentaire</label>
          <textarea
            id="card-comment"
            rows={2}
            value={comment}
            placeholder={card.status === "needs_info" ? "Réponds au tri…" : "Un retour ? L'agent repartira de ce commentaire…"}
            onChange={(e) => setComment(e.target.value)}
          />
          {reply !== undefined && (
            <button type="button" className={toneOf(card, reply)} disabled={busy} onClick={() => void run(reply)}>
              {reply.label}
            </button>
          )}
        </div>
      )}
      <div className="action-row">
      {others.map((action) => (
        <button key={action.label} type="button" className={toneOf(card, action)} disabled={busy} onClick={() => void run(action)}>
          {action.label}
        </button>
      ))}
      {canDownload(card) && (
        <button type="button" disabled={busy} onClick={() => void download()}>
          Télécharger
        </button>
      )}
      <span className="spacer" />
      {canEdit(card) && meta !== null && (
        <button type="button" className="btn-ghost" onClick={() => setEditing(true)}>
          Modifier
        </button>
      )}
      <AlertDialog>
        <AlertDialogTrigger asChild>
          <button type="button" className="btn-quiet-danger">Supprimer</button>
        </AlertDialogTrigger>
        <AlertDialogContent>
          <AlertDialogTitle>Supprimer cette carte ?</AlertDialogTitle>
          <AlertDialogDescription>La carte et son fil seront supprimés.</AlertDialogDescription>
          <div className="flex justify-end gap-2">
          <AlertDialogCancel>Annuler</AlertDialogCancel>
          <AlertDialogAction
            className="btn-danger"
            onClick={() =>
              void guarded(async () => {
                await api.deleteCard(card.id);
                props.onDeleted();
              })
            }
          >
            Supprimer
          </AlertDialogAction>
          </div>
        </AlertDialogContent>
      </AlertDialog>
      </div>
    </div>
  );
}
