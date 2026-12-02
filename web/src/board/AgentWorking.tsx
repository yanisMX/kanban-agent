import type { JSX } from "react";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { phaseLabel } from "../domain/labels";

/** Indicateur « agent au travail » : pastille de phase, et barre indéterminée sauf sous `reduce`. */
export function AgentWorking(props: { stage: string }): JSX.Element {
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)");
  return (
    <>
      <span className="pill tone bg-agent-soft text-agent">
        {!reduce && <span className="live" aria-hidden="true" />}
        Agent au travail — {phaseLabel(props.stage)}
      </span>
      {!reduce && (
        <div role="progressbar" aria-label="Agent au travail" className="agent-bar">
          <i />
        </div>
      )}
    </>
  );
}
