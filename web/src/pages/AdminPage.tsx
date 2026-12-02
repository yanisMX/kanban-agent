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
    <main>
      <h1>Administration</h1>
      {error !== "" && <p role="alert">{error}</p>}
      <section aria-labelledby="admin-accounts">
        <h2 id="admin-accounts">Comptes</h2>
        <ul>
          {users.map((account) => (
            <li key={account.id}>
              <span>{account.email}</span> <span>{account.role === "admin" ? "Administrateur" : "Membre"}</span>{" "}
              <span>{account.status === "active" ? "Actif" : "Désactivé"}</span>{" "}
              <span>{money(account.spent_today_usd)}</span>
              <AmountField
                key={account.daily_budget_usd}
                label="Plafond quotidien"
                value={account.daily_budget_usd}
                onSave={(amount) => run(() => api.admin.updateUser(account.id, { daily_budget_usd: amount }))}
                onInvalid={() => setError("Plafond invalide.")}
              />
              {account.status === "active" ? (
                <button type="button" onClick={() => void run(() => api.admin.updateUser(account.id, { status: "disabled" }))}>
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
      <section aria-labelledby="admin-invitations">
        <h2 id="admin-invitations">Invitations</h2>
        <ul>
          {invitations.map((invitation) => (
            <li key={invitation.id}>
              <span>{invitation.email}</span>
              {invitation.consumed_at ? (
                <span>utilisée</span>
              ) : (
                <button type="button" onClick={() => void run(() => api.admin.revoke(invitation.id))}>
                  Retirer
                </button>
              )}
            </li>
          ))}
        </ul>
        <form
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
      <section aria-labelledby="admin-key">
        <h2 id="admin-key">Clé API</h2>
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
