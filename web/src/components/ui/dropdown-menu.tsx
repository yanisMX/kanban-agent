import * as DropdownMenuPrimitive from "@radix-ui/react-dropdown-menu";
import type { ComponentProps, JSX } from "react";

export const DropdownMenu = DropdownMenuPrimitive.Root;
export const DropdownMenuTrigger = DropdownMenuPrimitive.Trigger;
export const DropdownMenuLabel = DropdownMenuPrimitive.Label;
export const DropdownMenuItem = DropdownMenuPrimitive.Item;

/** Menu : navigation aux flèches, Échap et retour du focus par Radix. */
export function DropdownMenuContent(props: ComponentProps<typeof DropdownMenuPrimitive.Content>): JSX.Element {
  const { className, ...rest } = props;
  return (
    <DropdownMenuPrimitive.Portal>
      <DropdownMenuPrimitive.Content
        align="end"
        className={`z-50 min-w-[200px] rounded-[var(--radius)] border border-line-2 bg-raised p-2 text-sm text-ink shadow-[0_10px_30px_rgba(0,0,0,.5)] [&_[role=menuitem]]:cursor-pointer [&_[role=menuitem]]:rounded-md [&_[role=menuitem]]:px-1.5 [&_[role=menuitem]]:py-2 [&_[role=menuitem]]:outline-none [&_[role=menuitem][data-highlighted]]:bg-line ${className ?? ""}`}
        {...rest}
      />
    </DropdownMenuPrimitive.Portal>
  );
}
