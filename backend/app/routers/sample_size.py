from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.models import ExperimentalGroup, Project, SampleSizeCalculation, User
from app.schemas import (
    EffectSizeHelperRequest,
    JustificationRequest,
    SampleSizeCalcRequest,
    SampleSizeSaveRequest,
)
from app.security import accessible_projects_query, get_current_user, get_owned_project_or_404, require_roles
from app.services.reports import build_sample_size_pdf
from app.services.sample_size import (
    calculate_sample_size,
    compute_effect_size_helper,
    generate_iaec_justification,
)

router = APIRouter(prefix="/sample-size", tags=["Sample Size & Power"])


@router.post("/calculate")
def run_calculation(payload: SampleSizeCalcRequest, current_user: User = Depends(get_current_user)):
    try:
        return calculate_sample_size(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/effect-size")
def compute_effect_size(payload: EffectSizeHelperRequest, current_user: User = Depends(get_current_user)):
    try:
        return compute_effect_size_helper(payload.model_dump())
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/justification")
def create_justification(payload: JustificationRequest, current_user: User = Depends(get_current_user)):
    try:
        result = calculate_sample_size(payload.parameters.model_dump())
        text = generate_iaec_justification(
            result,
            primary_outcome=payload.primary_outcome,
            effect_size_source=payload.effect_size_source,
            study_title=payload.study_title,
        )
        return {"justification": text, "result": result}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/save")
def save_calculation(
    payload: SampleSizeSaveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    if payload.project_id is not None:
        get_owned_project_or_404(db, payload.project_id, current_user)
    try:
        result = calculate_sample_size(payload.parameters.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rec = SampleSizeCalculation(
        project_id=payload.project_id,
        title=payload.title.strip(),
        test_type=payload.parameters.test_type,
        mode=payload.parameters.mode,
        primary_outcome=payload.primary_outcome,
        effect_size_source=payload.effect_size_source,
        parameters_json=payload.parameters.model_dump(),
        results_json=result,
        justification_text=payload.justification_text,
        created_by_id=current_user.id,
    )
    db.add(rec)
    db.flush()

    applied_count = 0
    if payload.apply_to_project_groups and payload.project_id:
        groups = db.query(ExperimentalGroup).filter(ExperimentalGroup.project_id == payload.project_id).all()
        target_n = result["attrition_adjusted_per_group"]
        for g in groups:
            g.target_sample_size = target_n
            applied_count += 1

    record_audit(
        db,
        action="SAMPLE_SIZE_SAVED",
        entity_type="SampleSizeCalculation",
        entity_id=rec.id,
        project_id=payload.project_id,
        user=current_user,
        details={
            "title": rec.title,
            "test_type": rec.test_type,
            "min_n_per_group": result["min_sample_size_per_group"],
            "attrition_adjusted_n": result["attrition_adjusted_per_group"],
            "applied_to_groups": applied_count,
        },
    )
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "project_id": rec.project_id,
        "title": rec.title,
        "test_type": rec.test_type,
        "mode": rec.mode,
        "primary_outcome": rec.primary_outcome,
        "effect_size_source": rec.effect_size_source,
        "parameters": rec.parameters_json,
        "results": rec.results_json,
        "justification_text": rec.justification_text,
        "applied_to_groups": applied_count,
        "created_at": rec.created_at.isoformat(),
    }


@router.get("/saved")
def list_saved_calculations(
    project_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if project_id is not None:
        get_owned_project_or_404(db, project_id, current_user)
        q = db.query(SampleSizeCalculation).filter(SampleSizeCalculation.project_id == project_id)
    else:
        owned_ids = [p.id for p in accessible_projects_query(db, current_user).all()]
        q = db.query(SampleSizeCalculation).filter(
            (SampleSizeCalculation.created_by_id == current_user.id)
            | (SampleSizeCalculation.project_id.in_(owned_ids) if owned_ids else False)
        )
    rows = q.order_by(SampleSizeCalculation.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "title": r.title,
            "test_type": r.test_type,
            "mode": r.mode,
            "primary_outcome": r.primary_outcome,
            "effect_size_source": r.effect_size_source,
            "parameters": r.parameters_json,
            "results": r.results_json,
            "justification_text": r.justification_text,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.delete("/saved/{calc_id}")
def delete_saved_calculation(
    calc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    rec = db.query(SampleSizeCalculation).filter(SampleSizeCalculation.id == calc_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Calculation not found.")
    if rec.project_id is not None:
        get_owned_project_or_404(db, rec.project_id, current_user)
    elif rec.created_by_id != current_user.id:
        raise HTTPException(status_code=404, detail="Calculation not found.")
    db.delete(rec)
    record_audit(
        db,
        action="SAMPLE_SIZE_DELETED",
        entity_type="SampleSizeCalculation",
        entity_id=calc_id,
        project_id=rec.project_id,
        user=current_user,
        details={"title": rec.title},
    )
    db.commit()
    return {"deleted": True}


@router.get("/saved/{calc_id}/pdf")
def export_saved_pdf(
    calc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rec = db.query(SampleSizeCalculation).filter(SampleSizeCalculation.id == calc_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Calculation not found.")
    if rec.project_id is not None:
        project = get_owned_project_or_404(db, rec.project_id, current_user)
    else:
        if rec.created_by_id != current_user.id:
            raise HTTPException(status_code=404, detail="Calculation not found.")
        project = None
    pdf_bytes = build_sample_size_pdf(
        project_title=project.title if project else "Standalone Calculation",
        researcher_name=current_user.full_name,
        calc_title=rec.title,
        result=rec.results_json,
        justification_text=rec.justification_text,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="sample_size_report_{calc_id}.pdf"'},
    )
