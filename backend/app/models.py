from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="Researcher", nullable=False)  # PI, Researcher, Observer
    institution: Mapped[str | None] = mapped_column(String(255), nullable=True)
    department: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    projects: Mapped[list["Project"]] = relationship(back_populates="owner")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    objectives: Mapped[str | None] = mapped_column(Text, nullable=True)
    pi_name: Mapped[str] = mapped_column(String(255), nullable=False)
    researcher_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    institution: Mapped[str | None] = mapped_column(String(255), nullable=True)
    department: Mapped[str | None] = mapped_column(String(255), nullable=True)
    iaec_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    species_default: Mapped[str | None] = mapped_column(String(100), nullable=True)
    strain_default: Mapped[str | None] = mapped_column(String(100), nullable=True)
    start_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Active", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    detected_disease: Mapped[str | None] = mapped_column(String(80), nullable=True)
    evaluation_parameters_json: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    owner: Mapped[User | None] = relationship(back_populates="projects")
    groups: Mapped[list["ExperimentalGroup"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ExperimentalGroup.sort_order, ExperimentalGroup.id",
    )
    subjects: Mapped[list["Subject"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    sample_size_calculations: Mapped[list["SampleSizeCalculation"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    randomization_runs: Mapped[list["RandomizationRun"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    dose_plans: Mapped[list["DosePlan"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    behavioral_sessions: Mapped[list["BehavioralSession"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    tasks: Mapped[list["ProjectTask"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    evaluation_records: Mapped[list["EvaluationRecord"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class ExperimentalGroup(Base):
    __tablename__ = "experimental_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    blinded_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_sample_size: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    color: Mapped[str] = mapped_column(String(24), default="#0f766e", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    project: Mapped[Project] = relationship(back_populates="groups")
    subjects: Mapped[list["Subject"]] = relationship(back_populates="group")
    dose_plans: Mapped[list["DosePlan"]] = relationship(back_populates="group", cascade="all, delete-orphan")


class SampleSizeCalculation(Base):
    __tablename__ = "sample_size_calculations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    test_type: Mapped[str] = mapped_column(String(64), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="a_priori", nullable=False)
    primary_outcome: Mapped[str | None] = mapped_column(String(255), nullable=True)
    effect_size_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    parameters_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    results_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    justification_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped[Project | None] = relationship(back_populates="sample_size_calculations")


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (UniqueConstraint("project_id", "animal_id", name="uq_project_animal_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    animal_id: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    blinded_code: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    species: Mapped[str] = mapped_column(String(100), nullable=False)
    strain: Mapped[str] = mapped_column(String(100), nullable=False)
    sex: Mapped[str] = mapped_column(String(24), nullable=False)  # Male, Female
    age_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    age_unit: Mapped[str] = mapped_column(String(24), default="weeks", nullable=False)
    baseline_weight_g: Mapped[float] = mapped_column(Float, nullable=False)
    latest_weight_g: Mapped[float] = mapped_column(Float, nullable=False)
    cage_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("experimental_groups.id", ondelete="SET NULL"), nullable=True)
    acclimatization_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    health_status: Mapped[str] = mapped_column(String(64), default="Healthy", nullable=False)
    treatment_status: Mapped[str] = mapped_column(String(64), default="Active", nullable=False)
    is_dropped_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dropout_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_deceased: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mortality_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    mortality_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="subjects")
    group: Mapped[ExperimentalGroup | None] = relationship(back_populates="subjects")
    weight_records: Mapped[list["BodyWeightRecord"]] = relationship(back_populates="subject", cascade="all, delete-orphan")
    observations: Mapped[list["AnimalObservation"]] = relationship(back_populates="subject", cascade="all, delete-orphan")
    behavioral_sessions: Mapped[list["BehavioralSession"]] = relationship(back_populates="subject")


class BodyWeightRecord(Base):
    __tablename__ = "body_weight_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False)
    weight_g: Mapped[float] = mapped_column(Float, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    subject: Mapped[Subject] = relationship(back_populates="weight_records")


class AnimalObservation(Base):
    __tablename__ = "animal_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False)
    observation_type: Mapped[str] = mapped_column(String(48), nullable=False)  # daily, adverse, humane_endpoint, dropout, mortality
    severity: Mapped[str] = mapped_column(String(32), default="Low", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    action_taken: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    subject: Mapped[Subject] = relationship(back_populates="observations")


class RandomizationRun(Base):
    __tablename__ = "randomization_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    method: Mapped[str] = mapped_column(String(48), nullable=False)  # simple, block, weight_stratified, sex_stratified
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    block_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    balance_metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    blinded_map_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    key_salt_b64: Mapped[str] = mapped_column(String(128), nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="randomization_runs")
    allocations: Mapped[list["RandomizationAllocation"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class RandomizationAllocation(Base):
    __tablename__ = "randomization_allocations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("randomization_runs.id", ondelete="CASCADE"), index=True, nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False)
    blinded_animal_code: Mapped[str] = mapped_column(String(64), nullable=False)
    blinded_group_code: Mapped[str] = mapped_column(String(40), nullable=False)
    actual_group_id: Mapped[int] = mapped_column(ForeignKey("experimental_groups.id", ondelete="CASCADE"), nullable=False)
    stratum_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    allocation_order: Mapped[int] = mapped_column(Integer, nullable=False)

    run: Mapped[RandomizationRun] = relationship(back_populates="allocations")
    subject: Mapped[Subject] = relationship()
    actual_group: Mapped[ExperimentalGroup] = relationship()


class DosePlan(Base):
    __tablename__ = "dose_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("experimental_groups.id", ondelete="CASCADE"), index=True, nullable=False)
    drug_name: Mapped[str] = mapped_column(String(200), nullable=False)
    prescribed_dose: Mapped[float] = mapped_column(Float, nullable=False)
    dose_unit: Mapped[str] = mapped_column(String(24), default="mg/kg", nullable=False)
    concentration: Mapped[float] = mapped_column(Float, nullable=False)
    concentration_unit: Mapped[str] = mapped_column(String(24), default="mg/mL", nullable=False)
    route: Mapped[str] = mapped_column(String(64), default="Oral (p.o.)", nullable=False)
    frequency_per_day: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, default=14, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(120), default="0.9% Normal Saline", nullable=False)
    max_volume_ml_per_kg: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)
    overage_percent: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(64), default="Pending Review", nullable=False)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="dose_plans")
    group: Mapped[ExperimentalGroup] = relationship(back_populates="dose_plans")


class BehavioralAssay(Base):
    __tablename__ = "behavioral_assays"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_duration_sec: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    parameters_json: Mapped[list] = mapped_column(JSON, nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BehavioralSession(Base):
    __tablename__ = "behavioral_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    assay_id: Mapped[int] = mapped_column(ForeignKey("behavioral_assays.id", ondelete="RESTRICT"), nullable=False)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True)
    session_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    blinded_animal_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    blinded_group_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False)
    elapsed_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    project: Mapped[Project] = relationship(back_populates="behavioral_sessions")
    assay: Mapped[BehavioralAssay] = relationship()
    subject: Mapped[Subject | None] = relationship(back_populates="behavioral_sessions")
    events: Mapped[list["BehavioralEvent"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class BehavioralEvent(Base):
    __tablename__ = "behavioral_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("behavioral_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    event_key: Mapped[str] = mapped_column(String(80), nullable=False)
    event_label: Mapped[str] = mapped_column(String(160), nullable=False)
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)  # state | count
    start_time_sec: Mapped[float] = mapped_column(Float, nullable=False)
    end_time_sec: Mapped[float] = mapped_column(Float, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_original: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    correction_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    session: Mapped[BehavioralSession] = relationship(back_populates="events")
    revisions: Mapped[list["BehavioralEventRevision"]] = relationship(back_populates="event", cascade="all, delete-orphan")


class BehavioralEventRevision(Base):
    __tablename__ = "behavioral_event_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("behavioral_events.id", ondelete="CASCADE"), index=True, nullable=False)
    previous_payload_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    new_payload_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    revised_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    revised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    event: Mapped[BehavioralEvent] = relationship(back_populates="revisions")


class ProjectTask(Base):
    __tablename__ = "project_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    module: Mapped[str] = mapped_column(String(64), default="General", nullable=False)
    due_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="tasks")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_name: Mapped[str] = mapped_column(String(255), default="System", nullable=False)
    user_role: Mapped[str] = mapped_column(String(32), default="System", nullable=False)
    action: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    details_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)


class PasswordResetOTP(Base):
    __tablename__ = "password_reset_otps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    otp_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvaluationRecord(Base):
    __tablename__ = "evaluation_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True, nullable=False)
    parameter_key: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    parameter_label: Mapped[str] = mapped_column(String(160), nullable=False)
    unit: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    recorded_date: Mapped[datetime] = mapped_column(Date, index=True, nullable=False)
    day_label: Mapped[str | None] = mapped_column(String(60), nullable=True)
    value_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)
    value_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    timepoint_values_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    computed_auc: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="evaluation_records")
    subject: Mapped[Subject] = relationship()


class UndoEntry(Base):
    __tablename__ = "undo_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    tab: Mapped[str] = mapped_column(String(48), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    is_undone: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    permission: Mapped[str] = mapped_column(String(16), default="view", nullable=False)  # view | edit
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True, nullable=False)  # pending | accepted
    invited_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship()
    user: Mapped[User] = relationship(foreign_keys=[user_id])
    invited_by: Mapped[User | None] = relationship(foreign_keys=[invited_by_id])


class LabInviteCode(Base):
    __tablename__ = "lab_invite_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    pi_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    permission: Mapped[str] = mapped_column(String(16), default="view", nullable=False)  # view | edit
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    used_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    pi_user: Mapped[User] = relationship(foreign_keys=[pi_user_id])
    used_by: Mapped[User | None] = relationship(foreign_keys=[used_by_id])


class ProjectInvite(Base):
    __tablename__ = "project_invites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    token: Mapped[str] = mapped_column(String(96), unique=True, index=True, nullable=False)
    permission: Mapped[str] = mapped_column(String(16), default="view", nullable=False)  # view | edit
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True, nullable=False)  # pending | accepted | revoked
    invited_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    email_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship()
    invited_by: Mapped[User | None] = relationship(foreign_keys=[invited_by_id])
