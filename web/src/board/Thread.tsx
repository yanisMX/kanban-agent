import type { JSX } from "react";
import type { Comment } from "../api/types";
import { actorLabel } from "../domain/labels";

/** Fil en conversation (maquette v5) : l'élève à droite sur fond clair, les agents à gauche avec leur rôle. */
export function Thread(props: { comments: Comment[] }): JSX.Element | null {
  if (props.comments.length === 0) return null;
  return (
    <ul aria-label="Commentaires" className="thread">
      {props.comments.map((comment) => (
        <li key={comment.id} className={`msg ${comment.author === "user" ? "me" : "bot"}`}>
          <span className="who">{actorLabel(comment.author)}</span>
          <p className="m-0">{comment.body}</p>
        </li>
      ))}
    </ul>
  );
}
