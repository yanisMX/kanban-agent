import type { JSX } from "react";
import type { ColumnView } from "../domain/board";
import { statusLabel } from "../domain/labels";
import { CardTile } from "./CardTile";

export function Column(props: { column: ColumnView; highlightedId: number | null }): JSX.Element {
  const { column, highlightedId } = props;
  const headingId = `column-${column.status}`;
  return (
    <section role="region" aria-labelledby={headingId} className="col-body flex flex-col gap-2 rounded-[var(--radius)] border border-line bg-panel p-2">
      <h2 id={headingId} className="m-0 px-1 text-xs font-semibold uppercase tracking-wide text-muted">
        {column.label} <span>{column.count}</span>
      </h2>
      {column.cards.map((card) => (
        <CardTile key={card.id} card={card} highlighted={card.id === highlightedId} />
      ))}
      {column.pending.length > 0 && (
        <>
          <h3 className="m-0 px-1 pt-2 text-xs font-semibold uppercase tracking-wide text-muted">
            {statusLabel("needs_info")} <span>{column.pending.length}</span>
          </h3>
          {column.pending.map((card) => (
            <CardTile key={card.id} card={card} highlighted={card.id === highlightedId} />
          ))}
        </>
      )}
    </section>
  );
}
