import { LazyMotion, MotionConfig, domMax } from "motion/react";
import { setNonce } from "get-nonce";
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import type { JSX } from "react";
import { createApiClient } from "./api/client";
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
  const route = useRoute();
  const [nonce] = useState(() => {
    const value = document.querySelector<HTMLMetaElement>('meta[name="csp-nonce"]')?.content;
    if (value) setNonce(value);
    return value;
  });
  const { fetch: fetchFn } = props;

  const api = useMemo(
    () =>
      createApiClient(fetchFn, () =>
        setSession((current) =>
          current.state === "in" ? { state: "out", message: "Session expirée. Reconnectez-vous." } : current,
        ),
      ),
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
    try {
      await api.closeSession();
    } catch {
      // un 401 a déjà ramené à la connexion ; toute autre erreur ferme aussi la vue
    }
    setSession((current) => (current.state === "in" ? { state: "out" } : current));
  }

  if (session.state === "loading") return <div role="status">Chargement…</div>;
  if (session.state === "out") return <SignInPage
        message={session.message}
        api={api}
        identity={props.identity}
        onSignedIn={(me) => setSession({ state: "in", me })}
      />;
  return (
    <LazyMotion features={domMax}>
    <MotionConfig reducedMotion="user" nonce={nonce}>
      <TopBar me={session.me} schedule={schedule} onSignOut={() => void signOut()} />
      {route.name === "board" || route.name === "card" || route.name === "signin" ? <BoardPage api={api} onSchedule={setSchedule} saveFile={props.saveFile} /> : route.name === "admin" && session.me.role === "admin" ? <Suspense fallback={<div role="status">Chargement…</div>}><AdminPage api={api} /></Suspense> : <NotFoundPage />}
    </MotionConfig>
    </LazyMotion>
  );
}
