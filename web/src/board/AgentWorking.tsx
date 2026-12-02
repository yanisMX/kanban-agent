import type { JSX } from "react";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { phaseLabel } from "../domain/labels";

/** Indicateur « agent au travail » : texte de phase, et barre indéterminée sauf sous `reduce`. */
export function AgentWorking(props: { stage: string }): JSX.Element {
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)");
  return (
    <div className="agent-working text-agent">
      <span>Agent au travail — {phaseLabel(props.stage)}</span>
      {!reduce && <div role="progressbar" aria-label="Agent au travail" className="agent-bar h-1 bg-agent" />}
    </div>
  );
}
