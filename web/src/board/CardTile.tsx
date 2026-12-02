import { m } from "motion/react";
import type { JSX } from "react";
import type { Card } from "../api/types";
import { badgeOf } from "../domain/board";
import { navigate } from "../routing";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { AgentWorking } from "./AgentWorking";
import { formatLabel, taskTypeLabel } from "../domain/labels";

export function CardTile(props: { card: Card; highlighted?: boolean }): JSX.Element {
  const { card } = props;
  const badge = badgeOf(card);
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)");
  const highlighted = props.highlighted === true;
  return (
    <m.article
      layout
      layoutId={`card-${card.id}`}
      aria-labelledby={`card-title-${card.id}`}
      className={`rounded-[var(--radius)] border border-line bg-panel p-3${highlighted ? " ring-2 ring-accent" : ""}${highlighted && !reduce ? " animate-pulse" : ""}`}
      data-highlighted={highlighted ? "true" : undefined}
      data-highlight-animated={highlighted && !reduce ? "true" : undefined}
    >
      {highlighted && <span>Nouvelle</span>}
      <button
        type="button"
        id={`card-open-${card.id}`}
        onClick={() => navigate(`/cartes/${card.id}`)}
        className="text-left"
      >
        <span id={`card-title-${card.id}`}>{card.title}</span>
      </button>
      <div>
        {badge !== null && <span className={badge.label.includes("Échec") ? "text-bad" : "text-accent"}>{badge.label}</span>}
        <span>{formatLabel(card.params.output_format)}</span>
      </div>
      <div>
        <span>{taskTypeLabel(card.params.task_type)}</span>
      </div>
      {card.stage !== null && !card.failed && <AgentWorking stage={card.stage} />}
    </m.article>
  );
}
