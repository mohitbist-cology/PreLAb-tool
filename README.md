# PreLab Toolkit — Preclinical Research Management System (PRMS)

**Tagline:** *From Experimental Planning to Data Collection.*  
**Version:** `1.0.0`

PreLab Toolkit is a full-stack, scientifically validated preclinical research management platform built for M.Pharm students, PhD scholars, pharmacologists, toxicologists, academic research institutions, animal house facilities, and pharmaceutical research laboratories.
Developed by Mr.Mohit Bisht an PG Research Scholor (Pharmacology) at Uttaranchal Institute of Pharmaceutical Sciences, Uttaranchal University, Dehradun

---

## Core Modules

1. **Sample Size & Power Calculator** — Exact noncentral *t* and *F* calculations (cross-checked against `statsmodels` and `SciPy`) for Independent t-test, Paired t-test, One-sample t-test, One-way ANOVA, and Two-way Factorial ANOVA. Includes *a priori*, *power*, and *sensitivity* modes, effect size helper, interactive power curves, study design comparisons, attrition adjustment, experimental unit transparency, PDF reports, and an IAEC/IACUC sample size justification draft generator (strictly requiring researcher-verified effect size sources).
2. **Subject Manager & Randomization / Blinding** — Complete animal profile registry, manual & bulk CSV/Excel import, downloadable templates, daily body weight tracking (synced automatically to dosing), clinical/adverse/dropout/mortality/humane endpoint records, reproducible PCG64 seeded randomization (`simple`, `block`, `weight_stratified`, `sex_stratified`), descriptive baseline balance & pairwise SMD charts, coded cage cards PDF, and PBKDF2-HMAC-SHA256 + Fernet encrypted master decode keys with PI-only password-gated unblinding logged in the audit trail.
3. **Dose Calculation Engine** — Unit conversions (`mg`, `g`, `kg`, `µg`, `mg/kg`, `µg/kg`, `mL`, `µL`, `mg/mL`), individual & group drug requirements (per admin, per day, entire study), separately displayed preparation overage, vehicle/administration volume calculations, default `10 mL/kg` configurable ceiling with prominent red warning & `NOT APPROVED FOR ADMINISTRATION` flag (never reduces prescribed doses automatically), minimum required concentration calculator, stock & $C_1V_1=C_2V_2$ dilution solver, and Excel/PDF daily dosing worksheets.
4. **Behavioral Arena Multi-Timer** — Touchscreen-friendly real-time scoring for OFT, EPM, FST, TST, Light–Dark Box, Y-Maze, Novel Object Recognition, Rotarod, and custom user-defined assays. Supports mutually exclusive states, independent simultaneous events, frequency counters, keyboard shortcuts (`Space` + `1–5`), fullscreen arena mode, Web Audio cues, automatic `localStorage` session recovery, non-destructive event amendments (original log preserved), and Long/Wide CSV & Excel exports.

---

## Quick Start (Local Development)

### Prerequisites
- Python 3.11+ (or [`uv`](https://docs.astral.sh/uv/))
- Node.js 20+ (LTS)

### Option A: One-Click Windows Launch
```powershell
.\start.ps1
```

### Option B: Manual Startup

**Backend (FastAPI + SQLite local fallback):**
```powershell
cd backend
uv venv --python 3.12
uv pip install -e ".[dev]"
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/health`

**Frontend (React + TypeScript + Vite + Tailwind):**
```powershell
cd frontend
npm install
npm run dev
```
- Web Application: `http://localhost:5173`

### Option C: Production Deployment (Docker + PostgreSQL)
```bash
docker compose up --build -d
```
- Web UI: `http://localhost:8080`
- Backend API: `http://localhost:8000/docs`

---

## Simulated Demo Accounts

The application seeds a clearly labeled **`[SIMULATED DEMO DATA]`** evaluation study on first launch:

| Role | Email | Password | Permissions |
|---|---|---|---|
| **Principal Investigator (PI)** | `pi@prelab.demo` | `prelab123` | Full access, project deletion, authorized unblinding |
| **Researcher** | `researcher@prelab.demo` | `prelab123` | Create studies, manage subjects, randomization, dosing |
| **Observer** | `observer@prelab.demo` | `prelab123` | Blinded view only; behavioral scoring & observations |

- **Demo Randomization Master Key Password:** `demo-master-key`

---

## Running Automated Scientific Validation Tests

```powershell
cd backend
.\.venv\Scripts\pytest -v
```

Validates statistical power & sample size against `statsmodels`, effect size helpers, IAEC source gating, randomization seed reproducibility & sex balance, Fernet encryption & wrong-password rejection, unit conversions, exact dosing (including 180 g × 400 mg/kg = 72 mg), volume threshold safety gates, $C_1V_1 = C_2V_2$ dilutions, behavioral summary metrics, RBAC blinding isolation, exports, and non-destructive event amendments.

---

## Data Integrity & Compliance Notice

PreLab Toolkit is designed around **ALCOA+** data integrity principles (Attributable, Legible, Contemporaneous, Original, Accurate, Complete, Consistent, Enduring, Available). It does **not** claim formal GLP, 21 CFR Part 11, or regulatory validation without independent institutional computer-system validation. All demonstration records are explicitly tagged `[SIMULATED DEMO DATA]`.
