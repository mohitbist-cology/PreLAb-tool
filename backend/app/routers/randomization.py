from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.models import (
    ExperimentalGroup,
    Project,
    RandomizationAllocation,
    RandomizationRun,
    Subject,
    User,
)
from app.schemas import RandomizationRunRequest, UnblindRequest
from app.security import decrypt_master_key, encrypt_master_key, get_current_user, get_owned_project_or_404, require_roles
from app.services.randomization import run_randomization
from app.services.reports import build_cage_cards_pdf, build_generic_xlsx, make_csv_bytes
from app.services.undo import record_undo

router = APIRouter(prefix="/randomization", tags=["Randomization & Blinding"])


@router.post("/run", status_code=status.HTTP_201_CREATED)
def execute_randomization(
    payload: RandomizationRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    project = get_owned_project_or_404(db, payload.project_id, current_user, require_write=True)

    groups = (
        db.query(ExperimentalGroup)
        .filter(ExperimentalGroup.project_id == payload.project_id)
        .order_by(ExperimentalGroup.sort_order.asc())
        .all()
    )
    subjects = (
        db.query(Subject)
        .filter(
            Subject.project_id == payload.project_id,
            Subject.is_dropped_out.is_(False),
            Subject.is_deceased.is_(False),
        )
        .order_by(Subject.animal_id.asc())
        .all()
    )

    try:
        allocs, balance, blinded_group_codes = run_randomization(
            subjects=[
                {
                    "id": s.id,
                    "animal_id": s.animal_id,
                    "sex": s.sex,
                    "baseline_weight_g": s.baseline_weight_g,
                    "cage_number": s.cage_number,
                }
                for s in subjects
            ],
            groups=[{"id": g.id, "name": g.name, "code": g.code, "color": g.color} for g in groups],
            method=payload.method,
            seed=payload.seed,
            block_size=payload.block_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    grp_by_id = {g.id: g for g in groups}
    key_payload = {
        "project_id": project.id,
        "project_title": project.title,
        "seed": payload.seed,
        "method": payload.method,
        "group_map": {code: grp_by_id[gid].name for gid, code in blinded_group_codes.items()},
        "allocations": [
            {
                "animal_id": a["animal_id"],
                "blinded_animal_code": a["blinded_animal_code"],
                "blinded_group_code": a["blinded_group_code"],
                "actual_group_name": a["actual_group_name"],
                "actual_group_code": a["actual_group_code"],
                "baseline_weight_g": a["baseline_weight_g"],
                "sex": a["sex"],
                "stratum_label": a["stratum_label"],
            }
            for a in allocs
        ],
    }

    ciphertext, salt_b64 = encrypt_master_key(key_payload, payload.master_key_password)

    run = RandomizationRun(
        project_id=project.id,
        name=payload.name.strip(),
        method=payload.method,
        seed=payload.seed,
        block_size=payload.block_size,
        balance_metrics_json=balance,
        blinded_map_encrypted=ciphertext,
        key_salt_b64=salt_b64,
        is_locked=True,
        created_by_id=current_user.id,
    )
    db.add(run)
    db.flush()

    subj_by_id = {s.id: s for s in subjects}
    prev_groups_snap = [{"id": g.id, "blinded_code": g.blinded_code} for g in groups]
    prev_subjects_snap = [
        {"id": s.id, "group_id": s.group_id, "blinded_code": s.blinded_code}
        for s in subjects
    ]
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

    record_undo(
        db,
        user=current_user,
        project_id=project.id,
        tab="randomization",
        label=f"Ran randomization '{run.name}'",
        action_type="randomization_executed",
        snapshot={
            "run_id": run.id,
            "prev_groups": prev_groups_snap,
            "prev_subjects": prev_subjects_snap,
        },
    )
    record_audit(
        db,
        action="RANDOMIZATION_EXECUTED",
        entity_type="RandomizationRun",
        entity_id=run.id,
        project_id=project.id,
        user=current_user,
        details={
            "method": run.method,
            "seed": run.seed,
            "total_allocated": len(allocs),
            "max_smd": balance.get("max_smd"),
            "encrypted_key_stored": True,
        },
    )
    db.commit()
    return {
        "id": run.id,
        "name": run.name,
        "method": run.method,
        "seed": run.seed,
        "balance_metrics": balance,
        "allocated_count": len(allocs),
        "created_at": run.created_at.isoformat(),
    }


@router.get("/project/{project_id}")
def list_runs(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    runs = (
        db.query(RandomizationRun)
        .filter(RandomizationRun.project_id == project_id)
        .order_by(RandomizationRun.created_at.desc())
        .all()
    )
    out = []
    for r in runs:
        allocs = (
            db.query(RandomizationAllocation)
            .filter(RandomizationAllocation.run_id == r.id)
            .order_by(RandomizationAllocation.blinded_animal_code.asc())
            .all()
        )
        # Strictly blinded view by default (no actual_group_id/name exposed here!)
        blinded_rows = [
            {
                "id": a.id,
                "subject_id": a.subject_id,
                "animal_id": a.subject.animal_id if a.subject else None,
                "cage_number": a.subject.cage_number if a.subject else None,
                "sex": a.subject.sex if a.subject else None,
                "baseline_weight_g": a.subject.baseline_weight_g if a.subject else None,
                "blinded_animal_code": a.blinded_animal_code,
                "blinded_group_code": a.blinded_group_code,
                "stratum_label": a.stratum_label,
                "allocation_order": a.allocation_order,
            }
            for a in allocs
        ]
        # Mask real group names inside balance metrics for Observer role
        balance = r.balance_metrics_json
        if current_user.role == "Observer":
            safe_groups = []
            for g in balance.get("groups", []):
                safe_groups.append({
                    **g,
                    "group_name": g.get("blinded_group_code") or "BLINDED",
                    "group_code": g.get("blinded_group_code") or "BLINDED",
                })
            balance = {**balance, "groups": safe_groups, "pairwise_smd": []}

        out.append({
            "id": r.id,
            "project_id": r.project_id,
            "name": r.name,
            "method": r.method,
            "seed": r.seed,
            "block_size": r.block_size,
            "balance_metrics": balance,
            "is_locked": r.is_locked,
            "created_at": r.created_at.isoformat(),
            "blinded_allocations": blinded_rows,
        })
    return out


@router.post("/{run_id}/unblind")
def unblind_master_key(
    run_id: int,
    payload: UnblindRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI")),
):
    """Restricted to Principal Investigators (PI). Verifies master key password and logs audit trail event."""
    run = db.query(RandomizationRun).filter(RandomizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Randomization run not found.")
    get_owned_project_or_404(db, run.project_id, current_user)
    try:
        decoded = decrypt_master_key(run.blinded_map_encrypted, run.key_salt_b64, payload.master_key_password)
    except ValueError as exc:
        record_audit(
            db,
            action="UNBLIND_FAILED_ATTEMPT",
            entity_type="RandomizationRun",
            entity_id=run.id,
            project_id=run.project_id,
            user=current_user,
            details={"reason": payload.reason},
        )
        db.commit()
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    record_audit(
        db,
        action="UNBLIND_MASTER_KEY",
        entity_type="RandomizationRun",
        entity_id=run.id,
        project_id=run.project_id,
        user=current_user,
        details={"reason": payload.reason, "seed": run.seed},
    )
    db.commit()
    return decoded


@router.get("/{run_id}/cage-cards/pdf")
def download_cage_cards_pdf(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = db.query(RandomizationRun).filter(RandomizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Randomization run not found.")
    project = get_owned_project_or_404(db, run.project_id, current_user)
    allocs = (
        db.query(RandomizationAllocation)
        .filter(RandomizationAllocation.run_id == run.id)
        .order_by(RandomizationAllocation.blinded_animal_code.asc())
        .all()
    )
    rows = [
        {
            "blinded_animal_code": a.blinded_animal_code,
            "blinded_group_code": a.blinded_group_code,
            "cage_number": a.subject.cage_number if a.subject else None,
            "sex": a.subject.sex if a.subject else None,
        }
        for a in allocs
    ]
    pdf_bytes = build_cage_cards_pdf(
        project_title=project.title if project else "Study",
        iaec_ref=project.iaec_reference if project else None,
        pi_name=project.pi_name if project else "PI",
        allocations=rows,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="blinded_cage_cards_run_{run_id}.pdf"'},
    )


@router.get("/{run_id}/encrypted-key/download")
def download_encrypted_key(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    run = db.query(RandomizationRun).filter(RandomizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Randomization run not found.")
    get_owned_project_or_404(db, run.project_id, current_user)
    import json

    envelope = {
        "application": "PreLab Toolkit",
        "format": "fernet_pbkdf2_sha256_v1",
        "run_id": run.id,
        "project_id": run.project_id,
        "method": run.method,
        "seed": run.seed,
        "salt_b64": run.key_salt_b64,
        "ciphertext": run.blinded_map_encrypted,
        "created_at": run.created_at.isoformat(),
    }
    record_audit(
        db,
        action="ENCRYPTED_KEY_EXPORTED",
        entity_type="RandomizationRun",
        entity_id=run.id,
        project_id=run.project_id,
        user=current_user,
        details={"run_name": run.name},
    )
    db.commit()
    return Response(
        content=json.dumps(envelope, indent=2).encode("utf-8"),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="encrypted_master_key_run_{run_id}.json"'},
    )


@router.get("/{run_id}/blinded-allocation/csv")
def download_blinded_csv(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = db.query(RandomizationRun).filter(RandomizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Randomization run not found.")
    get_owned_project_or_404(db, run.project_id, current_user)
    allocs = (
        db.query(RandomizationAllocation)
        .filter(RandomizationAllocation.run_id == run.id)
        .order_by(RandomizationAllocation.blinded_animal_code.asc())
        .all()
    )
    headers = ["blinded_animal_code", "blinded_group_code", "animal_id", "cage_number", "sex", "baseline_weight_g", "stratum_label"]
    rows = [
        [
            a.blinded_animal_code,
            a.blinded_group_code,
            a.subject.animal_id if a.subject else "",
            a.subject.cage_number if a.subject else "",
            a.subject.sex if a.subject else "",
            a.subject.baseline_weight_g if a.subject else "",
            a.stratum_label or "",
        ]
        for a in allocs
    ]
    return Response(
        content=make_csv_bytes(headers, rows),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="blinded_allocation_run_{run_id}.csv"'},
    )


@router.get("/{run_id}/export/xlsx")
def download_blinded_xlsx(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = db.query(RandomizationRun).filter(RandomizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Randomization run not found.")
    get_owned_project_or_404(db, run.project_id, current_user)
    allocs = (
        db.query(RandomizationAllocation)
        .filter(RandomizationAllocation.run_id == run.id)
        .order_by(RandomizationAllocation.blinded_animal_code.asc())
        .all()
    )
    alloc_rows = [
        [
            a.blinded_animal_code,
            a.blinded_group_code,
            a.subject.animal_id if a.subject else "",
            a.subject.cage_number if a.subject else "",
            a.subject.sex if a.subject else "",
            a.subject.baseline_weight_g if a.subject else "",
            a.stratum_label or "",
        ]
        for a in allocs
    ]
    bal_rows = []
    for g in (run.balance_metrics_json or {}).get("groups", []):
        bal_rows.append([
            g.get("blinded_group_code") if current_user.role == "Observer" else g.get("group_name"),
            g.get("n"),
            g.get("mean_weight_g"),
            g.get("sd_weight_g"),
            g.get("min_weight_g"),
            g.get("max_weight_g"),
        ])
    data = build_generic_xlsx([
        ("Blinded_Allocation", ["Blinded Animal Code", "Blinded Group Code", "Animal ID", "Cage", "Sex", "Baseline Wt (g)", "Stratum"], alloc_rows),
        ("Group_Balance", ["Group", "n", "Mean Wt (g)", "SD (g)", "Min (g)", "Max (g)"], bal_rows),
    ])
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="randomization_run_{run_id}.xlsx"'},
    )
