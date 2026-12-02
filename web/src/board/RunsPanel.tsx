import type { JSX } from "react";
import type { Run } from "../api/types";
import { money } from "../domain/labels";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "../components/ui/collapsible";

/** Exécutions repliées sous le coût total. */
export function RunsPanel(props: { runs: Run[]; total: number }): JSX.Element | null {
  if (props.runs.length === 0) return null;
  return (
    <Collapsible>
      <CollapsibleTrigger className="my-2 text-sm text-muted">
        Exécutions ({props.runs.length}) — {money(props.total)}
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ul className="m-0 list-none p-0 text-xs text-muted">
          {props.runs.map((run) => (
            <li key={run.id}>
              {run.status}
              {run.cost_usd !== null && ` — ${money(run.cost_usd)}`}
            </li>
          ))}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}
