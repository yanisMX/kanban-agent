import type { JSX } from "react";
import type { ColumnView } from "../domain/board";
import { statusLabel } from "../domain/labels";
import { CardTile } from "./CardTile";

/** Une colonne de la maquette v5 : en-tête au-dessus du panneau, compteur à droite. */
export function Column(props: { column: ColumnView; highlightedId: number | null }): JSX.Element {
  const { column, highlightedId } = props;
  const headingId = `column-${column.status}`;
  return (
    <section role="region" aria-labelledby={headingId} className="col">
      <h2 id={headingId} className="col-head">
        {column.label} <span>{column.count}</span>
      </h2>
      <div className="col-body">
        {column.cards.map((card) => (
          <CardTile key={card.id} card={card} highlighted={card.id === highlightedId} />
        ))}
        {column.count === 0 && <div className="empty">Vide</div>}
        {column.pending.length > 0 && (
          <>
            <h3 className="subhead">
              {statusLabel("needs_info")} <span>{column.pending.length}</span>
            </h3>
            {column.pending.map((card) => (
              <CardTile key={card.id} card={card} highlighted={card.id === highlightedId} />
            ))}
          </>
        )}
      </div>
    </section>
  );
}
