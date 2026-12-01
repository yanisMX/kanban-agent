import type { JSX } from "react";
import type { Me, Schedule } from "../api/types";
import { localTime, money } from "../domain/labels";

export function TopBar(props: { me: Me; schedule?: Schedule | null; onSignOut: () => void }): JSX.Element {
  const { schedule } = props;
  return (
    <header>
      {schedule && (
        <span>
          {money(schedule.spent_usd)} / {money(schedule.daily_budget_usd)} aujourd'hui
        </span>
      )}
      {schedule?.paused_until && <span>En pause jusqu'à {localTime(schedule.paused_until)}</span>}
      <span>{props.me.email}</span>
      <button type="button" onClick={props.onSignOut}>
        Se déconnecter
      </button>
    </header>
  );
}
