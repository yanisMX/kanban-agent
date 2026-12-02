import type { JSX } from "react";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { phaseLabel } from "../domain/labels";

/** Pastille « agent au travail » : phase en cours, point animé sauf sous `reduce`. */
export function AgentWorking(props: { stage: string }): JSX.Element {
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)");
  return (
    <span className="pill tone bg-agent-soft text-agent">
      {!reduce && <span className="live" aria-hidden="true" />}
      Agent au travail — {phaseLabel(props.stage)}
    </span>
  );
}

/** Barre indéterminée sous les pastilles, sur toute la largeur de la carte ; absente sous `reduce`. */
export function AgentBar(): JSX.Element | null {
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)");
  if (reduce) return null;
  return (
    <div role="progressbar" aria-label="Agent au travail" className="agent-bar">
      <i />
    </div>
  );
}
