from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.audit import record_audit
from app.database import get_db
from app.models import (
    BehavioralSession,
    DosePlan,
    ExperimentalGroup,
    Project,
    ProjectTask,
    RandomizationRun,
    SampleSizeCalculation,
    Subject,
    User,
)
from app.schemas import GroupCreate, GroupOut, GroupUpdate, ProjectCreate, ProjectOut, ProjectUpdate, TaskCreate, TaskOut
from app.security import accessible_projects_query, get_current_user, get_owned_project_or_404, require_roles
from app.seed import seed_demo_users_and_project

router = APIRouter(prefix="/projects", tags=["Research Projects"])


@router.get("/dashboard/overview")
def dashboard_overview(
    project_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    projects = (
        accessible_projects_query(db, current_user)
        .options(selectinload(Project.groups))
        .order_by(Project.updated_at.desc())
        .all()
    )
    owned_ids = [p.id for p in projects]

    if project_id is not None:
        get_owned_project_or_404(db, project_id, current_user)
        scope_ids = [project_id]
    else:
        scope_ids = owned_ids

    if not scope_ids:
        return {
            "metrics": {
                "active_projects": 0,
                "total_projects": 0,
                "registered_animals": 0,
                "active_animals": 0,
                "experimental_groups": 0,
                "completed_behavioral_sessions": 0,
                "pending_tasks": 0,
                "sample_size_calculations": db.query(SampleSizeCalculation).filter(SampleSizeCalculation.created_by_id == current_user.id).count(),
                "randomization_runs": 0,
                "dose_safety_alerts": 0,
            },
            "group_distribution": [],
            "pending_task_list": [],
            "recent_projects": [],
        }

    subj_q = db.query(Subject).filter(Subject.project_id.in_(scope_ids))
    grp_q = db.query(ExperimentalGroup).filter(ExperimentalGroup.project_id.in_(scope_ids))
    sess_q = db.query(BehavioralSession).filter(BehavioralSession.project_id.in_(scope_ids))
    task_q = db.query(ProjectTask).filter(ProjectTask.project_id.in_(scope_ids))
    dose_q = db.query(DosePlan).filter(DosePlan.project_id.in_(scope_ids))
    ss_q = db.query(SampleSizeCalculation).filter(SampleSizeCalculation.project_id.in_(scope_ids))
    rand_q = db.query(RandomizationRun).filter(RandomizationRun.project_id.in_(scope_ids))

    active_projects = sum(1 for p in projects if p.status == "Active")
    pending_tasks = task_q.filter(ProjectTask.status == "pending").order_by(ProjectTask.due_date.asc()).all()
    safety_alerts = dose_q.filter(DosePlan.approval_status == "NOT APPROVED FOR ADMINISTRATION").count()

    # Group distribution chart data
    groups = grp_q.order_by(ExperimentalGroup.sort_order.asc(), ExperimentalGroup.id.asc()).all()
    subjects = subj_q.all()
    group_counts = []
    for g in groups:
        cnt = sum(1 for s in subjects if s.group_id == g.id and not s.is_dropped_out and not s.is_deceased)
        label = g.blinded_code if current_user.role == "Observer" and g.blinded_code else g.name
        group_counts.append({
            "name": label,
            "code": g.blinded_code if current_user.role == "Observer" and g.blinded_code else g.code,
            "enrolled": cnt,
            "target": g.target_sample_size,
            "color": g.color,
        })

    return {
        "metrics": {
            "active_projects": active_projects,
            "total_projects": len(projects),
            "registered_animals": len(subjects),
            "active_animals": sum(1 for s in subjects if not s.is_dropped_out and not s.is_deceased),
            "experimental_groups": len(groups),
            "completed_behavioral_sessions": sess_q.filter(BehavioralSession.status.in_(["completed", "amended"])).count(),
            "pending_tasks": len(pending_tasks),
            "sample_size_calculations": ss_q.count(),
            "randomization_runs": rand_q.count(),
            "dose_safety_alerts": safety_alerts,
        },
        "group_distribution": group_counts,
        "pending_task_list": [TaskOut.model_validate(t).model_dump(mode="json") for t in pending_tasks[:8]],
        "recent_projects": [
            {
                "id": p.id,
                "title": p.title,
                "pi_name": p.pi_name,
                "status": p.status,
                "is_demo": p.is_demo,
                "iaec_reference": p.iaec_reference,
                "group_count": len(p.groups),
            }
            for p in projects[:5]
        ],
    }


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    projects = (
        accessible_projects_query(db, current_user)
        .options(selectinload(Project.groups))
        .order_by(Project.updated_at.desc())
        .all()
    )
    return [ProjectOut.model_validate(p) for p in projects]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    from app.services.evaluation_catalog import detect_diseases_from_title

    auto_disease = payload.detected_disease
    if not auto_disease:
        matches = detect_diseases_from_title(payload.title)
        if matches:
            auto_disease = matches[0]["id"]

    project = Project(
        title=payload.title.strip(),
        objectives=payload.objectives,
        pi_name=payload.pi_name.strip(),
        researcher_name=payload.researcher_name or current_user.full_name,
        institution=payload.institution or current_user.institution,
        department=payload.department or current_user.department,
        iaec_reference=payload.iaec_reference,
        species_default=payload.species_default,
        strain_default=payload.strain_default,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status=payload.status,
        is_demo=False,
        detected_disease=auto_disease,
        evaluation_parameters_json=[p.model_dump() for p in payload.evaluation_parameters],
        owner_id=current_user.id,
    )
    db.add(project)
    db.flush()

    for idx, g in enumerate(payload.groups):
        db.add(
            ExperimentalGroup(
                project_id=project.id,
                name=g.name.strip(),
                code=g.code.strip().upper(),
                description=g.description,
                target_sample_size=g.target_sample_size,
                color=g.color,
                sort_order=idx,
            )
        )

    record_audit(
        db,
        action="PROJECT_CREATED",
        entity_type="Project",
        entity_id=project.id,
        project_id=project.id,
        user=current_user,
        details={"title": project.title, "groups": len(payload.groups)},
    )
    db.commit()
    db.refresh(project)
    return ProjectOut.model_validate(project)


@router.post("/seed-demo", response_model=ProjectOut)
def ensure_demo_project(db: Session = Depends(get_db), current_user: User = Depends(require_roles("PI", "Researcher"))):
    import os

    if os.getenv("ENABLE_DEMO_ACCOUNTS", "false").lower() != "true":
        raise HTTPException(status_code=403, detail="Demo project seeding is disabled.")
    project = seed_demo_users_and_project(db)
    return ProjectOut.model_validate(project)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    project = get_owned_project_or_404(db, project_id, current_user)
    return ProjectOut.model_validate(project)


@router.put("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    changes = payload.model_dump(exclude_unset=True)
    if "evaluation_parameters" in changes:
        raw_params = changes.pop("evaluation_parameters")
        project.evaluation_parameters_json = raw_params if raw_params is not None else []
    if "title" in changes and changes["title"] and "detected_disease" not in changes:
        from app.services.evaluation_catalog import detect_diseases_from_title
        matches = detect_diseases_from_title(changes["title"])
        project.detected_disease = matches[0]["id"] if matches else None
    for k, v in changes.items():
        setattr(project, k, v)
    record_audit(
        db,
        action="PROJECT_UPDATED",
        entity_type="Project",
        entity_id=project.id,
        project_id=project.id,
        user=current_user,
        details={"updated_fields": list(changes.keys())},
    )
    db.commit()
    db.refresh(project)
    return ProjectOut.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    if current_user.role != "PI" and project.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the project owner or a PI can delete this project.",
        )
    title = project.title
    db.delete(project)
    record_audit(
        db,
        action="PROJECT_DELETED",
        entity_type="Project",
        entity_id=project_id,
        user=current_user,
        details={"title": title},
    )
    db.commit()


# --- Groups ---
@router.post("/{project_id}/groups", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def add_group(
    project_id: int,
    payload: GroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    project = get_owned_project_or_404(db, project_id, current_user)
    sort_order = max((g.sort_order for g in project.groups), default=-1) + 1
    grp = ExperimentalGroup(
        project_id=project_id,
        name=payload.name.strip(),
        code=payload.code.strip().upper(),
        description=payload.description,
        target_sample_size=payload.target_sample_size,
        color=payload.color,
        sort_order=sort_order,
    )
    db.add(grp)
    db.flush()
    record_audit(
        db,
        action="GROUP_ADDED",
        entity_type="ExperimentalGroup",
        entity_id=grp.id,
        project_id=project_id,
        user=current_user,
        details={"name": grp.name, "code": grp.code},
    )
    db.commit()
    db.refresh(grp)
    return GroupOut.model_validate(grp)


@router.put("/{project_id}/groups/{group_id}", response_model=GroupOut)
def update_group(
    project_id: int,
    group_id: int,
    payload: GroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    get_owned_project_or_404(db, project_id, current_user)
    grp = (
        db.query(ExperimentalGroup)
        .filter(ExperimentalGroup.id == group_id, ExperimentalGroup.project_id == project_id)
        .first()
    )
    if not grp:
        raise HTTPException(status_code=404, detail="Experimental group not found.")
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is not None:
        changes["name"] = changes["name"].strip()
    if "code" in changes and changes["code"] is not None:
        changes["code"] = changes["code"].strip().upper()
    for k, v in changes.items():
        setattr(grp, k, v)
    record_audit(
        db,
        action="GROUP_UPDATED",
        entity_type="ExperimentalGroup",
        entity_id=grp.id,
        project_id=project_id,
        user=current_user,
        details={"name": grp.name, "code": grp.code, "updated_fields": list(changes.keys())},
    )
    db.commit()
    db.refresh(grp)
    return GroupOut.model_validate(grp)


@router.delete("/{project_id}/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(
    project_id: int,
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    get_owned_project_or_404(db, project_id, current_user)
    grp = (
        db.query(ExperimentalGroup)
        .filter(ExperimentalGroup.id == group_id, ExperimentalGroup.project_id == project_id)
        .first()
    )
    if not grp:
        raise HTTPException(status_code=404, detail="Experimental group not found.")
    db.delete(grp)
    record_audit(
        db,
        action="GROUP_DELETED",
        entity_type="ExperimentalGroup",
        entity_id=group_id,
        project_id=project_id,
        user=current_user,
        details={"name": grp.name},
    )
    db.commit()


# --- Tasks ---
@router.get("/{project_id}/tasks", response_model=list[TaskOut])
def list_tasks(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    get_owned_project_or_404(db, project_id, current_user)
    tasks = db.query(ProjectTask).filter(ProjectTask.project_id == project_id).order_by(ProjectTask.created_at.desc()).all()
    return [TaskOut.model_validate(t) for t in tasks]


@router.post("/{project_id}/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    project_id: int,
    payload: TaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    get_owned_project_or_404(db, project_id, current_user)
    t = ProjectTask(
        project_id=project_id,
        title=payload.title.strip(),
        module=payload.module,
        due_date=payload.due_date,
        status="pending",
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return TaskOut.model_validate(t)


@router.patch("/{project_id}/tasks/{task_id}/toggle", response_model=TaskOut)
def toggle_task(
    project_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_owned_project_or_404(db, project_id, current_user)
    t = db.query(ProjectTask).filter(ProjectTask.id == task_id, ProjectTask.project_id == project_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")
    t.status = "completed" if t.status == "pending" else "pending"
    db.commit()
    db.refresh(t)
    return TaskOut.model_validate(t)
