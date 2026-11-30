import type { JSX } from "react";
import type { Identity } from "./identity/types";

export interface AppProps {
  fetch: typeof fetch;
  identity: Identity;
  saveFile: (file: Blob, name: string) => void;
}

// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function App(_props?: Partial<AppProps>): JSX.Element {
  throw new Error("not implemented");
}
