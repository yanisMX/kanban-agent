import type { JSX } from "react";
import type { Run } from "../api/types";
import { money } from "../domain/labels";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "../components/ui/collapsible";

/** Exécutions repliées sous le coût total, sous un pointillé (maquette v5). */
export function RunsPanel(props: { runs: Run[]; total: number }): JSX.Element | null {
  if (props.runs.length === 0) return null;
  return (
    <Collapsible className="runs">
      <CollapsibleTrigger>
        Exécutions ({props.runs.length}) — {money(props.total)}
      </CollapsibleTrigger>
      <CollapsibleContent>
        <table className="mt-2 w-full border-collapse text-[13px]">
          <thead>
            <tr className="text-left text-[11px] uppercase tracking-wider text-faint">
              <th className="border-b border-line px-2 py-1.5 font-medium">Issue</th>
              <th className="border-b border-line px-2 py-1.5 font-medium">Coût</th>
            </tr>
          </thead>
          <tbody>
            {props.runs.map((run) => (
              <tr key={run.id}>
                <td className="border-b border-line px-2 py-1.5">{run.status}</td>
                <td className="border-b border-line px-2 py-1.5">{run.cost_usd === null ? "—" : money(run.cost_usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CollapsibleContent>
    </Collapsible>
  );
}
