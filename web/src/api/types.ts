export type Role = "admin" | "member";
export type Status = "todo" | "needs_info" | "in_progress" | "in_review" | "done";

export interface Me {
  email: string;
  role: Role;
}

export interface Meta {
  roles: string[];
  statuses: Status[];
  task_types: string[];
  depths: string[];
  output_formats: string[];
  transitions: Record<string, string[]>;
  acknowledge: string[];
  limits: Record<string, number>;
}

export interface Card {
  id: number;
  title: string;
  description: string;
  status: Status;
}

export interface Comment {
  id: number;
  card_id: number;
  author: string;
  body: string;
  created_at: string;
}

export interface Run {
  id: number;
  card_id: number;
  status: string;
  cost_usd: number | null;
}

export type CardDetail = Card & { comments: Comment[]; runs: Run[]; total_cost_usd: number };

export interface Schedule {
  spent_usd: number;
  daily_budget_usd: number;
  source: string;
  paused_until: string | null;
}

export interface AccountView {
  id: number;
  email: string;
  role: Role;
  status: string;
  daily_budget_usd: number;
  spent_today_usd: number;
}

export interface Invitation {
  id: number;
  email: string;
}

export interface BudgetSettings {
  api_key_daily_budget_usd: number;
}

export type NewCardPayload = Record<string, unknown>;
export type CardPatch = Record<string, unknown>;
