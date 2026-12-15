import { useState } from "react";
import { CircleAlert, Download, CheckCircle2, Clock3 } from "lucide-react";
import { date, reasons, type Report } from "./types";
import { ReasonLabel } from "./students";

const colors = ["#4988e0", "#8764e5", "#ee914b"];
const levels = ["High", "Medium", "Low"] as const;
const levelColors = ["#ed6271", "#f5b23d", "#22b28c"];

function DownloadReport({ report: r }: { report: Report }) {
  return (
    <a className="primary download" href={`/api/reports/${r.job}.pdf`} download>
      <Download size={17} />
      Download PDF
    </a>
  );
}

export function Reports({ reports }: { reports: Report[] }) {
  const [selected, select] = useState<number>();
  const r = reports.find((item) => item.job === selected) ?? reports[0];
  if (!r)
    return (
      <div className="panel empty">
        Your first report will appear when the check finishes.
      </div>
    );
  const total = r.matches;
  let offset = 0;
  const segments = levels.map((level, i) => {
    const start = offset;
    offset += (100 * r.levels[level]) / (total || 1);
    return levelColors[i] + " " + start + "% " + offset + "%";
  });
  const stats = {
    "At-risk students": r.students,
    "Risk cases": total,
    "Emails sent": r.sent,
    Pending: r.pending,
    Skipped: r.skipped,
    "Failed checks": r.failed,
  };
  return (
    <div className="reports">
      <section className="panel block">
        <div className="report-toolbar">
          <label>
            <span>Class check</span>
            <select
              aria-label="Class check"
              value={r.job}
              onChange={(e) => select(Number(e.target.value))}
            >
              {reports.map((report, i) => (
                <option value={report.job} key={report.job}>
                  #{report.job} · {report.source} · {date(report.finished)}
                  {i === 0 ? " (latest)" : ""}
                </option>
              ))}
            </select>
          </label>
          <DownloadReport report={r} />
        </div>
        <div className="counts">
          {Object.entries(stats).map(([label, n]) => (
            <div key={label}>
              {label}
              <b>{n}</b>
            </div>
          ))}
        </div>
        <p className="report-meta">
          <Clock3 size={14} />
          Updated {date(r.updated)} · {r.recipient}
        </p>
        {r.problems.map((issue, i) => (
          <p className="warn" key={i}>
            <CircleAlert size={16} />
            {issue}
          </p>
        ))}
      </section>
      {total > 0 ? (
        <div className="chart-grid">
          <section className="panel block">
            <h2>Cases by reason</h2>
            <div className="reason-bars">
              {reasons.map((reason, i) => (
                <div key={reason}>
                  <div className="line">
                    <ReasonLabel reason={reason} />
                    <b>{r.reasons[reason]}</b>
                  </div>
                  <div className="track">
                    <div
                      style={{
                        width: (100 * r.reasons[reason]) / total + "%",
                        background: colors[i],
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </section>
          <section className="panel block">
            <h2>Cases by risk level</h2>
            <div className="distribution">
              <div
                className="donut"
                aria-hidden="true"
                style={{
                  background: "conic-gradient(" + segments.join(",") + ")",
                }}
              >
                <div>
                  <b>{total}</b>Cases
                </div>
              </div>
              <div className="legend">
                {levels.map((level, i) => (
                  <div className="line" key={level}>
                    <span>
                      <i style={{ background: levelColors[i] }} />
                      {level}
                    </span>
                    <b>{r.levels[level]}</b>
                  </div>
                ))}
              </div>
            </div>
          </section>
        </div>
      ) : (
        <div className="panel empty">
          {r.failed
            ? "No case data available for this failed check."
            : "No risk cases recorded in this check."}
        </div>
      )}
      <p className="hint">
        Each reason counts as one case. Skipped includes rejected drafts, repeat
        suppression and incomplete records.
      </p>
      <section className="panel block history">
        <h2>Check history</h2>
        {reports.map((item) => (
          <button
            key={item.job}
            className="history-line"
            aria-pressed={item.job === r.job}
            onClick={() => {
              select(item.job);
              window.scrollTo(0, 0);
            }}
          >
            {item.problems.length ? (
              <CircleAlert size={18} color="#dc8f29" />
            ) : (
              <CheckCircle2 size={18} color="#18a17c" />
            )}
            <span>
              #{item.job} · {item.source}
              <small>{date(item.finished)}</small>
            </span>
            <span>{item.students} students</span>
            <span>{item.sent} sent</span>
            <span>{item.pending} pending</span>
          </button>
        ))}
      </section>
    </div>
  );
}
