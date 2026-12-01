import { m } from "motion/react";
import type { JSX } from "react";
import type { Card } from "../api/types";
import { badgeOf } from "../domain/board";
import { navigate } from "../routing";
import { AgentWorking } from "./AgentWorking";
import { formatLabel, taskTypeLabel } from "../domain/labels";

export function CardTile(props: { card: Card }): JSX.Element {
  const { card } = props;
  const badge = badgeOf(card);
  return (
    <m.article layout layoutId={`card-${card.id}`} aria-labelledby={`card-title-${card.id}`} className="rounded-lg border p-3">
      <button
        type="button"
        id={`card-open-${card.id}`}
        onClick={() => navigate(`/cartes/${card.id}`)}
        className="text-left"
      >
        <span id={`card-title-${card.id}`}>{card.title}</span>
      </button>
      <div>
        {badge !== null && <span>{badge.label}</span>}
        <span>{formatLabel(card.params.output_format)}</span>
      </div>
      <div>
        <span>{taskTypeLabel(card.params.task_type)}</span>
      </div>
      {card.stage !== null && !card.failed && <AgentWorking stage={card.stage} />}
    </m.article>
  );
}
