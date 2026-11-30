import type { JSX } from "react";
import type { Me } from "../api/types";

export function TopBar(props: { me: Me; onSignOut: () => void }): JSX.Element {
  return (
    <header>
      <span>{props.me.email}</span>
      <button type="button" onClick={props.onSignOut}>
        Se déconnecter
      </button>
    </header>
  );
}
