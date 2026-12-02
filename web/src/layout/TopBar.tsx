import type { JSX } from "react";
import type { Me, Schedule } from "../api/types";
import { navigate } from "../routing";
import { localTime, money } from "../domain/labels";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { AccountMenu } from "./AccountMenu";

export function TopBar(props: { me: Me; schedule?: Schedule | null; onSignOut: () => void }): JSX.Element {
  const { schedule } = props;
  const narrow = useMediaQuery("(max-width: 899px)");
  return (
    <header className="px-5 py-2 max-[899px]:px-3.5">
      {schedule && (
        <span>
          {money(schedule.spent_usd)} / {money(schedule.daily_budget_usd)} aujourd'hui
        </span>
      )}
      {schedule?.paused_until && <span>En pause jusqu'à {localTime(schedule.paused_until)}</span>}
      {narrow ? (
        <AccountMenu me={props.me} onSignOut={props.onSignOut} />
      ) : (
        <>
          {props.me.role === "admin" && (
            <a
              href="/administration"
              onClick={(event) => {
                event.preventDefault();
                navigate("/administration");
              }}
            >
              Administration
            </a>
          )}
          <span>{props.me.email}</span>
          <button type="button" className="btn-ghost" onClick={props.onSignOut}>
            Se déconnecter
          </button>
        </>
      )}
    </header>
  );
}
