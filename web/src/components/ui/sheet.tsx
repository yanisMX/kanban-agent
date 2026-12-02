import * as Dialog from "@radix-ui/react-dialog";
import type { ComponentProps, JSX } from "react";

export const Sheet = Dialog.Root;
export const SheetClose = Dialog.Close;
export const SheetTitle = Dialog.Title;
export const SheetDescription = Dialog.Description;

/** Tiroir à droite : fond, contenu, focus piégé et Échap par Radix. */
export function SheetContent(props: ComponentProps<typeof Dialog.Content>): JSX.Element {
  const { className, children, ...rest } = props;
  return (
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 bg-black/60" />
      <Dialog.Content
        className={`drawer-panel fixed inset-y-0 right-0 w-full max-w-md overflow-y-auto border-l border-line bg-panel text-ink p-4 ${className ?? ""}`}
        {...rest}
      >
        {children}
      </Dialog.Content>
    </Dialog.Portal>
  );
}
