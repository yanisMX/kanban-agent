import { useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { ApiClient } from "../api/client";
import type { Card, Schedule } from "../api/types";
import { CardForm } from "../board/CardForm";
import { CardDrawer } from "../board/CardDrawer";
import { navigate, useRoute } from "../routing";
import { Board } from "../board/Board";
import { statusChanges } from "../domain/board";
import { statusLabel } from "../domain/labels";
import { LiveRegion } from "../layout/LiveRegion";
import { usePolling } from "../hooks/usePolling";

const REFRESH_MS = 5_000;
const HIGHLIGHT_MS = 4_000;

export function BoardPage(props: {
  api: ApiClient;
  onSchedule: (schedule: Schedule) => void;
  saveFile: (file: Blob, name: string) => void;
}): JSX.Element {
  const { api, onSchedule } = props;
  const [cards, setCards] = useState<Card[] | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [creating, setCreating] = useState(false);
  const [highlightedId, setHighlightedId] = useState<number | null>(null);
  const route = useRoute();
  const previous = useRef<Card[] | null>(null);

  async function tick(): Promise<void> {
    const [list, schedule] = await Promise.allSettled([api.listCards(), api.schedule()]);
    if (list.status === "fulfilled") {
      const changes = previous.current === null ? [] : statusChanges(previous.current, list.value);
      setAnnouncement(changes.map((c) => `« ${c.card.title} » est passée dans « ${statusLabel(c.to)} ».`).join(" "));
      previous.current = list.value;
      setCards(list.value);
    }
    if (schedule.status === "fulfilled") onSchedule(schedule.value);
  }

  useEffect(() => {
    if (highlightedId === null) return undefined;
    const timer = setTimeout(() => setHighlightedId(null), HIGHLIGHT_MS);
    return () => clearTimeout(timer);
  }, [highlightedId]);

  usePolling(tick, REFRESH_MS, true);

  return (
    <main aria-label="Tableau" className="page">
      <LiveRegion message={announcement} />
      <div className="page-head">
        <h1>Mon tableau</h1>
        <span className="spacer" />
        {cards !== null && (
          <button type="button" className="btn-primary" onClick={() => setCreating(true)}>
            Nouvelle carte
          </button>
        )}
      </div>
      {cards !== null && cards.length === 0 && (
        <p className="mb-4 text-sm text-muted">Aucune carte pour l'instant. Créez votre première carte pour démarrer.</p>
      )}
      {cards !== null && <Board cards={cards} highlightedId={highlightedId} />}
      {creating && (
        <CardForm
          api={api}
          onClose={() => setCreating(false)}
          onCreated={(created) => {
            previous.current = [...(previous.current ?? []), created];
            setCards((current) => [...(current ?? []), created]);
            setAnnouncement(`« ${created.title} » a été créée dans « ${statusLabel(created.status)} ».`);
            setHighlightedId(created.id);
            setCreating(false);
          }}
        />
      )}
      {route.name === "card" && (
        <CardDrawer
          key={route.id}
          api={api}
          id={route.id}
          fallbackTitle={cards?.find((c) => c.id === route.id)?.title}
          saveFile={props.saveFile}
          onChanged={tick}
          onClose={() => navigate("/")}
        />
      )}
    </main>
  );
}
