from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.audit import record_audit
from app.models import (
    BehavioralAssay,
    BehavioralEvent,
    BehavioralSession,
    BodyWeightRecord,
    DosePlan,
    ExperimentalGroup,
    Project,
    ProjectTask,
    RandomizationAllocation,
    RandomizationRun,
    SampleSizeCalculation,
    Subject,
    User,
)
from app.security import encrypt_master_key, hash_password
from app.services.behavior import BUILTIN_ASSAYS, summarize_session_events
from app.services.dosing import calculate_dose_plan_summary
from app.services.randomization import run_randomization
from app.services.sample_size import calculate_sample_size, generate_iaec_justification


def seed_builtin_assays(db: Session) -> None:
    existing_codes = {a.code for a in db.query(BehavioralAssay).filter(BehavioralAssay.is_builtin.is_(True)).all()}
    for item in BUILTIN_ASSAYS:
        if item["code"] not in existing_codes:
            db.add(
                BehavioralAssay(
                    project_id=None,
                    name=item["name"],
                    code=item["code"],
                    description=item["description"],
                    default_duration_sec=item["default_duration_sec"],
                    parameters_json=item["parameters"],
                    is_builtin=True,
                )
            )
    db.commit()


def seed_demo_users_and_project(db: Session) -> Project:
    """Seed clearly labeled demo accounts and a [SIMULATED DEMO DATA] preclinical study."""
    pi_user = db.query(User).filter(User.email == "pi@prelab.demo").first()
    if not pi_user:
        pi_user = User(
            email="pi@prelab.demo",
            full_name="Dr. Ananya Sharma (Demo PI)",
            role="PI",
            institution="National Institute of Preclinical Pharmacology (Demo)",
            department="Department of Pharmacology & Toxicology",
            password_hash=hash_password("prelab123"),
        )
        db.add(pi_user)
        db.flush()

    researcher_user = db.query(User).filter(User.email == "researcher@prelab.demo").first()
    if not researcher_user:
        researcher_user = User(
            email="researcher@prelab.demo",
            full_name="Rohan Deshmukh (Demo Researcher)",
            role="Researcher",
            institution="National Institute of Preclinical Pharmacology (Demo)",
            department="Department of Pharmacology & Toxicology",
            password_hash=hash_password("prelab123"),
        )
        db.add(researcher_user)
        db.flush()

    observer_user = db.query(User).filter(User.email == "observer@prelab.demo").first()
    if not observer_user:
        observer_user = User(
            email="observer@prelab.demo",
            full_name="Priya Nair (Demo Observer)",
            role="Observer",
            institution="National Institute of Preclinical Pharmacology (Demo)",
            department="Behavioral Testing Core",
            password_hash=hash_password("prelab123"),
        )
        db.add(observer_user)
        db.flush()

    existing_demo = db.query(Project).filter(Project.is_demo.is_(True)).first()
    if existing_demo:
        db.commit()
        return existing_demo

    today = date.today()
    project = Project(
        title="[SIMULATED DEMO DATA] Neuroprotective Evaluation of Compound PLT-204 in Wistar Rats",
        objectives=(
            "Synthetic demonstration study illustrating PreLab Toolkit's integrated workflow: "
            "power analysis, weight-stratified randomization with encrypted blinding, dosing calculations, "
            "and behavioral observation logging. Do NOT use these simulated figures for real research."
        ),
        pi_name=pi_user.full_name,
        researcher_name=researcher_user.full_name,
        institution=pi_user.institution,
        department=pi_user.department,
        iaec_reference="DEMO-ONLY (Not an actual IAEC approval)",
        species_default="Rat",
        strain_default="Wistar",
        start_date=today - timedelta(days=7),
        end_date=today + timedelta(days=21),
        status="Active",
        is_demo=True,
        owner_id=pi_user.id,
    )
    db.add(project)
    db.flush()

    group_defs = [
        ("Vehicle Control", "VEH", "#64748b", 6, "0.9% Normal Saline (p.o.)"),
        ("Disease Model", "MOD", "#dc2626", 6, "Model induction + vehicle"),
        ("PLT-204 Low Dose", "LOW", "#0284c7", 6, "PLT-204 100 mg/kg (p.o.)"),
        ("PLT-204 High Dose", "HIGH", "#0f766e", 6, "PLT-204 200 mg/kg (p.o.)"),
    ]
    groups: list[ExperimentalGroup] = []
    for idx, (name, code, color, target_n, desc) in enumerate(group_defs):
        g = ExperimentalGroup(
            project_id=project.id,
            name=name,
            code=code,
            target_sample_size=target_n,
            color=color,
            description=desc,
            sort_order=idx,
        )
        db.add(g)
        groups.append(g)
    db.flush()

    # Sample size calculation
    ss_params = {
        "test_type": "one_way_anova",
        "mode": "a_priori",
        "effect_size": 0.72,
        "alpha": 0.05,
        "power": 0.80,
        "tails": "one",
        "num_groups": 4,
        "attrition_rate": 0.15,
        "experimental_unit": "individual_animal",
    }
    ss_res = calculate_sample_size(ss_params)
    just_txt = generate_iaec_justification(
        ss_res,
        primary_outcome="Time spent in Open Arms during Elevated Plus Maze (EPM) on Day 14",
        effect_size_source="Simulated pilot estimate for demonstration purposes only (NOT literature data)",
        study_title=project.title,
    )
    db.add(
        SampleSizeCalculation(
            project_id=project.id,
            title="Primary EPM Open Arm ANOVA Power Calculation (Simulated)",
            test_type="one_way_anova",
            mode="a_priori",
            primary_outcome="Time spent in Open Arms (EPM)",
            effect_size_source="Simulated pilot estimate for demo only",
            parameters_json=ss_params,
            results_json=ss_res,
            justification_text=just_txt,
            created_by_id=pi_user.id,
        )
    )

    # 24 simulated Wistar rats (12 M, 12 F)
    weights = [
        182.4, 186.1, 179.5, 191.2, 188.0, 175.8,
        184.7, 193.5, 180.9, 177.2, 189.6, 185.3,
        161.2, 166.8, 158.4, 170.1, 164.5, 162.9,
        168.3, 159.7, 165.4, 172.0, 163.1, 167.5,
    ]
    subjects: list[Subject] = []
    for i in range(24):
        sex = "Male" if i < 12 else "Female"
        cage = f"C-{(i // 3) + 1:02d}"
        s = Subject(
            project_id=project.id,
            animal_id=f"SIM-RAT-{i+1:03d}",
            species="Rat",
            strain="Wistar",
            sex=sex,
            age_value=8,
            age_unit="weeks",
            baseline_weight_g=weights[i],
            latest_weight_g=round(weights[i] + (2.5 if i % 2 == 0 else 1.4), 1),
            cage_number=cage,
            acclimatization_date=today - timedelta(days=10),
            health_status="Healthy",
            treatment_status="Active",
            remarks="Simulated demo animal record",
        )
        db.add(s)
        subjects.append(s)
    db.flush()

    for s in subjects:
        db.add(
            BodyWeightRecord(
                subject_id=s.id,
                weight_g=s.baseline_weight_g,
                recorded_at=datetime.now(timezone.utc) - timedelta(days=7),
                recorded_by_id=researcher_user.id,
                notes="Baseline acclimatization weight (simulated)",
            )
        )
        db.add(
            BodyWeightRecord(
                subject_id=s.id,
                weight_g=s.latest_weight_g,
                recorded_at=datetime.now(timezone.utc) - timedelta(days=1),
                recorded_by_id=researcher_user.id,
                notes="Day 7 follow-up weight (simulated)",
            )
        )

    # Run deterministic weight-stratified randomization (Demo master password: "demo-master-key")
    subj_dicts = [
        {"id": s.id, "animal_id": s.animal_id, "sex": s.sex, "baseline_weight_g": s.baseline_weight_g, "cage_number": s.cage_number}
        for s in subjects
    ]
    group_dicts = [
        {"id": g.id, "name": g.name, "code": g.code, "color": g.color}
        for g in groups
    ]
    allocs, balance, blinded_group_codes = run_randomization(
        subjects=subj_dicts,
        groups=group_dicts,
        method="weight_stratified",
        seed=202601,
        block_size=4,
    )
    key_payload = {
        "project_id": project.id,
        "seed": 202601,
        "method": "weight_stratified",
        "group_map": {code: next(g.name for g in groups if g.id == gid) for gid, code in blinded_group_codes.items()},
        "allocations": [
            {
                "animal_id": a["animal_id"],
                "blinded_animal_code": a["blinded_animal_code"],
                "blinded_group_code": a["blinded_group_code"],
                "actual_group_name": a["actual_group_name"],
                "actual_group_code": a["actual_group_code"],
            }
            for a in allocs
        ],
    }
    ciphertext, salt_b64 = encrypt_master_key(key_payload, "demo-master-key")
    run = RandomizationRun(
        project_id=project.id,
        name="Primary Weight-Stratified Randomization (Seed 202601)",
        method="weight_stratified",
        seed=202601,
        block_size=4,
        balance_metrics_json=balance,
        blinded_map_encrypted=ciphertext,
        key_salt_b64=salt_b64,
        created_by_id=pi_user.id,
    )
    db.add(run)
    db.flush()

    subj_by_id = {s.id: s for s in subjects}
    grp_by_id = {g.id: g for g in groups}
    for gid, bcode in blinded_group_codes.items():
        grp_by_id[gid].blinded_code = bcode

    for a in allocs:
        db.add(
            RandomizationAllocation(
                run_id=run.id,
                subject_id=a["subject_id"],
                blinded_animal_code=a["blinded_animal_code"],
                blinded_group_code=a["blinded_group_code"],
                actual_group_id=a["actual_group_id"],
                stratum_label=a["stratum_label"],
                allocation_order=a["allocation_order"],
            )
        )
        subj_by_id[a["subject_id"]].group_id = a["actual_group_id"]
        subj_by_id[a["subject_id"]].blinded_code = a["blinded_animal_code"]

    # Dose plans (intentionally include one concentration triggering volume warning on HIGH group to demonstrate safety gate)
    dose_configs = [
        (groups[0], "0.9% Normal Saline (Vehicle)", 0.0, 1.0, 10.0),
        (groups[2], "PLT-204 Test Compound", 100.0, 20.0, 10.0),
        (groups[3], "PLT-204 Test Compound", 200.0, 15.0, 10.0),  # 200/15 = 13.3 mL/kg > 10 mL/kg -> triggers safety warning!
    ]
    for g, drug, dose_val, conc, max_vol in dose_configs:
        grp_animals = [
            {"id": s.id, "animal_id": s.animal_id, "latest_weight_g": s.latest_weight_g, "is_dropped_out": False, "is_deceased": False}
            for s in subjects if s.group_id == g.id
        ]
        summary = calculate_dose_plan_summary(
            animals=grp_animals,
            drug_name=drug,
            prescribed_dose=dose_val,
            concentration=conc,
            frequency_per_day=1,
            duration_days=14,
            max_volume_ml_per_kg=max_vol,
            overage_percent=10.0,
        )
        db.add(
            DosePlan(
                project_id=project.id,
                group_id=g.id,
                drug_name=drug,
                prescribed_dose=dose_val,
                dose_unit="mg/kg",
                concentration=conc,
                concentration_unit="mg/mL",
                route="Oral (p.o.)",
                frequency_per_day=1,
                duration_days=14,
                vehicle_type="0.9% Normal Saline",
                max_volume_ml_per_kg=max_vol,
                overage_percent=10.0,
                approval_status=summary["approval_status"],
                notes="Simulated formulation plan (HIGH dose intentionally exceeds 10 mL/kg to showcase safety warning).",
                updated_by_id=researcher_user.id,
            )
        )

    # Seed 2 sample completed behavioral sessions
    epm = db.query(BehavioralAssay).filter(BehavioralAssay.code == "EPM").first()
    if epm:
        for idx, s in enumerate(subjects[:2]):
            evs = [
                {"event_key": "closed_arm", "event_label": "Closed Arm Duration", "event_type": "state", "start_time_sec": 0.0, "end_time_sec": 92.4, "duration_sec": 92.4},
                {"event_key": "open_arm", "event_label": "Open Arm Duration", "event_type": "state", "start_time_sec": 92.4, "end_time_sec": 154.0 + idx * 18, "duration_sec": 61.6 + idx * 18},
                {"event_key": "center_zone", "event_label": "Center Zone", "event_type": "state", "start_time_sec": 154.0 + idx * 18, "end_time_sec": 180.0 + idx * 18, "duration_sec": 26.0},
                {"event_key": "open_arm_entry", "event_label": "Open Arm Entry", "event_type": "count", "start_time_sec": 92.4, "end_time_sec": 92.4, "duration_sec": 0.0},
                {"event_key": "closed_arm_entry", "event_label": "Closed Arm Entry", "event_type": "count", "start_time_sec": 1.2, "end_time_sec": 1.2, "duration_sec": 0.0},
            ]
            sess = BehavioralSession(
                project_id=project.id,
                assay_id=epm.id,
                subject_id=s.id,
                session_code=f"SIM-EPM-{idx+1:03d}",
                blinded_animal_code=s.blinded_code,
                blinded_group_code=grp_by_id[s.group_id].blinded_code if s.group_id else None,
                duration_sec=300.0,
                elapsed_sec=300.0,
                status="completed",
                started_at=datetime.now(timezone.utc) - timedelta(hours=6 - idx),
                ended_at=datetime.now(timezone.utc) - timedelta(hours=5 - idx),
                observer_id=observer_user.id,
                notes="Simulated demonstration EPM session (not real experimental data).",
                summary_json=summarize_session_events(evs, 300.0),
            )
            db.add(sess)
            db.flush()
            for ev in evs:
                db.add(
                    BehavioralEvent(
                        session_id=sess.id,
                        event_key=ev["event_key"],
                        event_label=ev["event_label"],
                        event_type=ev["event_type"],
                        start_time_sec=ev["start_time_sec"],
                        end_time_sec=ev["end_time_sec"],
                        duration_sec=ev["duration_sec"],
                        is_original=True,
                        is_deleted=False,
                        created_by_id=observer_user.id,
                    )
                )

    # Pending tasks
    tasks = [
        ("Review HIGH-dose formulation volume warning (13.3 vs 10.0 mL/kg)", "Dose Calculator", today + timedelta(days=1)),
        ("Complete remaining EPM behavioral sessions for cohort B", "Behavioral Arena", today + timedelta(days=3)),
        ("Record Day 14 animal body weights & adverse observations", "Subject Manager", today + timedelta(days=7)),
    ]
    for title, mod, due in tasks:
        db.add(ProjectTask(project_id=project.id, title=title, module=mod, due_date=due, status="pending"))

    record_audit(
        db,
        action="SEED_SIMULATED_DEMO_PROJECT",
        entity_type="Project",
        entity_id=project.id,
        project_id=project.id,
        user=pi_user,
        details={"is_demo": True, "subjects_seeded": 24, "randomization_seed": 202601},
    )
    db.commit()
    return project
