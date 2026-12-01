import { useState } from "react";
import type { JSX } from "react";
import type { ApiClient } from "../api/client";
import type { Card, Schedule } from "../api/types";
import { Board } from "../board/Board";
import { usePolling } from "../hooks/usePolling";

const REFRESH_MS = 5_000;

export function BoardPage(props: { api: ApiClient; onSchedule: (schedule: Schedule) => void }): JSX.Element {
  const { api, onSchedule } = props;
  const [cards, setCards] = useState<Card[] | null>(null);

  async function tick(): Promise<void> {
    const [list, schedule] = await Promise.allSettled([api.listCards(), api.schedule()]);
    if (list.status === "fulfilled") setCards(list.value);
    if (schedule.status === "fulfilled") onSchedule(schedule.value);
  }

  usePolling(tick, REFRESH_MS, true);

  return (
    <main aria-label="Tableau">
      {cards !== null && cards.length === 0 && (
        <div>
          <p>Aucune carte pour l'instant. Créez votre première carte pour démarrer.</p>
          <button type="button">Nouvelle carte</button>
        </div>
      )}
      {cards !== null && <Board cards={cards} />}
    </main>
  );
}
