import { m } from "motion/react";
import type { JSX } from "react";
import type { Card } from "../api/types";
import { badgeOf, type Badge } from "../domain/board";
import { navigate } from "../routing";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { AgentWorking } from "./AgentWorking";
import { formatLabel, taskTypeLabel } from "../domain/labels";

const PILL: Record<Badge["kind"], string> = {
  failed: "bg-bad-soft text-bad",
  needs_info: "bg-warn-soft text-warn",
  in_review: "bg-ok-soft text-ok",
};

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
      className={`flex flex-col gap-1.5 rounded-[var(--radius)] border border-line bg-raised p-3 text-sm text-ink${highlighted ? " ring-2 ring-accent" : ""}${highlighted && !reduce ? " animate-pulse" : ""}`}
      data-highlighted={highlighted ? "true" : undefined}
      data-highlight-animated={highlighted && !reduce ? "true" : undefined}
    >
      {highlighted && <span className="text-xs font-semibold text-accent">Nouvelle</span>}
      <button
        type="button"
        id={`card-open-${card.id}`}
        onClick={() => navigate(`/cartes/${card.id}`)}
        className="border-0 bg-transparent p-0 text-left font-medium text-ink"
      >
        <span id={`card-title-${card.id}`}>{card.title}</span>
      </button>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        {badge !== null && (
          <span className={`rounded-full px-2 py-0.5 ${PILL[badge.kind]}`}>{badge.label}</span>
        )}
        <span>{formatLabel(card.params.output_format)}</span>
      </div>
      <div className="text-xs text-muted">
        <span>{taskTypeLabel(card.params.task_type)}</span>
      </div>
      {card.stage !== null && !card.failed && <AgentWorking stage={card.stage} />}
    </m.article>
  );
}
