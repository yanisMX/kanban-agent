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
        className={`min-w-48 rounded-[var(--radius)] border border-line-2 bg-raised p-1 text-sm text-ink ${className ?? ""}`}
        {...rest}
      />
    </DropdownMenuPrimitive.Portal>
  );
}
