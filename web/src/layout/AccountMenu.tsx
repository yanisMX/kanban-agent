import type { JSX } from "react";
import type { Me } from "../api/types";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "../components/ui/dropdown-menu";
import { navigate } from "../routing";

/** Menu « Compte » des écrans étroits : adresse, Tableau, Administration (admin), Se déconnecter. */
export function AccountMenu(props: { me: Me; onSignOut: () => void }): JSX.Element {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="btn-ghost text-ink">
        Compte <span aria-hidden="true">☰</span>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuLabel>{props.me.email}</DropdownMenuLabel>
        <DropdownMenuItem onSelect={() => navigate("/")}>Tableau</DropdownMenuItem>
        {props.me.role === "admin" && (
          <DropdownMenuItem onSelect={() => navigate("/administration")}>Administration</DropdownMenuItem>
        )}
        <DropdownMenuItem onSelect={props.onSignOut}>Se déconnecter</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
