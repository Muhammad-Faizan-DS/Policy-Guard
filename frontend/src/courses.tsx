import { useState, useEffect, useRef } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  ChartColumn,
  Check,
  CodeXml,
  Database,
  PenLine,
  Plus,
  Search,
  Sigma,
  UsersRound,
  X,
} from "lucide-react";
import {
  date,
  type Course,
  type State,
  type Student,
  type Write,
  type Row,
} from "./types";
import { Level, Person, ReasonLabel } from "./students";

const covers = [CodeXml, Sigma, ChartColumn, Database, BookOpen, UsersRound];
const blank: Course = {
  sample: false,
  code: "",
  name: "",
  members: [],
  id: 0,
  revision: 0,
};
const matches = (s: Student, q: string) =>
  [s.name, s.sid, s.email]
    .join(" ")
    .toLowerCase()
    .includes(q.trim().toLowerCase());

function SearchBox({
  value,
  onChange,
  label,
}: {
  value: string;
  onChange: (v: string) => void;
  label: string;
}) {
  return (
    <label className="search">
      <Search size={17} />
      <input
        type="search"
        aria-label={label}
        placeholder={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

type Props = {
  data: State;
  write: Write;
  error: string;
  saving: boolean;
  clearError: () => void;
  open: (row: Row) => void;
};

function CourseForm({
  course,
  students,
  write,
  error,
  saving,
  close,
}: {
  course: Course;
  students: Student[];
  write: Write;
  error: string;
  saving: boolean;
  close: (saved?: boolean) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  const [code, setCode] = useState(course.code),
    [name, setName] = useState(course.name),
    [members, setMembers] = useState(course.members),
    [query, search] = useState("");
  const visible = students.filter((student) => matches(student, query));
  const selected = visible.every((s) => members.includes(s.sid));
  return (
    <dialog ref={ref} aria-label="Course editor" onCancel={() => close()}>
      <form
        className="editor"
        onSubmit={async (e) => {
          e.preventDefault();
          const success = await write(
            course.id ? "/courses/" + course.id : "/courses",
            { code, name, members, revision: course.revision },
          );
          if (success) close(true);
        }}
      >
        <div className="line">
          <h2>{course.id ? "Edit course" : "Add course"}</h2>
          <button
            className="icon"
            type="button"
            aria-label="Close"
            onClick={() => close()}
          >
            <X />
          </button>
        </div>
        <div className="course-inputs">
          <label>
            Course code
            <input
              value={code}
              required
              maxLength={20}
              placeholder="CS 101"
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
          <label>
            Subject name
            <input
              value={name}
              required
              maxLength={90}
              placeholder="Programming Fundamentals"
              onChange={(e) => setName(e.target.value)}
            />
          </label>
        </div>
        <div className="line">
          <b>Enrolled students ({members.length})</b>
          <button
            type="button"
            disabled={!visible.length}
            className="link"
            onClick={() => {
              const filtered = visible.map((s) => s.sid);
              setMembers(
                selected
                  ? members.filter((id) => !filtered.includes(id))
                  : Array.from(new Set([...members, ...filtered])),
              );
            }}
          >
            {selected ? "Clear" : "Select"} {query ? "matches" : "all"}
          </button>
        </div>
        <SearchBox label="Find a student" value={query} onChange={search} />
        <div className="choices">
          {visible.map((s) => (
            <label key={s.sid}>
              <Person row={s} />
              <input
                type="checkbox"
                checked={members.includes(s.sid)}
                onChange={(e) =>
                  setMembers(
                    e.target.checked
                      ? [...members, s.sid]
                      : members.filter((id) => id !== s.sid),
                  )
                }
              />
            </label>
          ))}
          {!visible.length && <p>No matching students.</p>}
        </div>
        <p>
          Changes apply only to this demo roster. Class checks still include all
          60 students.
        </p>
        {error && <p role="alert">{error}</p>}
        <div className="buttons">
          <button type="button" onClick={() => close()}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={saving}>
            <Check size={16} />
            Save course
          </button>
        </div>
      </form>
    </dialog>
  );
}

export function Courses({
  data,
  write,
  error,
  saving,
  clearError,
  open,
}: Props) {
  const [query, search] = useState(""),
    [selected, select] = useState<number>(),
    [editing, edit] = useState<Course>(),
    [filter, setFilter] = useState(""),
    [expanded, expand] = useState("");
  const { students, rows } = data;
  const [sample, setSample] = useState(
    () => !data.courses.some((c) => !c.sample),
  );
  const courses = data.courses.filter((c) => c.sample === sample);
  const course = courses.find((c) => c.id === selected);
  const report = data.reports[0];
  const noCheck = !report || !!report.failed;
  const risks = new Map<string, Row[]>();
  for (const row of rows) {
    const cases = risks.get(row.sid) ?? [];
    cases.push(row);
    risks.set(row.sid, cases);
  }
  const unavailable = (sid: string) =>
    noCheck ||
    report.problems.some((message) => message.includes("(" + sid + ")"));
  const listed = courses.filter(
    (c) =>
      [c.code, c.name]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()) ||
      students.some((s) => c.members.includes(s.sid) && matches(s, query)),
  );
  const people = students.filter(
    (s) =>
      course?.members.includes(s.sid) &&
      matches(s, query) &&
      (!filter ||
        risks.get(s.sid)?.some((r) => filter === "all" || r.reason === filter)),
  );
  function go(id?: number) {
    select(id);
    setFilter("");
    search("");
    expand("");
    window.scrollTo(0, 0);
  }
  function editor(c?: Course) {
    clearError();
    edit(c);
  }
  return (
    <>
      {!course ? (
        <>
          <div className="lists" role="group" aria-label="Course lists">
            {[true, false].map((value) => (
              <button
                key={String(value)}
                aria-pressed={value === sample}
                onClick={() => {
                  setSample(value);
                  search("");
                }}
              >
                {value ? "Sample courses" : "Your courses"}{" "}
                <b>{data.courses.filter((c) => c.sample === value).length}</b>
              </button>
            ))}
          </div>
          <div className="course-tools line">
            <SearchBox
              label="Search courses or students"
              value={query}
              onChange={search}
            />
            <button className="primary" onClick={() => editor(blank)}>
              <Plus size={17} />
              Add course
            </button>
          </div>
          <div className="courses-grid">
            {listed.map((c) => {
              const iconIndex = (c.id - 1) % covers.length,
                Icon = covers[iconIndex];
              const count = c.members.filter((id) => risks.has(id)).length;
              return (
                <button
                  className={"course panel cover" + iconIndex}
                  key={c.id}
                  onClick={() => go(c.id)}
                >
                  <div className="course-cover">
                    <span>{c.code}</span>
                    <Icon size={52} />
                  </div>
                  <div className="course-text">
                    <h2>{c.name}</h2>
                    <div>
                      <UsersRound size={16} /> {c.members.length} students <i />{" "}
                      {noCheck ? "Risk unavailable" : count + " at risk"}
                    </div>
                    <span className="link">
                      View students <ArrowRight size={16} />
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
          {!listed.length && (
            <div className="empty panel">
              {courses.length
                ? "No matching courses."
                : "Add your first course to start a roster."}
            </div>
          )}
          <p className="hint">
            {sample
              ? "Add course saves new subjects to Your courses."
              : "Students can take several subjects."}{" "}
            Risk indicators use the latest class check across all courses.
          </p>
        </>
      ) : (
        <>
          <button className="link" onClick={() => go()}>
            <ArrowLeft size={16} />
            All courses
          </button>
          <div className="line course-title">
            <div>
              <h2>
                {course.code} · {course.name}
              </h2>
              <p>
                {course.members.length} students ·{" "}
                {noCheck
                  ? "Risk results unavailable"
                  : "Class risk as of " + date(report.finished)}
              </p>
            </div>
            <button onClick={() => editor(course)}>
              <PenLine size={15} />
              Edit course
            </button>
          </div>
          <section className="panel">
            <div className="toolbar">
              <SearchBox
                label="Search roster"
                value={query}
                onChange={search}
              />
              <div className="select">
                <select
                  aria-label="Filter students"
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                >
                  <option value="">All students</option>
                  <option value="all">At risk</option>
                  {["Attendance", "CGPA", "Behaviour"].map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </div>
              <span>{people.length} shown</span>
            </div>
            <div className="roster roster-head">
              <span>Student</span>
              <span>Attendance</span>
              <span>CGPA</span>
              <span>Incidents</span>
              <span>Highest risk</span>
            </div>
            {people.map((s) => {
              const cases = risks.get(s.sid) ?? [];
              const active = expanded === s.sid;
              const missing = unavailable(s.sid);
              return (
                <div key={s.sid}>
                  <button
                    className="roster student-row"
                    aria-expanded={active}
                    onClick={() => expand(active ? "" : s.sid)}
                  >
                    <Person row={s} />
                    <span>
                      <small>Attendance</small>
                      {missing ? "—" : s.Attendance + "%"}
                    </span>
                    <span>
                      <small>CGPA</small>
                      {s.CGPA.toFixed(2)}
                    </span>
                    <span>
                      <small>Incidents</small>
                      {s.Behaviour}
                    </span>
                    <span>
                      {missing ? (
                        "Unavailable"
                      ) : cases.length ? (
                        <Level level={cases[0].level} />
                      ) : (
                        "No flags"
                      )}
                    </span>
                    <ArrowRight size={16} />
                  </button>
                  {active && (
                    <div className="student-info">
                      <b>{s.email}</b>
                      <p>
                        Enrolled in{" "}
                        {courses
                          .filter((c) => c.members.includes(s.sid))
                          .map((c) => c.name)
                          .join(", ")}
                      </p>
                      {missing ? (
                        <p>
                          See Reports for details about the incomplete check.
                        </p>
                      ) : (
                        cases.map((r) => (
                          <button key={r.id} onClick={() => open(r)}>
                            <ReasonLabel reason={r.reason} />
                            <Level level={r.level} />
                            <span>
                              {r.status === "Pending"
                                ? "Review draft"
                                : r.status}
                            </span>
                            <ArrowRight size={15} />
                          </button>
                        ))
                      )}
                    </div>
                  )}
                </div>
              );
            })}
            {!people.length && (
              <div className="empty">
                {course.members.length
                  ? "No students match your filters."
                  : "Use Edit course to enroll students."}
              </div>
            )}
          </section>
        </>
      )}
      {editing && (
        <CourseForm
          course={editing}
          students={students}
          write={write}
          error={error}
          saving={saving}
          close={(saved) => {
            if (saved && !editing.id) {
              setSample(false);
              search("");
            }
            editor();
          }}
        />
      )}
    </>
  );
}
