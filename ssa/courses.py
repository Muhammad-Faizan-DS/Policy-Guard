"""Advisor-managed demo enrollments, independent of portal records and checks."""

import json

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .outreach import demo_records


class Course(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(
        min_length=1, max_length=20, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]*$"
    )
    name: str = Field(min_length=1, max_length=90)
    members: list[str] = Field(max_length=60)
    revision: int = Field(default=0, ge=0)

    @field_validator("members")
    @classmethod
    def valid_roster(cls, members):
        known = {r["sid"] for r in demo_records()}
        if len(set(members)) != len(members) or not set(members) <= known:
            raise ValueError("Choose each student once from the demo roster.")
        return members


def initialize(db, identity):
    db.execute(f"""CREATE TABLE IF NOT EXISTS course_catalog(
        id {identity} PRIMARY KEY, code TEXT NOT NULL, name TEXT NOT NULL,
        members TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
        sample INTEGER NOT NULL DEFAULT 0, UNIQUE(sample,code))""")
    if db.execute("SELECT 1 FROM course_catalog LIMIT 1").fetchone():
        return
    students = demo_records()
    samples = [
        ("CS 101", "Programming Fundamentals"),
        ("MTH 102", "Calculus"),
        ("DS 201", "Data Science"),
        ("CS 204", "Database Systems"),
        ("ENG 101", "Academic Writing"),
        ("STA 201", "Statistics"),
    ]
    for i, (code, name) in enumerate(samples):
        members = [s["sid"] for n, s in enumerate(students) if (n + i) % 6 < 3]
        db.execute(
            "INSERT INTO course_catalog(code,name,members,sample) VALUES(?,?,?,1)",
            (code, name, json.dumps(members)),
        )


def save(db, course, key=None):
    code = course.code.upper()
    existing = (
        db.execute("SELECT sample FROM course_catalog WHERE id=?", (key,)).fetchone()
        if key is not None
        else None
    )
    sample = existing["sample"] if existing else 0
    duplicate = db.execute(
        "SELECT id FROM course_catalog WHERE code=? AND sample=?", (code, sample)
    ).fetchone()
    if duplicate and duplicate["id"] != key:
        raise ValueError("That course code is already in use.")
    values = (code, course.name, json.dumps(course.members))
    if key is None:
        db.execute(
            "INSERT INTO course_catalog(code,name,members) VALUES(?,?,?)", values
        )
    elif not db.execute(
        """UPDATE course_catalog SET code=?,name=?,members=?,revision=revision+1
        WHERE id=? AND revision=?""",
        (*values, key, course.revision),
    ).rowcount:
        raise ValueError("The course changed. Reopen it before saving.")


def catalog(db):
    return [
        {
            **dict(row),
            "sample": bool(row["sample"]),
            "members": json.loads(row["members"]),
        }
        for row in db.execute("SELECT * FROM course_catalog ORDER BY id")
    ]
