import { useEffect, useState } from "react";
import type { JSX } from "react";
import { ApiError } from "../api/client";
import type { ApiClient } from "../api/client";
import type { CardDetail, Meta } from "../api/types";
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetTitle } from "../components/ui/sheet";
import { depthLabel, formatLabel, money, statusLabel, taskTypeLabel } from "../domain/labels";
import { usePolling } from "../hooks/usePolling";
import { CardActions } from "./CardActions";
import { RunsPanel } from "./RunsPanel";
import { Thread } from "./Thread";

const REFRESH_MS = 5_000;

type Detail = { state: "loading" } | { state: "missing" } | { state: "ready"; card: CardDetail };

/** Tiroir de détail : lit la carte toutes les 5 s tant qu'il est monté. */
export function CardDrawer(props: {
  api: ApiClient;
  id: number;
  fallbackTitle?: string;
  saveFile: (file: Blob, name: string) => void;
  onChanged: () => Promise<void>;
  onClose: () => void;
}): JSX.Element {
  const { api, id, onClose } = props;
  const [detail, setDetail] = useState<Detail>({ state: "loading" });
  const [meta, setMeta] = useState<Meta | null>(null);

  useEffect(() => {
    let active = true;
    api.meta().then(
      (found) => active && setMeta(found),
      () => undefined,
    );
    return () => {
      active = false;
    };
  }, [api]);

  async function tick(): Promise<void> {
    try {
      setDetail({ state: "ready", card: await api.getCard(id) });
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) setDetail({ state: "missing" });
    }
  }

  usePolling(tick, REFRESH_MS, true);

  const card = detail.state === "ready" ? detail.card : null;
  const title = detail.state === "missing" ? "Carte introuvable" : (card?.title ?? props.fallbackTitle ?? "Carte");
  const fields: [string, string | null][] = card
    ? [
        ["Type", taskTypeLabel(card.params.task_type)],
        ["Format", formatLabel(card.params.output_format)],
        ["Sujet", card.params.subject],
        ["Objectif", card.params.goal],
        ["Public", card.params.audience],
        ["Profondeur", card.params.depth === null ? null : depthLabel(card.params.depth)],
        ["Budget", card.max_budget_usd === null ? null : money(card.max_budget_usd)],
      ]
    : [];

  return (
    <Sheet open onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        aria-describedby={undefined}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          document.getElementById(`card-open-${id}`)?.focus();
        }}
      >
        <div className="drawer-head">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              {card && (
                <div className="drawer-kicker">
                  #{card.id} · {statusLabel(card.status)} · {money(card.total_cost_usd)}
                </div>
              )}
              <SheetTitle className="drawer-title">{title}</SheetTitle>
            </div>
            <SheetClose className="close-x">Fermer</SheetClose>
          </div>
          {card && (
            <>
              <SheetDescription className="desc">{card.description}</SheetDescription>
              <dl className="facts">
                {fields
                  .filter((field): field is [string, string] => field[1] !== null && field[1] !== "")
                  .map(([label, value]) => (
                    <div key={label} className="contents">
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
              </dl>
            </>
          )}
        </div>
        {card && (
          <>
            <div className="drawer-body">
              <Thread comments={card.comments} />
              <RunsPanel runs={card.runs} total={card.total_cost_usd} />
            </div>
            <div className="drawer-foot">
              <CardActions
                api={api}
                card={card}
                meta={meta}
                saveFile={props.saveFile}
                onChanged={async () => {
                  await Promise.all([tick(), props.onChanged()]);
                }}
                onDeleted={() => {
                  onClose();
                  void props.onChanged();
                }}
              />
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
