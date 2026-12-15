import { useState } from "react";
import { CircleAlert } from "lucide-react";
import {
  reasons,
  date,
  type Config,
  type Rule,
  type Report,
  type Write,
} from "./types";
import { ReasonLabel } from "./students";
const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
const levels = ["High", "Medium", "Low"] as const;

export function SettingsPage({
  hosted,
  config,
  write,
  locked,
}: {
  hosted: boolean;
  config: Config;
  write: Write;
  locked: boolean;
}) {
  const [settings, setConfig] = useState(config);
  const edit = (changes: Partial<Config>) =>
    setConfig({ ...settings, ...changes });
  const mode = settings.automatic ? settings.trigger : "review";
  const scheduled = mode === "weekly" || mode === "threshold";
  const explanation = {
    review:
      "Each draft needs your approval. You can approve several drafts together from Draft review.",
    new: "Send new cases on any check. Drafts already waiting for review stay pending.",
    weekly:
      "On " +
      weekdays[settings.weekday] +
      "’s scheduled check, send all eligible at-risk cases. Manual checks only prepare drafts.",
    threshold:
      "On each scheduled or manual check, send cases that reach the selected level or higher. Other cases stay in review.",
  }[mode];
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (
          settings.automatic &&
          JSON.stringify(settings) !== JSON.stringify(config) &&
          !confirm(
            explanation +
              "\n\n" +
              (scheduled
                ? "Matching unedited pending drafts are included. "
                : "") +
              "Only the demo mailbox receives messages. Save these automatic delivery settings?",
          )
        )
          return;
        await write("/settings", settings);
      }}
    >
      <section className="panel block">
        <h2>Delivery & schedule</h2>
        <div className="delivery">
          <label>
            Delivery mode
            <select
              value={mode}
              onChange={(e) => {
                const next = e.target.value as typeof mode;
                if (next === "review") edit({ automatic: false });
                else
                  edit({
                    automatic: true,
                    trigger: next,
                    schedule:
                      next === "new"
                        ? settings.schedule
                        : settings.schedule || "08:00",
                  });
              }}
            >
              <option value="review">Review before sending</option>
              <option value="weekly">Send weekly</option>
              <option value="threshold">
                Send when a risk level is reached
              </option>
              <option value="new">Send new cases on every check</option>
            </select>
          </label>
          {mode === "weekly" && (
            <label>
              Send day (UTC)
              <select
                value={settings.weekday}
                onChange={(e) => edit({ weekday: Number(e.target.value) })}
              >
                {weekdays.map((day, i) => (
                  <option key={day} value={i}>
                    {day}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <p>{explanation}</p>
        {mode === "threshold" && (
          <div className="fields">
            {reasons.map((reason) => {
              const rule = settings.rules[reason];
              return (
                <label key={reason}>
                  {reason} trigger
                  <select
                    value={settings.minimums[reason]}
                    onChange={(e) =>
                      edit({
                        minimums: {
                          ...settings.minimums,
                          [reason]: e.target.value,
                        },
                      })
                    }
                  >
                    <option value="Off">Review only</option>
                    {levels.map((level) => {
                      const value =
                        level === "High"
                          ? rule.high
                          : level === "Medium"
                            ? rule.medium
                            : rule.limit;
                      const condition =
                        reason === "Behaviour"
                          ? value + "+ incidents"
                          : "below " +
                            value +
                            (reason === "Attendance" ? "%" : "");
                      return (
                        <option key={level} value={level}>
                          {level} · {condition}
                        </option>
                      );
                    })}
                  </select>
                </label>
              );
            })}
          </div>
        )}
        {scheduled && (
          <p className="delivery-note">
            Includes matching unedited drafts. Saved edits still require
            approval. The repeat window applies to sent and rejected emails,
            even on the scheduled day.
          </p>
        )}
        <div className="fields">
          <label>
            Repeat window (days)
            <input
              type="number"
              min={1}
              max={365}
              required
              value={settings.days}
              onChange={(e) => edit({ days: +e.target.value })}
            />
          </label>
          {hosted ? (
            <label>
              Daily check (Vercel)
              <select
                value={settings.schedule}
                onChange={(e) => edit({ schedule: e.target.value })}
              >
                {!scheduled && <option value="">Off</option>}
                <option value="08:00">08:00 UTC daily</option>
              </select>
            </label>
          ) : (
            <label>
              Daily check {scheduled ? "(UTC)" : "(UTC, blank for off)"}
              <input
                type="time"
                required={scheduled}
                value={settings.schedule}
                onChange={(e) => edit({ schedule: e.target.value })}
              />
            </label>
          )}
          <label>
            Report mailbox
            <input
              type="email"
              required
              value={settings.reviewer}
              onChange={(e) => edit({ reviewer: e.target.value })}
            />
          </label>
        </div>
        <p>
          Use @example.test accounts. Each matching reason gets a separate
          email. Changes to rules and accounts apply on the next check.
        </p>
      </section>
      {reasons.map((reason) => {
        const r = settings.rules[reason],
          beh = reason === "Behaviour";
        const patch = (changes: Partial<Rule>) =>
          edit({
            rules: { ...settings.rules, [reason]: { ...r, ...changes } },
          });
        return (
          <section key={reason} className="panel block">
            <h2>
              <ReasonLabel reason={reason} />
            </h2>
            <p>
              {beh
                ? "Use whole numbers of documented conduct incidents."
                : "Values at the minimum are safe. " +
                  (reason === "CGPA"
                    ? "Scale 0–4."
                    : "Use percentages from 0 to 100.")}{" "}
              The highest matching risk level wins.
            </p>
            <div className="fields">
              {(["limit", "medium", "high"] as const).map((k) => (
                <label key={k}>
                  {k === "limit" ? "Low" : k === "medium" ? "Medium" : "High"}{" "}
                  {beh ? "at or above" : "below"}
                  <input
                    type="number"
                    min={0}
                    step={beh ? 1 : "any"}
                    required
                    value={r[k]}
                    onChange={(e) => patch({ [k]: +e.target.value })}
                  />
                </label>
              ))}
            </div>
            <label>
              Portal account & sender
              <input
                required
                type="email"
                value={r.sender}
                onChange={(e) => patch({ sender: e.target.value })}
              />
            </label>
            <label>
              Next-step template
              <textarea
                required
                minLength={10}
                maxLength={500}
                value={r.template}
                onChange={(e) => patch({ template: e.target.value })}
              />
            </label>
          </section>
        );
      })}
      <section className="panel block">
        <h2>Drafting & demo tests</h2>
        {hosted ? (
          <p>
            Vercel uses approved email templates. Local Ollama is available in
            the desktop setup.
          </p>
        ) : (
          <>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={settings.ollama}
                onChange={(e) => edit({ ollama: e.target.checked })}
              />
              Compose emails with local Ollama using approved wording
            </label>
            <p>
              Only the reason goes to Ollama. Figures and next steps come from
              the record and template. Model errors require review.
            </p>
            <label>
              Installed Ollama model
              <input
                required
                value={settings.model}
                onChange={(e) => edit({ model: e.target.value })}
              />
            </label>
          </>
        )}
        <label>
          Simulate on each check
          <select
            value={settings.simulate}
            onChange={(e) => edit({ simulate: e.target.value })}
          >
            {["None", "Login failure", "Read failure", "Missing value"].map(
              (v) => (
                <option key={v}>{v}</option>
              ),
            )}
          </select>
        </label>
      </section>
      <button className="primary" disabled={locked}>
        Save settings
      </button>
    </form>
  );
}

export function Reports({ reports }: { reports: Report[] }) {
  return (
    <>
      {reports.map((r) => (
        <section className="panel block" key={r.job}>
          <div className="line">
            <h2>
              {r.source} · #{r.job}
            </h2>
            {date(r.finished)}
          </div>
          <p>
            To {r.recipient} · Local report updated {date(r.updated)}
          </p>
          <div className="counts">
            {Object.entries({
              Students: r.students,
              Cases: r.matches,
              Pending: r.pending,
              Sent: r.sent,
              Skipped: r.skipped,
              Failed: r.failed,
            }).map(([label, n]) => (
              <div key={label}>
                {label}
                <b>{n}</b>
              </div>
            ))}
          </div>
          {r.problems.map((p) => (
            <p key={p} className="warn">
              <CircleAlert size={17} />
              {p}
            </p>
          ))}
        </section>
      ))}
    </>
  );
}
