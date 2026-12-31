from __future__ import annotations

import re
from typing import Any

# Curated preclinical evaluation parameter presets grounded in:
# - Real IAEC Form B proposals (T2DM/DPP-4, MASLD, Liver Fibrosis, Stress/Neuro-reproductive,
#   IBS-D, Psoriasis, Diabetic Wound Healing, Parkinson's, OECD 425/407 Oral Toxicity)
# - Standard PubMed preclinical literature (PCOS, Alzheimer's, Arthritis, Nephrotoxicity,
#   Peptic Ulcer, Hypertension)

def _p(
    key: str,
    label: str,
    unit: str,
    category: str,
    input_type: str = "numeric",
    timepoints: list[int] | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "unit": unit,
        "category": category,
        "input_type": input_type,  # "numeric" | "text" | "ogtt"
        "timepoints": timepoints or [],
    }


DISEASE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "t2dm",
        "short_label": "T2DM",
        "name": "Type 2 Diabetes Mellitus (T2DM)",
        "keywords": [
            "t2dm", "type 2 diabetes", "type-2 diabetes", "diabetes", "diabetic",
            "antidiabetic", "anti-diabetic", "dpp-4", "dpp4", "dpp 4", "stz",
            "streptozotocin", "hyperglycemia", "hyperglycemic", "alloxan", "glp-1",
            "insulin resistance", "glycemic",
        ],
        "source": "Form B (HFD/STZ T2DM DPP-4 study) & PubMed",
        "parameters": [
            _p("fbg", "Fasting Blood Glucose (FBG)", "mg/dL", "Glycemic"),
            _p("ogtt", "OGTT (Oral Glucose Tolerance Test)", "mg/dL", "Glycemic", input_type="ogtt", timepoints=[0, 30, 60, 90, 120]),
            _p("hba1c", "HbA1c", "%", "Glycemic"),
            _p("serum_insulin", "Fasting / Serum Insulin (FI)", "µIU/mL", "Hormonal"),
            _p("homa_ir", "HOMA-IR (Auto: FBG×FI÷405)", "index", "Glycemic"),
            _p("active_glp1", "Active GLP-1", "pg/mL", "Incretin / ELISA"),
            _p("dpp4_activity", "Serum DPP-4 Activity", "U/L", "Enzyme"),
            _p("tc", "Total Cholesterol (TC)", "mg/dL", "Lipid Profile"),
            _p("tg", "Triglycerides (TG)", "mg/dL", "Lipid Profile"),
            _p("hdl", "HDL-C", "mg/dL", "Lipid Profile"),
            _p("ldl", "LDL-C", "mg/dL", "Lipid Profile"),
            _p("pancreas_score", "Pancreas Histopathology Score", "score", "Histopathology"),
        ],
    },
    {
        "id": "masld",
        "short_label": "MASLD",
        "name": "MASLD / NAFLD (Fatty Liver Disease)",
        "keywords": [
            "masld", "nafld", "nash", "mash", "steatotic", "steatosis",
            "fatty liver", "hepatoprotective", "metabolic dysfunction-associated",
        ],
        "source": "Form B (MASLD HFD+Fructose studies) & PubMed",
        "parameters": [
            _p("alt", "ALT (SGPT)", "U/L", "Liver Function"),
            _p("ast", "AST (SGOT)", "U/L", "Liver Function"),
            _p("alp", "ALP", "U/L", "Liver Function"),
            _p("tc", "Total Cholesterol (TC)", "mg/dL", "Lipid Profile"),
            _p("tg", "Triglycerides (TG)", "mg/dL", "Lipid Profile"),
            _p("hdl", "HDL-C", "mg/dL", "Lipid Profile"),
            _p("ldl", "LDL-C", "mg/dL", "Lipid Profile"),
            _p("fbg", "Fasting Blood Glucose", "mg/dL", "Glycemic"),
            _p("liver_weight", "Liver Weight", "g", "Organ Weight"),
            _p("liver_index", "Liver Index", "% BW", "Organ Weight"),
            _p("tnf_alpha", "TNF-α (ELISA)", "pg/mL", "Inflammatory"),
            _p("il6", "IL-6 (ELISA)", "pg/mL", "Inflammatory"),
            _p("il1b", "IL-1β (ELISA)", "pg/mL", "Inflammatory"),
            _p("mda", "Liver MDA", "nmol/mg", "Oxidative Stress"),
            _p("sod", "SOD", "U/mg", "Oxidative Stress"),
            _p("gsh", "GSH", "µmol/mg", "Oxidative Stress"),
            _p("he_steatosis", "H&E Steatosis / Inflammation Score", "score", "Histopathology"),
            _p("ppar_alpha", "PPARα (qRT-PCR)", "fold change", "Molecular"),
            _p("cpt1a", "CPT1A (qRT-PCR)", "fold change", "Molecular"),
        ],
    },
    {
        "id": "liver_fibrosis",
        "short_label": "Liver Fibrosis",
        "name": "Liver Fibrosis / Hepatotoxicity",
        "keywords": ["liver fibrosis", "antifibrotic", "fibrosis", "cirrhosis", "thioacetamide", "ccl4", "carbon tetrachloride", "hepatotoxic"],
        "source": "Form B (Thioacetamide Liver Fibrosis study)",
        "parameters": [
            _p("alt", "ALT (SGPT)", "U/L", "Liver Function"),
            _p("ast", "AST (SGOT)", "U/L", "Liver Function"),
            _p("alp", "ALP", "U/L", "Liver Function"),
            _p("total_bilirubin", "Total Bilirubin", "mg/dL", "Liver Function"),
            _p("mda", "Liver MDA", "nmol/mg", "Oxidative Stress"),
            _p("gsh", "Liver GSH", "µmol/mg", "Oxidative Stress"),
            _p("sod", "Liver SOD", "U/mg", "Oxidative Stress"),
            _p("hydroxyproline", "Hydroxyproline (Collagen)", "µg/g", "Fibrosis"),
            _p("liver_weight", "Liver Weight", "g", "Organ Weight"),
            _p("liver_index", "Liver Index", "% BW", "Organ Weight"),
            _p("ishak_stage", "Ishak Fibrosis Stage (0–6)", "score", "Histopathology"),
            _p("tgf_beta1", "TGF-β1 (RT-qPCR)", "fold change", "Molecular"),
            _p("alpha_sma", "α-SMA (RT-qPCR)", "fold change", "Molecular"),
        ],
    },
    {
        "id": "pcos",
        "short_label": "PCOS",
        "name": "Polycystic Ovary Syndrome (PCOS)",
        "keywords": ["pcos", "polycystic ovary", "polycystic ovarian", "letrozole", "hyperandrogen", "ovarian cyst"],
        "source": "PubMed (Letrozole-induced PCOS rat model)",
        "parameters": [
            _p("lh", "Luteinizing Hormone (LH)", "mIU/mL", "Hormonal"),
            _p("fsh", "Follicle-Stimulating Hormone (FSH)", "mIU/mL", "Hormonal"),
            _p("lh_fsh_ratio", "LH / FSH Ratio", "ratio", "Hormonal"),
            _p("estradiol", "Estradiol (E2)", "pg/mL", "Hormonal"),
            _p("testosterone", "Testosterone", "ng/mL", "Hormonal"),
            _p("progesterone", "Progesterone", "ng/mL", "Hormonal"),
            _p("estrous_cycle", "Estrous Cycle Phase", "phase", "Reproductive", input_type="text"),
            _p("ovarian_weight", "Ovarian Weight", "mg", "Organ Weight"),
            _p("cystic_follicles", "Cystic Follicle Count", "count", "Histopathology"),
            _p("corpora_lutea", "Corpora Lutea Count", "count", "Histopathology"),
            _p("fbg", "Fasting Blood Glucose", "mg/dL", "Glycemic"),
            _p("homa_ir", "HOMA-IR", "index", "Glycemic"),
        ],
    },
    {
        "id": "parkinsons",
        "short_label": "Parkinson's",
        "name": "Parkinson's Disease / Parkinsonism",
        "keywords": ["parkinson", "parkinsonism", "dopamine", "mncl2", "manganese", "rotenone", "mptp", "6-ohda", "haloperidol", "catalepsy"],
        "source": "Form B (MnCl2 Parkinsonism study) & PubMed",
        "parameters": [
            _p("rotarod", "Rotarod Latency to Fall", "sec", "Behavioral"),
            _p("grip_strength", "Grip Strength", "g", "Behavioral"),
            _p("catalepsy", "Bar Catalepsy Latency", "sec", "Behavioral"),
            _p("oft_crossings", "Open Field Line Crossings", "count", "Behavioral"),
            _p("oft_rearings", "Open Field Rearings", "count", "Behavioral"),
            _p("dopamine", "Striatal Dopamine (HPLC)", "ng/g", "Neurochemical"),
            _p("dopac", "DOPAC (HPLC)", "ng/g", "Neurochemical"),
            _p("hva", "HVA (HPLC)", "ng/g", "Neurochemical"),
            _p("tnf_alpha", "TNF-α (ELISA)", "pg/mL", "Inflammatory"),
            _p("il6", "IL-6 (ELISA)", "pg/mL", "Inflammatory"),
            _p("th_neurons", "TH+ Neuron Count", "count", "Histopathology"),
        ],
    },
    {
        "id": "stress_neuro",
        "short_label": "Stress / Neuro",
        "name": "Stress / Neuro-Reproductive Disorder",
        "keywords": ["neuro-reproductive", "stress paradigm", "chronic stress", "corticosterone", "anxiety", "depression", "antidepressant"],
        "source": "Form B (Asparagus racemosus Stress study)",
        "parameters": [
            _p("corticosterone", "Plasma Corticosterone", "ng/mL", "Hormonal"),
            _p("fsh", "Serum FSH", "mIU/mL", "Hormonal"),
            _p("estradiol", "17β-Estradiol", "pg/mL", "Hormonal"),
            _p("brain_gsh", "Brain GSH", "µmol/mg", "Oxidative Stress"),
            _p("ovarian_gsh", "Ovarian GSH", "µmol/mg", "Oxidative Stress"),
            _p("brain_cat", "Brain Catalase (CAT)", "U/mg", "Oxidative Stress"),
            _p("ovarian_cat", "Ovarian Catalase (CAT)", "U/mg", "Oxidative Stress"),
            _p("ovarian_histo", "Ovarian Histopathology Score", "score", "Histopathology"),
        ],
    },
    {
        "id": "ibs",
        "short_label": "IBS-D",
        "name": "Irritable Bowel Syndrome (IBS-D) / Colitis",
        "keywords": ["ibs", "ibs-d", "irritable bowel", "diarrhoea", "diarrhea", "colitis", "water avoidance"],
        "source": "Form B (Water Avoidance Stress IBS-D study)",
        "parameters": [
            _p("faecal_count", "Faecal Pellet Count", "count", "GI Clinical"),
            _p("faecal_wet", "Faecal Wet Weight", "g", "GI Clinical"),
            _p("faecal_dry", "Faecal Dry Weight", "g", "GI Clinical"),
            _p("faecal_water", "Faecal Water Content", "%", "GI Clinical"),
            _p("food_intake", "Food Intake", "g", "Clinical"),
            _p("water_intake", "Water Intake", "mL", "Clinical"),
            _p("colon_histo", "Distal Colon H&E Score", "score", "Histopathology"),
        ],
    },
    {
        "id": "psoriasis",
        "short_label": "Psoriasis",
        "name": "Psoriasis / Skin Inflammation",
        "keywords": ["psoriasis", "imiquimod", "imq", "pasi", "dermatitis", "cutaneous inflammation"],
        "source": "Form B (IMQ-induced Psoriasis study)",
        "parameters": [
            _p("pasi_erythema", "PASI — Erythema (0–4)", "score", "Clinical Scoring"),
            _p("pasi_scale", "PASI — Desquamation (0–4)", "score", "Clinical Scoring"),
            _p("pasi_thick", "PASI — Induration (0–4)", "score", "Clinical Scoring"),
            _p("pasi_total", "Total PASI Score (0–12)", "score", "Clinical Scoring"),
            _p("scratching", "Scratching Frequency", "count", "Behavioral"),
            _p("il17a", "IL-17A", "pg/mL", "Inflammatory"),
            _p("tnf_alpha", "TNF-α", "pg/mL", "Inflammatory"),
            _p("il23", "IL-23", "pg/mL", "Inflammatory"),
            _p("mda", "MDA", "nmol/mg", "Oxidative Stress"),
            _p("sod", "SOD", "U/mg", "Oxidative Stress"),
            _p("gsh", "GSH", "µmol/mg", "Oxidative Stress"),
            _p("cat", "Catalase (CAT)", "U/mg", "Oxidative Stress"),
            _p("no", "Nitric Oxide (NO)", "µM", "Oxidative Stress"),
            _p("spleen_index", "Spleen Index", "% BW", "Organ Weight"),
            _p("epidermal_thick", "Epidermal Thickness", "µm", "Histopathology"),
            _p("ki67", "Ki-67 Positive Index", "%", "IHC"),
        ],
    },
    {
        "id": "wound_healing",
        "short_label": "Wound Healing",
        "name": "Wound Healing (Excision / Diabetic)",
        "keywords": ["wound healing", "wound", "epithelialization", "excision", "incision", "burn healing"],
        "source": "Form B (Diabetic Wound Healing study)",
        "parameters": [
            _p("wound_contraction", "Wound Contraction", "%", "Planimetry"),
            _p("wound_area", "Wound Area", "mm²", "Planimetry"),
            _p("epithel_period", "Epithelialization Period", "days", "Clinical"),
            _p("fbg", "Fasting Blood Glucose", "mg/dL", "Glycemic"),
            _p("hydroxyproline", "Granulation Hydroxyproline", "mg/g", "Biochemical"),
            _p("hexosamine", "Hexosamine", "mg/g", "Biochemical"),
            _p("sod", "SOD", "U/mg", "Oxidative Stress"),
            _p("cat", "Catalase (CAT)", "U/mg", "Oxidative Stress"),
            _p("gsh", "GSH", "µmol/mg", "Oxidative Stress"),
            _p("mda", "MDA", "nmol/mg", "Oxidative Stress"),
            _p("tnf_alpha", "TNF-α (ELISA)", "pg/mL", "Inflammatory"),
            _p("il6", "IL-6 (ELISA)", "pg/mL", "Inflammatory"),
        ],
    },
    {
        "id": "toxicity_oecd",
        "short_label": "Toxicity",
        "name": "Oral Toxicity (OECD 425 / 407)",
        "keywords": ["oral toxicity", "toxicity", "oecd", "425", "407", "423", "ld50", "subacute", "acute oral"],
        "source": "Form B (OECD 425 & 407 Oral Toxicity study)",
        "parameters": [
            _p("hb", "Haemoglobin (Hb)", "g/dL", "Haematology"),
            _p("rbc", "RBC Count", "×10⁶/µL", "Haematology"),
            _p("wbc", "Total WBC Count", "×10³/µL", "Haematology"),
            _p("platelets", "Platelet Count", "×10³/µL", "Haematology"),
            _p("clotting_time", "Clotting Time", "sec", "Haematology"),
            _p("alt", "ALT", "U/L", "Biochemistry"),
            _p("ast", "AST", "U/L", "Biochemistry"),
            _p("alp", "ALP", "U/L", "Biochemistry"),
            _p("creatinine", "Creatinine", "mg/dL", "Renal"),
            _p("bun", "BUN", "mg/dL", "Renal"),
            _p("food_intake", "Food Consumption", "g", "Clinical"),
            _p("water_intake", "Water Consumption", "mL", "Clinical"),
            _p("grip_strength", "Grip Strength (FOB)", "g", "Neurobehavior"),
            _p("motor_activity", "Motor Activity (FOB)", "counts", "Neurobehavior"),
            _p("rel_organ_wt", "Relative Organ Weight", "% BW", "Organ Weight"),
        ],
    },
    {
        "id": "alzheimers",
        "short_label": "Alzheimer's",
        "name": "Alzheimer's Disease / Dementia",
        "keywords": ["alzheimer", "dementia", "amnesia", "scopolamine", "colchicine", "amyloid", "cognitive", "memory"],
        "source": "PubMed (Preclinical Alzheimer's / Amnesia models)",
        "parameters": [
            _p("mwm_latency", "MWM Escape Latency", "sec", "Behavioral"),
            _p("mwm_quadrant", "MWM Target Quadrant Time", "sec", "Behavioral"),
            _p("ache", "AChE Activity", "U/mg", "Neurochemical"),
            _p("sod", "SOD", "U/mg", "Oxidative Stress"),
            _p("cat", "Catalase (CAT)", "U/mg", "Oxidative Stress"),
            _p("gsh", "GSH", "µmol/mg", "Oxidative Stress"),
            _p("mda", "MDA", "nmol/mg", "Oxidative Stress"),
            _p("tnf_alpha", "TNF-α", "pg/mL", "Inflammatory"),
            _p("il1b", "IL-1β", "pg/mL", "Inflammatory"),
            _p("amyloid_beta", "Amyloid-β / Tau", "pg/mL", "Molecular"),
            _p("hippo_score", "Hippocampal Neuronal Score", "score", "Histopathology"),
        ],
    },
    {
        "id": "arthritis",
        "short_label": "Arthritis",
        "name": "Arthritis / Inflammation",
        "keywords": ["arthritis", "anti-inflammatory", "paw edema", "carrageenan", "fca", "freund", "rheumatoid"],
        "source": "PubMed (FCA / Carrageenan Arthritis models)",
        "parameters": [
            _p("paw_volume", "Paw Volume", "mL", "Physical"),
            _p("edema_inhib", "Paw Edema Inhibition", "%", "Physical"),
            _p("arthritis_score", "Arthritis Clinical Score", "score", "Clinical"),
            _p("pain_threshold", "Pain Threshold", "g", "Functional"),
            _p("tnf_alpha", "TNF-α", "pg/mL", "Inflammatory"),
            _p("il6", "IL-6", "pg/mL", "Inflammatory"),
            _p("il1b", "IL-1β", "pg/mL", "Inflammatory"),
            _p("pge2", "PGE₂", "pg/mL", "Inflammatory"),
            _p("crp", "CRP", "mg/L", "Inflammatory"),
            _p("rf", "Rheumatoid Factor", "IU/mL", "Immunology"),
            _p("joint_histo", "Ankle Joint H&E Score", "score", "Histopathology"),
        ],
    },
    {
        "id": "nephrotoxicity",
        "short_label": "Nephrotoxicity",
        "name": "Nephrotoxicity / Renal Injury",
        "keywords": ["nephrotoxic", "nephro", "renal", "kidney", "cisplatin", "gentamicin", "doxorubicin", "ckd", "aki"],
        "source": "PubMed (Cisplatin / Gentamicin Nephrotoxicity models)",
        "parameters": [
            _p("creatinine", "Serum Creatinine", "mg/dL", "Renal Function"),
            _p("bun", "Blood Urea Nitrogen (BUN)", "mg/dL", "Renal Function"),
            _p("urea", "Serum Urea", "mg/dL", "Renal Function"),
            _p("urine_protein", "Urine Protein / Albumin", "mg/24h", "Urinalysis"),
            _p("kidney_weight", "Kidney Weight", "g", "Organ Weight"),
            _p("kidney_index", "Kidney Index", "% BW", "Organ Weight"),
            _p("mda", "Renal MDA", "nmol/mg", "Oxidative Stress"),
            _p("gsh", "Renal GSH", "µmol/mg", "Oxidative Stress"),
            _p("sod", "Renal SOD", "U/mg", "Oxidative Stress"),
            _p("tubular_score", "Tubular Necrosis Score", "score", "Histopathology"),
        ],
    },
    {
        "id": "peptic_ulcer",
        "short_label": "Peptic Ulcer",
        "name": "Peptic Ulcer / Gastroprotective",
        "keywords": ["peptic ulcer", "ulcer", "gastroprotect", "pyloric ligation", "indomethacin", "gastric"],
        "source": "PubMed (Ethanol / Pyloric Ligation Ulcer models)",
        "parameters": [
            _p("ulcer_index", "Ulcer Index", "score", "Macroscopic"),
            _p("ulcer_inhib", "% Ulcer Inhibition", "%", "Macroscopic"),
            _p("gastric_vol", "Gastric Juice Volume", "mL", "Gastric Juice"),
            _p("gastric_ph", "Gastric pH", "pH", "Gastric Juice"),
            _p("free_acidity", "Free Acidity", "mEq/L", "Gastric Juice"),
            _p("total_acidity", "Total Acidity", "mEq/L", "Gastric Juice"),
            _p("mucin", "Mucin Content", "mg/g", "Cytoprotective"),
            _p("pge2", "PGE₂", "pg/mL", "Cytoprotective"),
            _p("mda", "Gastric MDA", "nmol/mg", "Oxidative Stress"),
            _p("sod", "Gastric SOD", "U/mg", "Oxidative Stress"),
        ],
    },
    {
        "id": "hypertension",
        "short_label": "Hypertension",
        "name": "Hypertension / Cardiovascular",
        "keywords": ["hypertension", "hypertensive", "blood pressure", "l-name", "doca", "cardioprotect", "shr"],
        "source": "PubMed (L-NAME / SHR / DOCA-salt Hypertension models)",
        "parameters": [
            _p("sbp", "Systolic Blood Pressure (SBP)", "mmHg", "Hemodynamic"),
            _p("dbp", "Diastolic Blood Pressure (DBP)", "mmHg", "Hemodynamic"),
            _p("map", "Mean Arterial Pressure (MAP)", "mmHg", "Hemodynamic"),
            _p("heart_rate", "Heart Rate", "bpm", "Hemodynamic"),
            _p("heart_index", "Heart Weight Index", "% BW", "Organ Weight"),
            _p("no", "Nitric Oxide (NO)", "µM", "Vascular"),
            _p("creatinine", "Serum Creatinine", "mg/dL", "Renal"),
            _p("bun", "BUN", "mg/dL", "Renal"),
            _p("cardiac_fibrosis", "Cardiac Fibrosis Score", "score", "Histopathology"),
        ],
    },
]


def detect_diseases_from_title(title: str) -> list[dict[str, Any]]:
    """Detect all matching preclinical disease models in a study title (word/phrase aware)."""
    low = (title or "").lower()
    if not low.strip():
        return []
    matches: list[tuple[int, dict[str, Any]]] = []
    for entry in DISEASE_CATALOG:
        score = 0
        for kw in entry["keywords"]:
            pat = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
            if re.search(pat, low):
                score += len(kw)
        if score > 0:
            matches.append((score, entry))
    matches.sort(key=lambda x: x[0], reverse=True)
    return [m[1] for m in matches]


def compute_trapezoidal_auc(timepoint_values: dict[str, float]) -> float | None:
    """Compute incremental/total OGTT trapezoidal Area Under Curve (mg·min/dL)."""
    pts: list[tuple[float, float]] = []
    for k, v in (timepoint_values or {}).items():
        if v is None or v == "":
            continue
        try:
            pts.append((float(k), float(v)))
        except (ValueError, TypeError):
            continue
    if len(pts) < 2:
        return None
    pts.sort(key=lambda x: x[0])
    auc = 0.0
    for (t0, y0), (t1, y1) in zip(pts, pts[1:]):
        auc += ((y0 + y1) / 2.0) * (t1 - t0)
    return round(auc, 2)
