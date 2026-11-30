import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { IdentityFailure } from "./identity/types";
import type { Identity } from "./identity/types";

// Adaptateur Firebase : ticket 03. En attendant, l'identité est indisponible.
const unavailable = async (): Promise<never> => {
  throw new IdentityFailure("unavailable");
};
const identity: Identity = { sendEmailLink: unavailable, completeEmailLink: unavailable, signInWithGoogle: unavailable };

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
