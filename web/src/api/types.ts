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

export interface CardParams {
  task_type: string;
  subject: string | null;
  goal: string | null;
  audience: string | null;
  depth: string | null;
  output_format: string;
}

export interface Card {
  id: number;
  role: string;
  title: string;
  description: string;
  status: Status;
  failed: boolean;
  failure_reason: string | null;
  revision_count: number;
  workflow_override: string | null;
  max_budget_usd: number | null;
  params: CardParams;
  created_at: string;
  updated_at: string;
  stage: string | null;
  retouch_count: number;
  owner_id: number;
  deleted_at: string | null;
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
  invited_by: number;
  created_at: string;
  consumed_at: string | null;
}

export interface BudgetSettings {
  api_key_daily_budget_usd: number;
}

export type NewCardPayload = Record<string, unknown>;
export type CardPatch = Record<string, unknown>;
