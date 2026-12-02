import * as AlertDialogPrimitive from "@radix-ui/react-alert-dialog";
import type { ComponentProps, JSX } from "react";

export const AlertDialog = AlertDialogPrimitive.Root;
export const AlertDialogTrigger = AlertDialogPrimitive.Trigger;
export const AlertDialogTitle = AlertDialogPrimitive.Title;
export const AlertDialogDescription = AlertDialogPrimitive.Description;
export const AlertDialogAction = AlertDialogPrimitive.Action;
export const AlertDialogCancel = AlertDialogPrimitive.Cancel;

/** Confirmation modale : fond, contenu, focus piégé et Échap par Radix. */
export function AlertDialogContent(props: ComponentProps<typeof AlertDialogPrimitive.Content>): JSX.Element {
  const { className, children, ...rest } = props;
  return (
    <AlertDialogPrimitive.Portal>
      <AlertDialogPrimitive.Overlay className="fixed inset-0 z-[60] bg-black/55" />
      <AlertDialogPrimitive.Content
        className={`fixed left-1/2 top-1/2 z-[61] w-[min(420px,92vw)] -translate-x-1/2 -translate-y-1/2 flex flex-col gap-3 rounded-xl border border-line-2 bg-panel p-5 text-ink ${className ?? ""}`}
        {...rest}
      >
        {children}
      </AlertDialogPrimitive.Content>
    </AlertDialogPrimitive.Portal>
  );
}
