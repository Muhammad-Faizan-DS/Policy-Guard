import { useState, useEffect, useRef } from "react";
import {
  CalendarDays,
  BookOpen,
  MessageSquareWarning,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ArrowUpDown,
  Search,
  Inbox,
  ArrowRight,
  FilePenLine,
  MailCheck,
  X,
  Send,
} from "lucide-react";
import { reasons, date, type Reason, type Row, type Write } from "./types";
export function ReasonLabel({ reason }: { reason: Reason }) {
  const Icon = {
    Attendance: CalendarDays,
    CGPA: BookOpen,
    Behaviour: MessageSquareWarning,
  }[reason];
  return (
    <span className={"reason " + reason}>
      <Icon size={16} />
      {reason}
    </span>
  );
}
export function Level({ level }: { level: string }) {
  return (
    <span className={"badge " + level}>
      <i />
      {level}
    </span>
  );
}
export function Person({ row: r }: { row: Pick<Row, "name" | "sid"> }) {
  return (
    <div className="person">
      <div className={"avatar c" + (Number(r.sid.slice(-2)) % 6)}>
        {r.name
          .split(" ")
          .map((x) => x[0])
          .join("")}
      </div>
      <div>
        {r.name}
        <small>{r.sid}</small>
      </div>
    </div>
  );
}
function Select({
  value,
  change,
  options,
  label,
}: {
  value: string;
  change: (s: string) => void;
  options: readonly string[];
  label: string;
}) {
  return (
    <div className="select">
      <select
        aria-label={label}
        value={value}
        onChange={(e) => change(e.target.value)}
      >
        <option value="">All {label}</option>
        {options.map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
      <ChevronDown size={15} />
    </div>
  );
}
export function Table({
  rows,
  page,
  open,
  preview,
  locked,
}: {
  locked: boolean;
  preview: (selection: Row[]) => void;
  rows: Row[];
  page: number;
  open: (r: Row) => void;
}) {
  const [query, setQuery] = useState(""),
    [reason, setReason] = useState(""),
    [level, setLevel] = useState(""),
    [index, setIndex] = useState(0),
    [order, setOrder] = useState(0);
  const filtered = rows.filter(
    (r) =>
      (!reason || reason === r.reason) &&
      (!level || level === r.level) &&
      [r.sid, r.name, r.email]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  if (order) filtered.sort((a, b) => order * a.name.localeCompare(b.name));
  const pending = filtered.filter((r) => r.status === "Pending");
  const isFiltered = Boolean(query.trim() || reason || level);
  const total = filtered.length,
    last = Math.max(0, Math.ceil(total / 8) - 1),
    current = Math.min(index, last),
    start = current * 8;
  return (
    <section className="panel">
      <div className="toolbar">
        <label className="search">
          <Search size={18} />
          <input
            aria-label="Search students"
            placeholder="Search by name or ID..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setIndex(0);
            }}
          />
        </label>
        <Select
          label="reasons"
          options={reasons}
          value={reason}
          change={(s) => {
            setReason(s);
            setIndex(0);
          }}
        />
        <Select
          label="levels"
          options={["High", "Medium", "Low"]}
          value={level}
          change={(s) => {
            setLevel(s);
            setIndex(0);
          }}
        />
        {page < 2 && (
          <button
            className="primary send-batch"
            disabled={locked || !pending.length}
            onClick={() => preview(pending)}
          >
            <Send size={15} /> {isFiltered ? "Send filtered" : "Send all"} (
            {pending.length})
          </button>
        )}
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>
                <button
                  className="sort"
                  onClick={() => setOrder(order === 1 ? -1 : 1)}
                >
                  Student <ArrowUpDown size={14} />
                </button>
              </th>
              <th>Reason</th>
              <th>Risk level</th>
              <th>Current value</th>
              <th>{page === 2 ? "Sent at" : "Email status"}</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {filtered.slice(start, start + 8).map((r) => (
              <tr key={r.id} onClick={() => open(r)}>
                <td>
                  <Person row={r} />
                </td>
                <td>
                  <ReasonLabel reason={r.reason} />
                </td>
                <td>
                  <Level level={r.level} />
                </td>
                <td>{r.figure}</td>
                <td>
                  {page === 2 ? (
                    date(r.updated)
                  ) : (
                    <span className={"status " + r.status}>
                      {r.status === "Pending" ? (
                        <FilePenLine size={15} />
                      ) : r.status === "Sent" ? (
                        <MailCheck size={15} />
                      ) : (
                        <X size={15} />
                      )}{" "}
                      {r.status === "Pending" ? "Draft ready" : r.status}
                    </span>
                  )}
                </td>
                <td>
                  <button
                    className="link"
                    aria-label={
                      (r.status === "Pending" ? "Review " : "View ") +
                      r.name +
                      " " +
                      r.reason
                    }
                  >
                    {r.status === "Pending" ? "Review" : "View"}
                    <ArrowRight size={15} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!total && (
        <div className="empty">
          <Inbox size={30} />
          <h3>
            {rows.length
              ? "No matching students"
              : page === 2
                ? "No sent emails yet"
                : page === 1
                  ? "No drafts awaiting review"
                  : "No results for this check"}
          </h3>
          {rows.length
            ? "Try another search or filter."
            : page === 2
              ? "Approved messages will appear here."
              : "See Reports for check details."}
        </div>
      )}
      {!!total && (
        <footer>
          Showing {start + 1}–{Math.min(start + 8, total)} of {total}{" "}
          {page === 2 ? "emails" : page === 1 ? "drafts" : "cases"}
          <div className="pagination">
            <button
              disabled={!current}
              aria-label="Previous page"
              onClick={() => setIndex(current - 1)}
            >
              <ChevronLeft />
            </button>
            {Array.from(
              { length: last + 1 },
              (_, n) =>
                Math.abs(n - current) <= 2 && (
                  <button
                    key={n}
                    className={current === n ? "selected" : ""}
                    onClick={() => setIndex(n)}
                  >
                    {n + 1}
                  </button>
                ),
            )}
            <button
              disabled={current === last}
              aria-label="Next page"
              onClick={() => setIndex(current + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        </footer>
      )}
    </section>
  );
}
export function Review({
  r,
  close,
  write,
  locked,
  error,
}: {
  r: Row;
  close: () => void;
  write: Write;
  locked: boolean;
  error: string;
}) {
  const [body, setBody] = useState(r.body),
    ref = useRef<HTMLDialogElement>(null);
  const active = r.status === "Pending";
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  async function decide(action: string) {
    if (await write("/review/" + r.id, { action, body, original: r.body }))
      close();
  }
  return (
    <dialog ref={ref} onCancel={close}>
      <div className="line">
        <h2>
          {active
            ? "Review draft"
            : r.status === "Sent"
              ? "Sent email"
              : "Outreach details"}
        </h2>
        <button className="icon" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <div className="summary">
        <Person row={r} />
        <ReasonLabel reason={r.reason} />
        <Level level={r.level} />
      </div>
      <p>
        From &nbsp; <strong>{r.sender}</strong>
      </p>
      <p>
        To &nbsp; <strong>{r.email}</strong>
      </p>
      <p>
        Subject &nbsp; <strong>{r.reason} support</strong>
      </p>
      <textarea
        className="message"
        aria-label="Email message"
        value={body}
        maxLength={2500}
        readOnly={!active}
        onChange={(e) => setBody(e.target.value)}
      />
      <p>
        {active
          ? "Check the figures and recipient before approval. Delivery stays in this demo."
          : r.status === "Skipped"
            ? "Already sent or rejected within the repeat window."
            : r.status + " · " + date(r.updated)}
      </p>
      {error && <p role="alert">{error}</p>}
      {active && (
        <div className="buttons">
          <button
            className="reject"
            disabled={locked}
            onClick={() => decide("reject")}
          >
            Reject
          </button>
          <button
            disabled={locked || !body.trim() || body === r.body}
            onClick={() => decide("save")}
          >
            Save edits
          </button>
          <button
            className="primary"
            disabled={locked || !body.trim()}
            onClick={() => decide("approve")}
          >
            <Send size={16} />
            Approve & send
          </button>
        </div>
      )}
    </dialog>
  );
}

export function BatchReview({
  rows,
  locked,
  close,
  write,
  error,
}: {
  rows: Row[];
  locked: boolean;
  close: () => void;
  write: Write;
  error: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const count = new Set(rows.map((r) => r.sid)).size;
  async function send() {
    const drafts = rows.map(({ id, body }) => ({ id, original: body }));
    if (await write("/approve-batch", { drafts })) close();
  }
  return (
    <dialog
      className="batch"
      ref={dialog}
      onCancel={close}
      aria-labelledby="batch-title"
    >
      <div className="line">
        <h2 id="batch-title">Review before sending</h2>
        <button className="icon" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <p>
        <strong>
          {rows.length} {rows.length === 1 ? "email" : "emails"} for {count}{" "}
          {count === 1 ? "student" : "students"}
        </strong>{" "}
        across all matching pages. Each reason is sent separately to the demo
        mailbox. Expand a draft to read it.
      </p>
      <div className="batch-list">
        {rows.map((r) => (
          <details key={r.id}>
            <summary>
              <ChevronRight size={16} />
              <span>
                {r.name}
                <small>{r.email}</small>
              </span>
              <ReasonLabel reason={r.reason} />
            </summary>
            <div>
              <strong>From {r.sender}</strong>
              <p>{r.body}</p>
            </div>
          </details>
        ))}
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="buttons">
        <button onClick={close}>Cancel</button>
        <button className="primary" disabled={locked} onClick={send}>
          <Send size={16} />
          Approve & send {rows.length}
        </button>
      </div>
    </dialog>
  );
}
