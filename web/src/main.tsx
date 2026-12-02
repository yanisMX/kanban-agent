import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import "./styles/index.css";
import type { Identity } from "./identity/types";

// Firebase se charge à la première connexion seulement (budget du paquet principal).
let firebase: Promise<Identity> | undefined;
function loaded(): Promise<Identity> {
  firebase ??= import("./identity/firebase").then((m) => m.createFirebaseIdentity(window.fetch.bind(window)));
  return firebase;
}
const identity: Identity = {
  sendEmailLink: async (email, url) => (await loaded()).sendEmailLink(email, url),
  completeEmailLink: async (email, link) => (await loaded()).completeEmailLink(email, link),
  signInWithGoogle: async () => (await loaded()).signInWithGoogle(),
};

function saveFile(file: Blob, name: string): void {
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <App fetch={window.fetch.bind(window)} identity={identity} saveFile={saveFile} />
    </StrictMode>,
  );
}
