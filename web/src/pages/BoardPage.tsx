import { useRef, useState } from "react";
import type { JSX } from "react";
import type { ApiClient } from "../api/client";
import type { Card, Schedule } from "../api/types";
import { CardDrawer } from "../board/CardDrawer";
import { navigate, useRoute } from "../routing";
import { Board } from "../board/Board";
import { statusChanges } from "../domain/board";
import { statusLabel } from "../domain/labels";
import { LiveRegion } from "../layout/LiveRegion";
import { usePolling } from "../hooks/usePolling";

const REFRESH_MS = 5_000;

export function BoardPage(props: { api: ApiClient; onSchedule: (schedule: Schedule) => void }): JSX.Element {
  const { api, onSchedule } = props;
  const [cards, setCards] = useState<Card[] | null>(null);
  const [announcement, setAnnouncement] = useState("");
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

  usePolling(tick, REFRESH_MS, true);

  return (
    <main aria-label="Tableau">
      <LiveRegion message={announcement} />
      {cards !== null && cards.length === 0 && (
        <div>
          <p>Aucune carte pour l'instant. Créez votre première carte pour démarrer.</p>
          <button type="button">Nouvelle carte</button>
        </div>
      )}
      {cards !== null && <Board cards={cards} />}
      {route.name === "card" && (
        <CardDrawer
          key={route.id}
          api={api}
          id={route.id}
          fallbackTitle={cards?.find((c) => c.id === route.id)?.title}
          onClose={() => navigate("/")}
        />
      )}
    </main>
  );
}
