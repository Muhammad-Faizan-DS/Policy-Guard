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
export type Student = {
  sid: string;
  name: string;
  email: string;
  Attendance: number;
  CGPA: number;
  Behaviour: number;
};
export type Course = {
  sample: boolean;
  id: number;
  code: string;
  name: string;
  members: string[];
  revision: number;
};
export type Report = {
  reasons: Record<Reason, number>;
  levels: Record<"High" | "Medium" | "Low", number>;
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
  courses: Course[];
  students: Student[];
};
export type Payload =
  | Omit<Course, "id" | "sample">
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
