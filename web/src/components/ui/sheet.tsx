import * as Dialog from "@radix-ui/react-dialog";
import type { ComponentProps, JSX } from "react";

export const Sheet = Dialog.Root;
export const SheetClose = Dialog.Close;
export const SheetTitle = Dialog.Title;
export const SheetDescription = Dialog.Description;

/** Tiroir à droite de la maquette v5 (560 px, au-dessus de la barre du haut) : focus piégé et Échap par Radix. */
export function SheetContent(props: ComponentProps<typeof Dialog.Content>): JSX.Element {
  const { className, children, ...rest } = props;
  return (
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 z-40 bg-black/45" />
      <Dialog.Content
        className={`drawer-panel fixed inset-y-0 right-0 z-50 flex w-[min(560px,100vw)] flex-col border-l border-line bg-panel text-ink ${className ?? ""}`}
        {...rest}
      >
        {children}
      </Dialog.Content>
    </Dialog.Portal>
  );
}
