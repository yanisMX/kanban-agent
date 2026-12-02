import type { JSX, MouseEvent } from "react";
import type { Me, Schedule } from "../api/types";
import { navigate, useRoute } from "../routing";
import { localTime, money } from "../domain/labels";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { AccountMenu } from "./AccountMenu";

function go(path: string) {
  return (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    navigate(path);
  };
}

/** Barre du haut de la maquette v5 : marque, onglets, budget du jour avec jauge, compte. */
export function TopBar(props: { me: Me; schedule?: Schedule | null; onSignOut: () => void }): JSX.Element {
  const { schedule } = props;
  const narrow = useMediaQuery("(max-width: 899px)");
  const route = useRoute();
  const onAdmin = route.name === "admin";
  const ratio = schedule && schedule.daily_budget_usd > 0 ? Math.min(1, schedule.spent_usd / schedule.daily_budget_usd) : 0;
  return (
    <header className="topbar px-5 max-[899px]:px-3.5">
      <span className="brand">
        <i aria-hidden="true" />
        Kanban agentique
      </span>
      {!narrow && (
        <nav className="topnav" aria-label="Sections">
          <a href="/" aria-current={onAdmin ? undefined : "page"} onClick={go("/")}>
            Tableau
          </a>
          {props.me.role === "admin" && (
            <a href="/administration" aria-current={onAdmin ? "page" : undefined} onClick={go("/administration")}>
              Administration
            </a>
          )}
        </nav>
      )}
      <span className="spacer" />
      {schedule && (
        <span className="budget">
          <span>
            {money(schedule.spent_usd)} / {money(schedule.daily_budget_usd)} <span className="hide-sm">aujourd'hui</span>
          </span>
          <span className="meter" aria-hidden="true">
            <i style={{ width: `${Math.round(ratio * 100)}%` }} />
          </span>
        </span>
      )}
      {schedule?.paused_until && <span className="budget">En pause jusqu'à {localTime(schedule.paused_until)}</span>}
      {narrow ? (
        <AccountMenu me={props.me} onSignOut={props.onSignOut} />
      ) : (
        <>
          <span className="who">{props.me.email}</span>
          <button type="button" className="btn-ghost" onClick={props.onSignOut}>
            Se déconnecter
          </button>
        </>
      )}
    </header>
  );
}
