import { m } from "motion/react";
import type { JSX } from "react";
import type { Card } from "../api/types";
import { badgeOf, type Badge } from "../domain/board";
import { navigate } from "../routing";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { AgentBar, AgentWorking } from "./AgentWorking";
import { ago, formatLabel, taskTypeLabel } from "../domain/labels";

const PILL: Record<Badge["kind"], string> = {
  failed: "bg-bad-soft text-bad",
  needs_info: "bg-warn-soft text-warn",
  in_review: "bg-ok-soft text-ok",
};

/** Carte du tableau, comme `.kcard` de la maquette v5 : titre, pastilles, type et âge. */
export function CardTile(props: { card: Card; highlighted?: boolean }): JSX.Element {
  const { card } = props;
  const badge = badgeOf(card);
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)");
  const highlighted = props.highlighted === true;
  const working = card.stage !== null && !card.failed;
  return (
    <m.article
      layout
      layoutId={`card-${card.id}`}
      aria-labelledby={`card-title-${card.id}`}
      className={`kcard text-sm text-ink${card.failed ? " failed" : ""}${highlighted ? " ring-2 ring-accent" : ""}${highlighted && !reduce ? " animate-pulse" : ""}`}
      data-highlighted={highlighted ? "true" : undefined}
      data-highlight-animated={highlighted && !reduce ? "true" : undefined}
    >
      {highlighted && <span className="mb-1 block text-xs font-semibold text-accent">Nouvelle</span>}
      <button
        type="button"
        id={`card-open-${card.id}`}
        onClick={() => navigate(`/cartes/${card.id}`)}
        className="t block w-full rounded-none border-0 bg-transparent p-0 text-left text-ink after:absolute after:inset-0 after:content-['']"
      >
        <span id={`card-title-${card.id}`}>{card.title}</span>
      </button>
      <div className="row">
        {working && card.stage !== null && <AgentWorking stage={card.stage} />}
        {badge !== null && <span className={`pill tone ${PILL[badge.kind]}`}>{badge.label}</span>}
        <span className="pill">{formatLabel(card.params.output_format)}</span>
      </div>
      {working && <AgentBar />}
      <div className="meta">
        <span>{taskTypeLabel(card.params.task_type)}</span>
        <span>{ago(card.updated_at)}</span>
      </div>
    </m.article>
  );
}
