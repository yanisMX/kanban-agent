import { useEffect, useRef } from "react";

/** Un tick tout de suite, puis toutes les `intervalMs` tant que l'onglet est visible. */
export function usePolling(tick: () => Promise<void>, intervalMs: number, enabled: boolean): void {
  const latest = useRef(tick);
  useEffect(() => {
    latest.current = tick;
  });

  useEffect(() => {
    if (!enabled) return;
    let running = false;
    let timer: ReturnType<typeof setInterval> | undefined;

    const finish = () => {
      running = false;
    };
    const run = () => {
      if (running) return;
      running = true;
      latest.current().then(finish, finish);
    };
    const stop = () => {
      if (timer !== undefined) clearInterval(timer);
      timer = undefined;
    };
    const start = () => {
      stop();
      run();
      timer = setInterval(run, intervalMs);
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") start();
      else stop();
    };

    if (document.visibilityState === "visible") start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      stop();
    };
  }, [intervalMs, enabled]);
}
