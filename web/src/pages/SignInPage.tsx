import { useEffect, useRef, useState } from "react";
import type { FormEvent, JSX } from "react";
import { ApiError } from "../api/client";
import type { ApiClient } from "../api/client";
import type { Me } from "../api/types";
import { clearPendingEmail, readPendingEmail, savePendingEmail } from "../auth/pendingEmail";
import { IdentityFailure } from "../identity/types";
import type { Identity } from "../identity/types";
import { navigate } from "../routing";

export interface SignInPageProps {
  message?: string;
  api?: ApiClient;
  identity?: Identity;
  onSignedIn?: (me: Me) => void;
}

const UNAVAILABLE = "Service d'identité indisponible, réessayez.";

function messageFor(error: unknown): string | null {
  if (error instanceof IdentityFailure) {
    if (error.message === "cancelled") return null;
    if (error.message === "invalid_link") return "Lien de connexion invalide ou expiré.";
    return UNAVAILABLE;
  }
  if (error instanceof ApiError) {
    if (error.status === 401) return "Connexion refusée";
    if (error.status === 403 && error.code === "access_denied") return "Accès sur invitation";
    if (error.status === 503) return UNAVAILABLE;
    return error.detail;
  }
  return UNAVAILABLE;
}

export function SignInPage(props: SignInPageProps): JSX.Element {
  const { api, identity, onSignedIn } = props;
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isReturn = new URLSearchParams(window.location.search).has("oobCode");
  const [needsEmail] = useState(isReturn && readPendingEmail() === null);
  const started = useRef(false);

  async function attempt(getToken: () => Promise<string>, afterOpen?: () => void): Promise<void> {
    if (!api || !identity) return;
    setBusy(true);
    setError(null);
    try {
      const me = await api.openSession(await getToken());
      afterOpen?.();
      onSignedIn?.(me);
    } catch (failure) {
      setError(messageFor(failure));
      setBusy(false);
    }
  }

  function finish(address: string): Promise<void> {
    const link = window.location.href;
    return attempt(
      () => identity?.completeEmailLink(address, link) ?? Promise.reject(new IdentityFailure("unavailable")),
      () => {
        clearPendingEmail();
        navigate("/", { replace: true });
      },
    );
  }

  useEffect(() => {
    if (!isReturn || started.current) return;
    const pending = readPendingEmail();
    if (pending === null) return;
    started.current = true;
    void Promise.resolve().then(() => finish(pending));
    // une seule tentative par chargement de la page
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function send(event: FormEvent): Promise<void> {
    event.preventDefault();
    if (!identity) return;
    setBusy(true);
    setError(null);
    try {
      await identity.sendEmailLink(email, `${window.location.origin}/connexion`);
      savePendingEmail(email);
      setSent(true);
    } catch (failure) {
      setError(messageFor(failure));
    }
    setBusy(false);
  }

  function complete(event: FormEvent): void {
    event.preventDefault();
    void finish(email);
  }

  const shown = error ?? props.message ?? null;

  return (
    <main className="mx-auto flex max-w-sm flex-col gap-4 p-6">
      <h1 className="m-0 text-lg font-semibold text-ink">Connexion</h1>
      {shown ? <p role="alert" className="m-0 text-sm text-bad">{shown}</p> : null}
      {sent ? <p role="status" className="m-0 text-sm text-ok">Lien envoyé. Ouvrez-le depuis votre messagerie.</p> : null}
      {needsEmail ? (
        <form onSubmit={complete} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-xs text-muted">
            Adresse e-mail
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <button type="submit" disabled={busy}>
            Terminer la connexion
          </button>
        </form>
      ) : (
        <>
          <form onSubmit={(e) => void send(e)} className="flex flex-col gap-3">
            <label className="flex flex-col gap-1 text-xs text-muted">
              Adresse e-mail
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <button type="submit" disabled={busy}>
              Recevoir un lien
            </button>
          </form>
          <button type="button" disabled={busy} onClick={() => void attempt(() => identity?.signInWithGoogle() ?? Promise.reject(new IdentityFailure("unavailable")))}>
            Continuer avec Google
          </button>
        </>
      )}
    </main>
  );
}
