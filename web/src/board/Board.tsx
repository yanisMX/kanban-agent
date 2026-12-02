import type { JSX } from "react";
import type { Card } from "../api/types";
import { toColumns } from "../domain/board";
import { Column } from "./Column";

export function Board(props: { cards: Card[]; highlightedId?: number | null }): JSX.Element {
  return (
    <div className="cols">
      {toColumns(props.cards).map((column) => (
        <Column key={column.status} column={column} highlightedId={props.highlightedId ?? null} />
      ))}
    </div>
  );
}
