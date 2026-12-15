import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  GraduationCap,
  UsersRound,
  MailOpen,
  Send,
  Settings,
  ChartColumn,
  BookOpen,
  Play,
  Clock3,
  ChevronDown,
  ArrowRight,
  Check,
  ShieldCheck,
  Menu,
  X,
  CircleAlert,
  FlaskConical,
  LoaderCircle,
} from "lucide-react";
import { date, type Payload, type State, type Row } from "./types";
import { Table, Review, BatchReview } from "./students";
import { Reports } from "./reports";
import { Courses } from "./courses";
import { SettingsPage } from "./preferences";
import "@fontsource-variable/inter/index.css";
import "./style.css";
import "./workspace.css";
import { Illustration, Campus } from "./art";

const pages = [
  "At-risk students",
  "Draft review",
  "Sent history",
  "Reports",
  "My courses",
  "Settings",
];
const icons = [UsersRound, MailOpen, Send, ChartColumn, BookOpen, Settings];
function App() {
  const [data, setData] = useState<State>(),
    [page, setPage] = useState(0),
    [menu, setMenu] = useState(false),
    [batch, setBatch] = useState<Row[]>(),
    [row, setRow] = useState<Row>(),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [saving, setSaving] = useState(false);
  const seq = useRef(0);
  async function request(path = "/state", body?: Payload) {
    const id = ++seq.current,
      mutate = path != "/state";
    if (mutate) {
      setSaving(true);
      setNotice("");
      setError("");
    }
    try {
      const response = await fetch("/api" + path, {
        method: !mutate
          ? "GET"
          : path === "/settings" || path.startsWith("/courses/")
            ? "PUT"
            : "POST",
        headers: { "Content-Type": "application/json", "X-SSA": "local" },
        body: JSON.stringify(body),
      });
      const result = await response.json();
      if (!response.ok)
        throw Error(
          Array.isArray(result.detail)
            ? result.detail[0].loc.slice(1).join(" ") +
                " " +
                result.detail[0].msg
            : result.detail,
        );
      if (id === seq.current) setData(result);
      if (mutate && path != "/run")
        setNotice(
          path.startsWith("/courses")
            ? "Course saved"
            : body && "drafts" in body
              ? body.drafts.length + " emails sent to the demo mailbox"
              : path === "/settings"
                ? "Settings saved"
                : (
                    {
                      approve: "Email sent to the demo mailbox",
                      reject: "Draft rejected",
                      save: "Draft saved",
                    } as Record<string, string>
                  )[(body as { action: string }).action],
        );
      return true;
    } catch (err) {
      setError((err as Error).message);
      return false;
    } finally {
      if (mutate) setSaving(false);
    }
  }
  useEffect(() => {
    if (!data) request();
    if (!saving) {
      const t = setInterval(
        () => request(),
        data?.busy ? 750 : data?.hosted ? 60000 : 10000,
      );
      return () => clearInterval(t);
    }
  }, [data?.busy, saving]);
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => setNotice(""), 4000);
      return () => clearTimeout(t);
    }
  }, [notice]);
  if (!data)
    return <div className="empty">{error || "Loading workspace…"}</div>;
  const report = data.reports[0],
    pending = data.rows.filter((r) => r.status === "Pending"),
    locked = saving || data.busy;
  function go(n: number) {
    setPage(n);
    setMenu(false);
    setError("");
    setNotice("");
    window.scrollTo(0, 0);
  }
  return (
    <>
      {menu && <div className="shade" onClick={() => setMenu(false)} />}
      <aside className={menu ? "open" : ""}>
        <div className="brand">
          <div>
            <GraduationCap size={29} />
          </div>
          SSA<span>Outreach</span>
        </div>
        <div className="navtitle">Workspace</div>
        <nav>
          {pages.map((name, i) => {
            const Icon = icons[i];
            return (
              <button
                key={name}
                className={page === i ? "active" : ""}
                onClick={() => go(i)}
              >
                <Icon size={19} />
                {name}
                {i === 1 && <b>{pending.length}</b>}
              </button>
            );
          })}
        </nav>
        <div className="bottom">
          <Campus />
          <div className="profile">
            <div className="avatar">M</div>
            <div>
              Madam<small>Class advisor</small>
            </div>
          </div>
        </div>
      </aside>
      <main>
        <header>
          <button
            className="icon hamburger"
            aria-label="Menu"
            onClick={() => setMenu(true)}
          >
            <Menu />
          </button>
          <div className="context">
            <GraduationCap size={21} /> Student Success Agent
          </div>
          <span
            className="demo"
            title="Fictional students and local delivery only"
          >
            <FlaskConical size={15} />
            Demo mode
          </span>
          <button className="mode" onClick={() => go(5)}>
            <ShieldCheck size={17} />
            {data.settings.automatic
              ? {
                  weekly: "Weekly send",
                  threshold: "Risk triggers",
                  new: "Auto-send",
                }[data.settings.trigger]
              : "Review mode"}
            <ChevronDown size={14} />
          </button>
        </header>
        <article>
          <div className="heading">
            <div>
              <h1>{pages[page]}</h1>
              {page === 0 ? (
                <div className="last">
                  <Clock3 size={15} />
                  {data.busy
                    ? "Checking 60 students…"
                    : report
                      ? "Last checked " + date(report.finished)
                      : "Awaiting first check"}
                </div>
              ) : (
                <p>
                  {
                    [
                      "",
                      "Check each email before sending to the demo mailbox.",
                      "Messages delivered locally to test addresses.",
                      "Explore risk patterns and download a report for each class check.",
                      "Browse subjects and find students in your demo class.",
                      "Demo rules are provisional. Confirm them before live use.",
                    ][page]
                  }
                </p>
              )}
            </div>
            {page === 0 && (
              <button
                className="primary"
                disabled={locked}
                onClick={() => request("/run")}
              >
                {data.busy ? (
                  <LoaderCircle className="spin" size={17} />
                ) : (
                  <Play size={16} fill="currentColor" />
                )}
                {data.busy ? "Checking…" : "Run check"}
              </button>
            )}
          </div>
          {!!report?.problems.length && page < 2 && (
            <button className="warn" onClick={() => go(3)}>
              <CircleAlert size={18} />
              {report.problems[0]} View report <ArrowRight size={16} />
            </button>
          )}
          {page === 0 && (
            <div className="cards">
              {[
                "Total students",
                "At risk",
                "Pending review",
                "Emails sent",
              ].map((label, i) => (
                <div className="card" key={label}>
                  <div>
                    {label}
                    <strong>
                      {
                        [
                          60,
                          report?.students ?? 0,
                          pending.length,
                          report?.sent ?? 0,
                        ][i]
                      }
                    </strong>
                  </div>
                  <Illustration index={i} />
                </div>
              ))}
            </div>
          )}
          {page < 3 ? (
            <Table
              key={page}
              rows={
                page === 0 ? data.rows : page === 1 ? pending : data.history
              }
              page={page}
              locked={locked}
              preview={(selection) => {
                setError("");
                setBatch(selection);
              }}
              open={(r) => {
                setError("");
                setRow(r);
              }}
            />
          ) : page === 3 ? (
            <Reports reports={data.reports} />
          ) : page === 4 ? (
            <Courses
              data={data}
              write={request}
              saving={saving}
              error={error}
              clearError={() => setError("")}
              open={(r) => {
                setError("");
                setRow(r);
              }}
            />
          ) : (
            <SettingsPage
              config={data.settings}
              hosted={data.hosted}
              locked={locked}
              write={request}
            />
          )}
          {page === 0 && (
            <p className="hint">
              One row per risk reason. All students and email addresses are
              fictional.
            </p>
          )}
        </article>
      </main>
      {batch && (
        <BatchReview
          rows={batch}
          write={request}
          locked={locked}
          error={error}
          close={() => {
            setBatch(undefined);
            setError("");
          }}
        />
      )}
      {row && (
        <Review
          r={row}
          error={error}
          close={() => {
            setRow(undefined);
            setError("");
          }}
          write={request}
          locked={locked}
        />
      )}
      {(notice || error) && !row && !batch && (
        <button
          className={"toast " + (error ? "error" : "")}
          role="status"
          onClick={() => {
            setError("");
            setNotice("");
          }}
        >
          {error ? <CircleAlert /> : <Check />}
          {error || notice}
          <X size={16} />
        </button>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
