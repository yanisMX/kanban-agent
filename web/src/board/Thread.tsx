import type { JSX } from "react";
import type { Comment } from "../api/types";
import { actorLabel } from "../domain/labels";

/** Fil des commentaires : l'élève à droite, les agents à gauche, avec leur rôle. */
export function Thread(props: { comments: Comment[] }): JSX.Element | null {
  if (props.comments.length === 0) return null;
  return (
    <ul aria-label="Commentaires" className="flex flex-col gap-2">
      {props.comments.map((comment) => (
        <li key={comment.id} className={comment.author === "user" ? "self-end text-right" : "self-start"}>
          <span className="text-xs">{actorLabel(comment.author)}</span>
          <p>{comment.body}</p>
        </li>
      ))}
    </ul>
  );
}
