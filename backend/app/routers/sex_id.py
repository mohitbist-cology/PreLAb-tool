from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.models import AnimalObservation, Subject, User
from app.security import get_current_user, get_owned_project_or_404, require_roles

router = APIRouter(prefix="/sex-id", tags=["AI-Assisted Sex Identification"])

GEMINI_MODEL = os.getenv("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")


class SexAnalyzeRequest(BaseModel):
    image_base64: str = Field(..., min_length=50, description="Raw base64 image string or data URL")
    mime_type: str = Field(default="image/jpeg")
    species: Literal["Rat", "Mouse"] = "Rat"
    age_stage: Literal["Pup (Neonatal)", "Weanling (3–4 wks)", "Adult"] = "Adult"


class SexApplyRequest(BaseModel):
    subject_id: int
    confirmed_sex: Literal["Male", "Female"]
    method: Literal["AGD Ruler", "AI-Assisted + Verified", "Manual Visual Check"] = "Manual Visual Check"
    agd_mm: float | None = Field(default=None, gt=0, le=200)
    notes: str | None = None


@router.get("/status")
def get_sex_id_status(current_user: User = Depends(get_current_user)):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    return {
        "ai_configured": bool(api_key),
        "model": GEMINI_MODEL if api_key else None,
        "message": (
            "AI Vision Assist is enabled and ready."
            if api_key
            else "GEMINI_API_KEY is not configured on the server. Digital AGD Ruler and anatomy reference guide remain fully available offline."
        ),
    }


@router.post("/analyze")
def analyze_rodent_sex(
    payload: SexAnalyzeRequest,
    current_user: User = Depends(get_current_user),
):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "AI Vision key (GEMINI_API_KEY) is not configured on the server yet. "
                "Add your free key from Google AI Studio to Render → Environment Variables as GEMINI_API_KEY, "
                "or use the built-in Digital AGD Ruler & visual anatomy guide below."
            ),
        )

    raw_b64 = payload.image_base64.strip()
    mime = payload.mime_type
    if raw_b64.startswith("data:") and "," in raw_b64:
        header, raw_b64 = raw_b64.split(",", 1)
        if ";" in header:
            mime = header[5:].split(";", 1)[0] or mime

    if mime not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(status_code=400, detail="Supported image formats: JPEG, PNG, or WebP.")

    prompt = (
        f"You are assisting a preclinical pharmacology researcher in sexing a laboratory {payload.species} "
        f"(age stage: {payload.age_stage}). Examine ONLY visible anatomical cues in the anogenital region: "
        "relative anogenital distance (AGD), genital papilla size/projection, visible scrotal sacs (adult males), "
        "vaginal opening proximity to anus (females), or visible nipple rows (pups/females). "
        "If the photo is blurry, obstructed, wrong angle, or not a rodent anogenital region, return 'Uncertain'. "
        "Respond strictly as a JSON object with keys: "
        "{\"predicted_sex\": \"Male\"|\"Female\"|\"Uncertain\", "
        "\"confidence\": \"Low\"|\"Medium\"|\"High\", "
        "\"reasoning\": \"concise anatomical cues observed\", "
        "\"limitations\": \"any image quality or certainty caveats\"}."
    )

    body = json.dumps({
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime, "data": raw_b64}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }).encode("utf-8")

    models_to_try = [GEMINI_MODEL]
    for fallback in ("gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash"):
        if fallback not in models_to_try:
            models_to_try.append(fallback)

    resp_data = None
    used_model = GEMINI_MODEL
    last_err = None
    for candidate_model in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{candidate_model}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
                used_model = candidate_model
                break
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:350]
            last_err = f"HTTP {exc.code} ({candidate_model}): {err_body}"
            # Retry next fallback model only on 404 (model unavailable / retired)
            if exc.code == 404:
                continue
            raise HTTPException(
                status_code=502,
                detail=f"Vision API returned HTTP {exc.code}. Verify GEMINI_API_KEY and quota. ({err_body})",
            ) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to contact Vision API: {exc}") from exc

    if resp_data is None:
        raise HTTPException(
            status_code=502,
            detail=f"No available Gemini Vision model responded. Last error: {last_err}",
        )

    try:
        text = resp_data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Vision API returned an unexpected response format.") from exc

    pred = str(parsed.get("predicted_sex", "Uncertain"))
    if pred not in ("Male", "Female", "Uncertain"):
        pred = "Uncertain"
    conf = str(parsed.get("confidence", "Low"))
    if conf not in ("Low", "Medium", "High"):
        conf = "Low"

    return {
        "predicted_sex": pred,
        "confidence": conf,
        "reasoning": str(parsed.get("reasoning", "")),
        "limitations": str(parsed.get("limitations", "")),
        "disclaimer": (
            "Assisted screening output only — NOT a validated diagnostic device. "
            "Always confirm animal sex visually / via anogenital distance (AGD) before saving to study records."
        ),
        "model": used_model,
    }


@router.post("/apply")
def apply_confirmed_sex(
    payload: SexApplyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PI", "Researcher")),
):
    subj = db.query(Subject).filter(Subject.id == payload.subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Animal not found.")
    get_owned_project_or_404(db, subj.project_id, current_user)

    old_sex = subj.sex
    subj.sex = payload.confirmed_sex

    agd_index = None
    if payload.agd_mm is not None and subj.latest_weight_g > 0:
        agd_index = round(payload.agd_mm / (subj.latest_weight_g ** (1.0 / 3.0)), 4)

    desc_parts = [f"Sex confirmed as {payload.confirmed_sex} ({payload.method})."]
    if payload.agd_mm is not None:
        desc_parts.append(f"Measured AGD: {payload.agd_mm:.2f} mm")
    if agd_index is not None:
        desc_parts.append(f"AGD Index (AGD/BW^1/3): {agd_index}")
    if payload.notes:
        desc_parts.append(payload.notes.strip())

    db.add(
        AnimalObservation(
            subject_id=subj.id,
            observation_type="daily",
            severity="Low",
            description=" ".join(desc_parts),
            action_taken=f"Updated subject sex from '{old_sex}' to '{payload.confirmed_sex}'.",
            recorded_by_id=current_user.id,
        )
    )
    record_audit(
        db,
        action="SEX_IDENTIFICATION_CONFIRMED",
        entity_type="Subject",
        entity_id=subj.id,
        project_id=subj.project_id,
        user=current_user,
        details={
            "animal_id": subj.animal_id,
            "previous_sex": old_sex,
            "confirmed_sex": payload.confirmed_sex,
            "method": payload.method,
            "agd_mm": payload.agd_mm,
            "agd_index": agd_index,
        },
    )
    db.commit()
    return {
        "subject_id": subj.id,
        "animal_id": subj.animal_id,
        "sex": subj.sex,
        "agd_mm": payload.agd_mm,
        "agd_index": agd_index,
    }
