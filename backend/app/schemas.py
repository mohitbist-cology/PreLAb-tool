from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# --- Auth ---
class UserRegisterRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["PI", "Researcher", "Observer"] = "Researcher"
    institution: str | None = None
    department: str | None = None
    invite_token: str | None = None


class UserLoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: str
    institution: str | None = None
    department: str | None = None
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=255)


class ResetPasswordRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=255)
    otp: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=6, max_length=128)


# --- Projects & Groups ---
class GroupCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    code: str = Field(..., min_length=1, max_length=40)
    description: str | None = None
    target_sample_size: int = Field(default=6, ge=1, le=500)
    color: str = "#0f766e"


class GroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    code: str | None = Field(default=None, min_length=1, max_length=40)
    description: str | None = None
    target_sample_size: int | None = Field(default=None, ge=1, le=500)
    color: str | None = None


class GroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    name: str
    code: str
    blinded_code: str | None = None
    description: str | None = None
    target_sample_size: int
    color: str
    sort_order: int


class EvaluationParameterDef(BaseModel):
    key: str = Field(..., min_length=1, max_length=80)
    label: str = Field(..., min_length=1, max_length=160)
    unit: str = Field(default="", max_length=40)
    category: str = Field(default="General", max_length=60)
    input_type: Literal["numeric", "text", "ogtt"] = "numeric"
    timepoints: list[int] = []


class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=300)
    objectives: str | None = None
    pi_name: str = Field(..., min_length=2, max_length=255)
    researcher_name: str | None = None
    institution: str | None = None
    department: str | None = None
    iaec_reference: str | None = None
    species_default: str | None = "Rat"
    strain_default: str | None = "Wistar"
    start_date: date | None = None
    end_date: date | None = None
    status: str = "Active"
    detected_disease: str | None = None
    evaluation_parameters: list[EvaluationParameterDef] = []
    groups: list[GroupCreate] = []


class ProjectUpdate(BaseModel):
    title: str | None = None
    objectives: str | None = None
    pi_name: str | None = None
    researcher_name: str | None = None
    institution: str | None = None
    department: str | None = None
    iaec_reference: str | None = None
    species_default: str | None = None
    strain_default: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str | None = None
    detected_disease: str | None = None
    evaluation_parameters: list[EvaluationParameterDef] | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    objectives: str | None = None
    pi_name: str
    researcher_name: str | None = None
    institution: str | None = None
    department: str | None = None
    iaec_reference: str | None = None
    species_default: str | None = None
    strain_default: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str
    is_demo: bool
    detected_disease: str | None = None
    evaluation_parameters_json: list[dict[str, Any]] | None = None
    created_at: datetime
    updated_at: datetime
    groups: list[GroupOut] = []
    # Sharing / access metadata
    access_level: str = "owner"  # owner | edit | view
    is_shared: bool = False
    owner_name: str | None = None
    owner_email: str | None = None


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    module: str = "General"
    due_date: date | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    title: str
    module: str
    due_date: date | None = None
    status: str
    created_at: datetime


# --- Sample Size ---
class SampleSizeCalcRequest(BaseModel):
    test_type: Literal["independent_t", "paired_t", "one_sample_t", "one_way_anova", "two_way_anova"]
    mode: Literal["a_priori", "power", "sensitivity"] = "a_priori"
    effect_size: float | None = Field(default=None, gt=0)
    n_per_group: int | None = Field(default=None, ge=2)
    alpha: float = Field(default=0.05, gt=0, lt=1)
    power: float = Field(default=0.80, gt=0.05, lt=0.9999)
    tails: Literal["two", "one"] = "two"
    num_groups: int = Field(default=4, ge=2, le=50)
    allocation_ratio: float = Field(default=1.0, gt=0, le=20)
    attrition_rate: float = Field(default=0.0, ge=0.0, lt=0.8)
    factor_a_levels: int = Field(default=2, ge=2, le=10)
    factor_b_levels: int = Field(default=2, ge=2, le=10)
    two_way_effect: Literal["main_a", "main_b", "interaction"] = "interaction"
    experimental_unit: Literal["individual_animal", "cage", "other"] = "individual_animal"
    animals_per_cage: int = Field(default=1, ge=1, le=20)


class EffectSizeHelperRequest(BaseModel):
    kind: Literal["two_groups", "paired", "anova"]
    mean1: float | None = None
    mean2: float | None = None
    sd1: float | None = None
    sd2: float | None = None
    n1: int = 10
    n2: int = 10
    mean_diff: float | None = None
    sd_diff: float | None = None
    correlation: float = 0.5
    group_means: list[float] | None = None
    sd_within: float | None = None


class JustificationRequest(BaseModel):
    parameters: SampleSizeCalcRequest
    primary_outcome: str = Field(..., min_length=2)
    effect_size_source: str = Field(..., min_length=2)
    study_title: str | None = None


class SampleSizeSaveRequest(BaseModel):
    project_id: int | None = None
    title: str = Field(..., min_length=2, max_length=255)
    primary_outcome: str | None = None
    effect_size_source: str | None = None
    parameters: SampleSizeCalcRequest
    justification_text: str | None = None
    apply_to_project_groups: bool = False


# --- Subjects ---
class SubjectCreate(BaseModel):
    animal_id: str = Field(..., min_length=1, max_length=80)
    species: str = Field(..., min_length=1, max_length=100)
    strain: str = Field(..., min_length=1, max_length=100)
    sex: str = Field(..., min_length=1, max_length=24)
    age_value: float | None = Field(default=None, ge=0)
    age_unit: str = "weeks"
    baseline_weight_g: float = Field(..., gt=0)
    latest_weight_g: float | None = Field(default=None, gt=0)
    cage_number: str | None = None
    group_id: int | None = None
    acclimatization_date: date | None = None
    health_status: str = "Healthy"
    treatment_status: str = "Active"
    remarks: str | None = None


class SubjectUpdate(BaseModel):
    animal_id: str | None = None
    species: str | None = None
    strain: str | None = None
    sex: str | None = None
    age_value: float | None = Field(default=None, ge=0)
    age_unit: str | None = None
    baseline_weight_g: float | None = Field(default=None, gt=0)
    latest_weight_g: float | None = Field(default=None, gt=0)
    cage_number: str | None = None
    group_id: int | None = None
    acclimatization_date: date | None = None
    health_status: str | None = None
    treatment_status: str | None = None
    is_dropped_out: bool | None = None
    dropout_reason: str | None = None
    is_deceased: bool | None = None
    mortality_date: date | None = None
    mortality_cause: str | None = None
    remarks: str | None = None


class BodyWeightCreate(BaseModel):
    weight_g: float = Field(..., gt=0)
    notes: str | None = None


class ObservationCreate(BaseModel):
    observation_type: Literal["daily", "adverse", "humane_endpoint", "dropout", "mortality"]
    severity: Literal["Low", "Moderate", "High", "Critical"] = "Low"
    description: str = Field(..., min_length=2)
    action_taken: str | None = None


# --- Randomization ---
class RandomizationRunRequest(BaseModel):
    project_id: int
    name: str = Field(..., min_length=2, max_length=200)
    method: Literal["simple", "block", "weight_stratified", "sex_stratified"]
    seed: int = Field(..., ge=0, le=2_147_483_647)
    block_size: int | None = Field(default=None, ge=2)
    master_key_password: str = Field(..., min_length=6, max_length=128)


class UnblindRequest(BaseModel):
    master_key_password: str = Field(..., min_length=6)
    reason: str = Field(..., min_length=4)


# --- Dosing ---
class DosePlanCreate(BaseModel):
    project_id: int
    group_id: int
    drug_name: str = Field(..., min_length=1, max_length=200)
    prescribed_dose: float = Field(..., ge=0)
    dose_unit: Literal["mg/kg", "µg/kg"] = "mg/kg"
    concentration: float | None = Field(default=None, ge=0)
    concentration_unit: Literal["mg/mL", "µg/mL", "g/mL"] = "mg/mL"
    route: str = "Oral (p.o.)"
    frequency_per_day: int = Field(default=1, ge=1, le=12)
    duration_days: int = Field(default=14, ge=1, le=365)
    vehicle_type: str = "0.9% Normal Saline"
    max_volume_ml_per_kg: float = Field(default=10.0, gt=0, le=50)
    overage_percent: float = Field(default=10.0, ge=0, le=200)
    notes: str | None = None
    manual_weights_g: list[float] | None = None


class DilutionRequest(BaseModel):
    c1: float | None = None
    v1: float | None = None
    c2: float | None = None
    v2: float | None = None
    conc_unit: str = "mg/mL"
    vol_unit: str = "mL"


class UnitConvertRequest(BaseModel):
    value: float = Field(..., ge=0)
    from_unit: str
    to_unit: str


# --- Behavior ---
class AssayParameterSchema(BaseModel):
    key: str = Field(..., min_length=1, max_length=64)
    label: str = Field(..., min_length=1, max_length=120)
    type: Literal["state", "count"]
    shortcut: str | None = None
    mutex_group: str | None = None
    color: str = "#0f766e"


class BehavioralAssayCreate(BaseModel):
    project_id: int | None = None
    name: str = Field(..., min_length=2, max_length=160)
    code: str = Field(..., min_length=2, max_length=48)
    description: str | None = None
    default_duration_sec: int = Field(default=300, ge=10, le=7200)
    parameters: list[AssayParameterSchema] = Field(..., min_length=1)


class BehavioralEventIn(BaseModel):
    event_key: str
    event_label: str
    event_type: Literal["state", "count"]
    start_time_sec: float = Field(..., ge=0)
    end_time_sec: float = Field(..., ge=0)
    duration_sec: float = Field(default=0.0, ge=0)


class BehavioralSessionCreate(BaseModel):
    project_id: int
    assay_id: int
    subject_id: int | None = None
    duration_sec: float = Field(..., gt=0)
    elapsed_sec: float = Field(..., ge=0)
    notes: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    events: list[BehavioralEventIn] = []


class BehavioralEventAmendRequest(BaseModel):
    start_time_sec: float | None = Field(default=None, ge=0)
    end_time_sec: float | None = Field(default=None, ge=0)
    is_deleted: bool | None = None
    reason: str = Field(..., min_length=3)
