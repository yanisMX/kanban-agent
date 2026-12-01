import type { JSX } from "react";

/** Région d'annonce polie : lue par les lecteurs d'écran, invisible à l'écran. */
export function LiveRegion(props: { message: string }): JSX.Element {
  return (
    <div aria-live="polite" role="status" className="sr-only">
      {props.message}
    </div>
  );
}
