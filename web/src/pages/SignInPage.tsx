import type { JSX } from "react";

export function SignInPage(props: { message?: string }): JSX.Element {
  return (
    <main>
      <h1>Connexion</h1>
      {props.message ? <p role="alert">{props.message}</p> : null}
    </main>
  );
}
