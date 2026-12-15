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
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (
          settings.automatic &&
          !config.automatic &&
          !confirm(
            "Automatically send new drafts to the demo mailbox on future checks? Existing drafts still need review.",
          )
        )
          return;
        await write("/settings", settings);
      }}
    >
      <section className="panel block">
        <h2>Delivery & schedule</h2>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={settings.automatic}
            onChange={(e) => edit({ automatic: e.target.checked })}
          />
          Automatically send new drafts to the demo mailbox
        </label>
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
                <option value="">Off</option>
                <option value="08:00">08:00 UTC daily</option>
              </select>
            </label>
          ) : (
            <label>
              Daily check (UTC, blank for off)
              <input
                type="time"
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
