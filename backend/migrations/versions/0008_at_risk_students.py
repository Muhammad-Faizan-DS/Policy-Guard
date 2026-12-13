"""Add the separate At-Risk Students section (config, runs, cases). Compliance tables are untouched."""
from alembic import op
import sqlalchemy as sa

revision = "0008_at_risk_students"
down_revision = "0007_policy_impact"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ar_configs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True),
        sa.Column("updated_at", sa.Float(), nullable=False))
    op.create_table("ar_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("requested_by", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("trigger", sa.String(20), nullable=False),
        sa.Column("run_date", sa.String(10), nullable=False),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("config_snapshot", sa.JSON(), nullable=False),
        sa.Column("counts", sa.JSON(), nullable=False),
        sa.Column("issues", sa.JSON(), nullable=False),
        sa.Column("report", sa.Text(), nullable=False, server_default=""),
        sa.Column("report_delivery", sa.JSON(), nullable=False),
        sa.Column("error", sa.String(100)),
        sa.Column("started_at", sa.Float()),
        sa.Column("finished_at", sa.Float()),
        sa.CheckConstraint("trigger IN ('manual','message','schedule')", name="ck_ar_runs_trigger"),
        sa.CheckConstraint("state IN ('queued','running','completed','failed','cancelled')", name="ck_ar_runs_state"))
    op.create_table("ar_cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("ar_runs.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("student_ref", sa.String(64), nullable=False),
        sa.Column("student_name", sa.String(200), nullable=False),
        sa.Column("student_email", sa.String(254), nullable=False, server_default=""),
        sa.Column("reason", sa.String(20), nullable=False),
        sa.Column("level", sa.String(10), nullable=False),
        sa.Column("figures", sa.JSON(), nullable=False),
        sa.Column("account_label", sa.String(100), nullable=False, server_default=""),
        sa.Column("sender_email", sa.String(254), nullable=False, server_default=""),
        sa.Column("subject", sa.String(200), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("draft_source", sa.String(20), nullable=False, server_default="none"),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("skip_reason", sa.String(60)),
        sa.Column("review_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("edited", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True),
        sa.Column("reviewed_at", sa.Float()),
        sa.Column("sent_at", sa.Float()),
        sa.Column("delivery", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.Float(), nullable=False),
        sa.UniqueConstraint("run_id", "student_ref", "reason", name="uq_ar_cases_run_id_student_ref_reason"),
        sa.CheckConstraint("reason IN ('behaviour','attendance','cgpa')", name="ck_ar_cases_reason"),
        sa.CheckConstraint("level IN ('high','medium','low')", name="ck_ar_cases_level"),
        sa.CheckConstraint("state IN ('pending_review','approved','sending','sent','failed','rejected','skipped')", name="ck_ar_cases_state"))
    op.create_index("ix_ar_case_student", "ar_cases", ["organization_id", "student_ref", "reason"])


def downgrade():
    op.drop_index("ix_ar_case_student", table_name="ar_cases")
    op.drop_table("ar_cases")
    op.drop_table("ar_runs")
    op.drop_table("ar_configs")
