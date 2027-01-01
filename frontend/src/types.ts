export type UserRole = 'PI' | 'Researcher' | 'Observer';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  institution?: string | null;
  department?: string | null;
  created_at: string;
}

export interface ExperimentalGroup {
  id: number;
  project_id: number;
  name: string;
  code: string;
  blinded_code?: string | null;
  description?: string | null;
  target_sample_size: number;
  color: string;
  sort_order: number;
}

export interface EvaluationParameterDef {
  key: string;
  label: string;
  unit: string;
  category: string;
  input_type: 'numeric' | 'text' | 'ogtt';
  timepoints?: number[];
}

export interface Project {
  id: number;
  title: string;
  objectives?: string | null;
  pi_name: string;
  researcher_name?: string | null;
  institution?: string | null;
  department?: string | null;
  iaec_reference?: string | null;
  species_default?: string | null;
  strain_default?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  status: string;
  is_demo: boolean;
  detected_disease?: string | null;
  evaluation_parameters_json?: EvaluationParameterDef[] | null;
  created_at: string;
  updated_at: string;
  groups: ExperimentalGroup[];
  access_level?: 'owner' | 'edit' | 'view';
  is_shared?: boolean;
  owner_name?: string | null;
  owner_email?: string | null;
}

export interface ProjectInvitation {
  id: number;
  project_id: number;
  project_title: string;
  invited_by_name: string;
  invited_by_email: string;
  permission: 'view' | 'edit';
  created_at?: string | null;
}

export interface Subject {
  id: number;
  project_id: number;
  animal_id: string;
  blinded_code?: string | null;
  species: string;
  strain: string;
  sex: string;
  age_value?: number | null;
  age_unit: string;
  baseline_weight_g: number;
  latest_weight_g: number;
  cage_number?: string | null;
  group_id?: number | null;
  group_name?: string | null;
  group_code?: string | null;
  blinded_group_code?: string | null;
  acclimatization_date?: string | null;
  health_status: string;
  treatment_status: string;
  is_dropped_out: boolean;
  dropout_reason?: string | null;
  is_deceased: boolean;
  mortality_date?: string | null;
  mortality_cause?: string | null;
  remarks?: string | null;
}

export interface DashboardOverview {
  metrics: {
    active_projects: number;
    total_projects: number;
    registered_animals: number;
    active_animals: number;
    experimental_groups: number;
    completed_behavioral_sessions: number;
    pending_tasks: number;
    sample_size_calculations: number;
    randomization_runs: number;
    dose_safety_alerts: number;
  };
  group_distribution: { name: string; code: string; enrolled: number; target: number; color: string }[];
  pending_task_list: { id: number; project_id: number; title: string; module: string; due_date?: string | null; status: string }[];
  recent_projects: { id: number; title: string; pi_name: string; status: string; is_demo: boolean; iaec_reference?: string | null; group_count: number }[];
}

export interface SampleSizeResult {
  mode: string;
  test_type: string;
  test_label: string;
  effect_metric: string;
  effect_size_used: number;
  effect_size_interpretation: string;
  alpha: number;
  target_power: number;
  tails: string;
  attrition_rate: number;
  experimental_unit: string;
  animals_per_cage?: number | null;
  min_sample_size_per_group: number;
  group_sizes: number[];
  total_experimental_units: number;
  total_animals_required?: number | null;
  attrition_adjusted_per_group: number;
  attrition_adjusted_group_sizes: number[];
  attrition_adjusted_total_units: number;
  attrition_adjusted_total_animals?: number | null;
  achieved_power: number;
  degrees_of_freedom: string;
  noncentrality_parameter: number;
  num_groups_or_cells: number;
  formula: string;
  assumptions: string[];
  limitations: string[];
  power_curve: { n_per_group: number; total_units: number; power: number }[];
  design_comparisons: {
    target_power: number;
    n_per_group: number;
    total_units: number;
    attrition_adjusted_per_group: number;
    attrition_adjusted_total: number;
    achieved_power: number;
  }[];
}

export interface AssayParameter {
  key: string;
  label: string;
  type: 'state' | 'count';
  shortcut?: string | null;
  mutex_group?: string | null;
  color: string;
}

export interface BehavioralAssay {
  id: number;
  name: string;
  code: string;
  description?: string | null;
  default_duration_sec: number;
  parameters: AssayParameter[];
  is_builtin: boolean;
}

export type NavRoute =
  | 'overview'
  | 'projects'
  | 'subjects'
  | 'weights'
  | 'evaluations'
  | 'sex-id'
  | 'randomization'
  | 'dosing'
  | 'behavior'
  | 'reports'
  | 'audit'
  | 'settings';
