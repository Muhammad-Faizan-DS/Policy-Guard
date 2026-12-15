export const reasons = ["Attendance", "CGPA", "Behaviour"] as const;
export type Reason = (typeof reasons)[number];
export type Rule = {
  limit: number;
  medium: number;
  high: number;
  sender: string;
  template: string;
};
export type Config = {
  days: number;
  reviewer: string;
  schedule: string;
  automatic: boolean;
  trigger: "new" | "weekly" | "threshold";
  weekday: number;
  minimums: Record<Reason, "High" | "Medium" | "Low" | "Off">;
  simulate: string;
  ollama: boolean;
  model: string;
  rules: Record<Reason, Rule>;
};
export type Row = {
  id: number;
  job: number;
  sid: string;
  name: string;
  email: string;
  reason: Reason;
  level: string;
  body: string;
  status: string;
  figure: string;
  sender: string;
  updated: number;
};
export type Report = {
  job: number;
  updated: number;
  finished: number;
  recipient: string;
  students: number;
  matches: number;
  pending: number;
  sent: number;
  skipped: number;
  failed: number;
  source: string;
  problems: string[];
};
export type State = {
  hosted: boolean;
  busy: boolean;
  settings: Config;
  rows: Row[];
  history: Row[];
  reports: Report[];
};
export type Payload =
  | Config
  | { action: string; body: string; original: string }
  | { drafts: { id: number; original: string }[] };
export type Write = (url: string, body?: Payload) => Promise<boolean>;
export function date(time: number) {
  const d = new Date(time * 1000);
  return (
    (d.toDateString() === new Date().toDateString()
      ? "Today"
      : d.toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
          year: "numeric",
        })) +
    ", " +
    d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })
  );
}
