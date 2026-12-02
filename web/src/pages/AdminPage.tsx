import { useCallback, useState } from "react";
import type { FormEvent, JSX } from "react";
import { ApiError } from "../api/client";
import type { ApiClient } from "../api/client";
import type { AccountView, BudgetSettings, Invitation } from "../api/types";
import { money } from "../domain/labels";
import { usePolling } from "../hooks/usePolling";

const REFRESH_MS = 30_000;

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.detail : "Une erreur est survenue. Réessayez.";
}

function parseAmount(text: string): number | null {
  const value = text.trim().replace(",", ".");
  if (value === "") return null;
  const amount = Number(value);
  return Number.isNaN(amount) ? null : amount;
}

/** Champ de plafond ; le parent le remonte (`key`) quand la valeur du serveur change. */
function AmountField(props: {
  label: string;
  value: number;
  onSave: (amount: number) => Promise<void>;
  onInvalid: () => void;
}): JSX.Element {
  const [draft, setDraft] = useState(String(props.value));
  return (
    <form
      className="admin-form"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        const amount = parseAmount(draft);
        if (amount === null) props.onInvalid();
        else void props.onSave(amount);
      }}
    >
      <label>
        {props.label}
        <input type="text" inputMode="decimal" value={draft} onChange={(event) => setDraft(event.target.value)} />
      </label>
      <button type="submit">Enregistrer</button>
    </form>
  );
}

export function AdminPage(props: { api: ApiClient }): JSX.Element {
  const { api } = props;
  const [users, setUsers] = useState<AccountView[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [settings, setSettings] = useState<BudgetSettings | null>(null);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");

  const load = useCallback(async () => {
    const results = await Promise.allSettled([api.admin.users(), api.admin.invitations(), api.admin.settings()]);
    const [u, i, s] = results;
    if (u.status === "fulfilled") setUsers(u.value);
    if (i.status === "fulfilled") setInvitations(i.value);
    if (s.status === "fulfilled") setSettings(s.value);
    const failed = results.find((result) => result.status === "rejected");
    if (failed?.status === "rejected") setError(messageOf(failed.reason));
  }, [api]);

  usePolling(load, REFRESH_MS, true);

  async function run(action: () => Promise<unknown>): Promise<void> {
    setError("");
    try {
      await action();
    } catch (failure) {
      setError(messageOf(failure));
      return;
    }
    await load();
  }

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 p-5">
      <h1 className="m-0 text-lg font-semibold text-ink">Administration</h1>
      {error !== "" && <p role="alert" className="m-0 rounded-[var(--radius)] border border-bad bg-bad-soft p-2 text-sm text-bad">{error}</p>}
      <section aria-labelledby="admin-accounts" className="flex flex-col gap-2 rounded-[var(--radius)] border border-line bg-panel p-4">
        <h2 id="admin-accounts" className="m-0 text-xs font-semibold uppercase tracking-wide text-muted">Comptes</h2>
        <ul className="m-0 flex list-none flex-col gap-3 p-0 text-sm">
          {users.map((account) => (
            <li key={account.id} className="admin-row flex flex-wrap items-end gap-x-3 gap-y-2 border-b border-line pb-4 last:border-b-0 last:pb-0">
              <span className="w-full">
                <span className="font-medium">{account.email}</span>{" "}
                <span className="pill">{account.role === "admin" ? "Administrateur" : "Membre"}</span>{" "}
                <span className={`pill tone ${account.status === "active" ? "bg-ok-soft text-ok" : "bg-bad-soft text-bad"}`}>{account.status === "active" ? "Actif" : "Désactivé"}</span>{" "}
                <span className="text-xs text-muted">{money(account.spent_today_usd)} aujourd'hui</span>
              </span>
              <AmountField
                key={account.daily_budget_usd}
                label="Plafond quotidien"
                value={account.daily_budget_usd}
                onSave={(amount) => run(() => api.admin.updateUser(account.id, { daily_budget_usd: amount }))}
                onInvalid={() => setError("Plafond invalide.")}
              />
              {account.status === "active" ? (
                <button type="button" className="btn-danger" onClick={() => void run(() => api.admin.updateUser(account.id, { status: "disabled" }))}>
                  Désactiver
                </button>
              ) : (
                <button type="button" onClick={() => void run(() => api.admin.updateUser(account.id, { status: "active" }))}>
                  Réactiver
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="admin-invitations" className="flex flex-col gap-2 rounded-[var(--radius)] border border-line bg-panel p-4">
        <h2 id="admin-invitations" className="m-0 text-xs font-semibold uppercase tracking-wide text-muted">Invitations</h2>
        <ul className="m-0 flex list-none flex-col gap-3 p-0 text-sm">
          {invitations.map((invitation) => (
            <li key={invitation.id} className="flex flex-wrap items-center gap-2">
              <span>{invitation.email}</span>
              {invitation.consumed_at ? (
                <span className="text-muted">utilisée</span>
              ) : (
                <button type="button" className="btn-danger" onClick={() => void run(() => api.admin.revoke(invitation.id))}>
                  Retirer
                </button>
              )}
            </li>
          ))}
        </ul>
        <form
          className="admin-form mt-2"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            void run(async () => {
              await api.admin.invite(email.trim());
              setEmail("");
            });
          }}
        >
          <label>
            Adresse e-mail
            <input type="text" value={email} onChange={(event) => setEmail(event.target.value)} />
          </label>
          <button type="submit">Inviter</button>
        </form>
      </section>
      <section aria-labelledby="admin-key" className="flex flex-col gap-2 rounded-[var(--radius)] border border-line bg-panel p-4">
        <h2 id="admin-key" className="m-0 text-xs font-semibold uppercase tracking-wide text-muted">Clé API</h2>
        {settings && (
          <AmountField
            key={settings.api_key_daily_budget_usd}
            label="Plafond quotidien de la clé API"
            value={settings.api_key_daily_budget_usd}
            onSave={(amount) => run(() => api.admin.updateSettings({ api_key_daily_budget_usd: amount }))}
            onInvalid={() => setError("Plafond invalide.")}
          />
        )}
      </section>
    </main>
  );
}
