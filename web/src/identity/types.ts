export interface Identity {
  sendEmailLink(email: string, continueUrl: string): Promise<void>;
  completeEmailLink(email: string, link: string): Promise<string>;
  signInWithGoogle(): Promise<string>;
}

export class IdentityFailure extends Error {}
