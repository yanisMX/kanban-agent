import type { JSX } from "react";
import type { ColumnView } from "../domain/board";
import { statusLabel } from "../domain/labels";
import { CardTile } from "./CardTile";

export function Column(props: { column: ColumnView; highlightedId: number | null }): JSX.Element {
  const { column, highlightedId } = props;
  const headingId = `column-${column.status}`;
  return (
    <section role="region" aria-labelledby={headingId}>
      <h2 id={headingId}>
        {column.label} <span>{column.count}</span>
      </h2>
      {column.cards.map((card) => (
        <CardTile key={card.id} card={card} highlighted={card.id === highlightedId} />
      ))}
      {column.pending.length > 0 && (
        <>
          <h3>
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
