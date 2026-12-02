import { LazyMotion, MotionConfig, domMax } from "motion/react";
import { setNonce } from "get-nonce";
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import type { JSX } from "react";
import { ApiError, createApiClient } from "./api/client";
import type { Me, Schedule } from "./api/types";
import type { Identity } from "./identity/types";
import { TopBar } from "./layout/TopBar";
import { BoardPage } from "./pages/BoardPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { SignInPage } from "./pages/SignInPage";
import { useRoute } from "./routing";

const AdminPage = lazy(() => import("./pages/AdminPage").then((module) => ({ default: module.AdminPage })));

export interface AppProps {
  fetch: typeof fetch;
  identity: Identity;
  saveFile: (file: Blob, name: string) => void;
}

type Session = { state: "loading" } | { state: "out"; message?: string } | { state: "in"; me: Me };

export function App(props: AppProps): JSX.Element {
  const [session, setSession] = useState<Session>({ state: "loading" });
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const route = useRoute();
  const [nonce] = useState(() => {
    const value = document.querySelector<HTMLMetaElement>('meta[name="csp-nonce"]')?.content;
    if (value) setNonce(value);
    return value;
  });
  const { fetch: fetchFn } = props;

  const api = useMemo(
    () =>
      createApiClient(fetchFn, () => {
        // L'échec de déconnexion concerne la session qui vient de finir, pas la suivante.
        setSignOutError(null);
        setSession((current) =>
          current.state === "in" ? { state: "out", message: "Session expirée. Reconnectez-vous." } : current,
        );
      }),
    [fetchFn],
  );

  useEffect(() => {
    let active = true;
    api.me().then(
      (me) => {
        if (!active) return;
        setSession({ state: "in", me });
      },
      () => {
        if (active) setSession({ state: "out" });
      },
    );
    return () => {
      active = false;
    };
  }, [api]);

  async function signOut(): Promise<void> {
    setSignOutError(null);
    try {
      await api.closeSession();
    } catch (failure) {
      // Un 401 a déjà ramené à la connexion. Toute autre erreur laisse le cookie valide :
      // rester connecté et le dire, pour qu'on ne se croie pas déconnecté sur un appareil partagé.
      if (!(failure instanceof ApiError && failure.status === 401)) {
        setSignOutError("Déconnexion impossible : la session reste ouverte. Réessayez.");
        return;
      }
    }
    setSession((current) => (current.state === "in" ? { state: "out" } : current));
  }

  if (session.state === "loading") return <div role="status">Chargement…</div>;
  if (session.state === "out") return <SignInPage
        message={session.message}
        api={api}
        identity={props.identity}
        onSignedIn={(me) => {
          setSignOutError(null);
          setSession({ state: "in", me });
        }}
      />;
  return (
    <LazyMotion features={domMax}>
    <MotionConfig reducedMotion="user" nonce={nonce}>
      <TopBar me={session.me} schedule={schedule} onSignOut={() => void signOut()} />
      {signOutError !== null && (
        <p role="alert" className="mx-5 mb-0 mt-3 rounded-[var(--radius)] border border-bad/60 bg-bad-soft px-3 py-2 text-sm text-bad">
          {signOutError}
        </p>
      )}
      {route.name === "board" || route.name === "card" || route.name === "signin" ? <BoardPage api={api} onSchedule={setSchedule} saveFile={props.saveFile} /> : route.name === "admin" && session.me.role === "admin" ? <Suspense fallback={<div role="status">Chargement…</div>}><AdminPage api={api} /></Suspense> : <NotFoundPage />}
    </MotionConfig>
    </LazyMotion>
  );
}
