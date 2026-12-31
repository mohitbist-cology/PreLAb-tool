from __future__ import annotations

from app.services.behavior import summarize_session_events


def _login(client, email: str, password: str = "prelab123") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_behavior_summary():
    events = [
        {"event_key": "open_arm", "event_label": "Open Arm", "event_type": "state", "start_time_sec": 10.0, "duration_sec": 40.0, "is_deleted": False},
        {"event_key": "open_arm", "event_label": "Open Arm", "event_type": "state", "start_time_sec": 90.0, "duration_sec": 20.0, "is_deleted": False},
        {"event_key": "open_arm_entry", "event_label": "Open Arm Entry", "event_type": "count", "start_time_sec": 10.0, "duration_sec": 0.0, "is_deleted": False},
        {"event_key": "closed_arm", "event_label": "Closed Arm", "event_type": "state", "start_time_sec": 0.0, "duration_sec": 10.0, "is_deleted": True},
    ]
    s = summarize_session_events(events, total_duration_sec=300.0)
    assert s["active_event_count"] == 3
    assert s["deleted_event_count"] == 1
    oa = next(m for m in s["metrics"] if m["event_key"] == "open_arm")
    assert oa["total_duration_sec"] == 60.0
    assert oa["percent_of_session"] == 20.0
    assert oa["first_latency_sec"] == 10.0


def test_full_api_workflow_and_observer_blinding(client):
    pi_h = _login(client, "pi@prelab.demo")
    obs_h = _login(client, "observer@prelab.demo")

    # Dashboard overview
    ov = client.get("/api/v1/projects/dashboard/overview", headers=pi_h)
    assert ov.status_code == 200
    assert ov.json()["metrics"]["registered_animals"] >= 24

    projects = client.get("/api/v1/projects", headers=pi_h).json()
    pid = projects[0]["id"]

    # Duplicate animal ID rejected
    dup = client.post(
        f"/api/v1/subjects/project/{pid}",
        headers=pi_h,
        json={"animal_id": "SIM-RAT-001", "species": "Rat", "strain": "Wistar", "sex": "Male", "baseline_weight_g": 180.0},
    )
    assert dup.status_code == 409

    # Observer sees blinded group code only (never actual group name or group_id)
    obs_subjects = client.get(f"/api/v1/subjects/project/{pid}", headers=obs_h).json()
    assert obs_subjects[0]["group_id"] is None
    assert obs_subjects[0]["group_name"].startswith("GRP-")

    # Observer forbidden from unblinding
    runs = client.get(f"/api/v1/randomization/project/{pid}", headers=pi_h).json()
    run_id = runs[0]["id"]
    forbid = client.post(
        f"/api/v1/randomization/{run_id}/unblind",
        headers=obs_h,
        json={"master_key_password": "demo-master-key", "reason": "Trying unauthorized unblind"},
    )
    assert forbid.status_code == 403

    # PI unblinding with wrong password fails
    wrong = client.post(
        f"/api/v1/randomization/{run_id}/unblind",
        headers=pi_h,
        json={"master_key_password": "bad-password", "reason": "Wrong pw test"},
    )
    assert wrong.status_code == 403

    # PI unblinding with valid password succeeds and logs audit event
    ok_unblind = client.post(
        f"/api/v1/randomization/{run_id}/unblind",
        headers=pi_h,
        json={"master_key_password": "demo-master-key", "reason": "Final analysis unblinding verification"},
    )
    assert ok_unblind.status_code == 200
    assert len(ok_unblind.json()["allocations"]) == 24

    # Exports return valid bytes
    assert client.get(f"/api/v1/subjects/template/xlsx").status_code == 200
    assert client.get(f"/api/v1/randomization/{run_id}/cage-cards/pdf", headers=pi_h).headers["content-type"] == "application/pdf"
    assert client.get(f"/api/v1/behavior/project/{pid}/export/xlsx", headers=pi_h).status_code == 200
    assert client.get(f"/api/v1/behavior/project/{pid}/export/csv?format=wide", headers=pi_h).status_code == 200
    assert client.get(f"/api/v1/reports/project/{pid}/consolidated/pdf", headers=pi_h).headers["content-type"] == "application/pdf"

    # Extract Dose Calculator: Simple dose-only formula (400 mg/kg * 0.200 kg = 80 mg)
    qd = client.post(
        "/api/v1/doses/quick-calculate?body_weight_g=200&prescribed_dose=400&dose_unit=mg/kg",
        headers=pi_h,
    )
    assert qd.status_code == 200
    assert qd.json()["mode"] == "dose_only"
    assert qd.json()["drug_dose_mg"] == 80.0
    assert qd.json()["body_weight_kg"] == 0.2

    # Extract Dose Calculator: By Vehicle Volume (mL) and (mL/kg)
    qv = client.post(
        "/api/v1/doses/quick-calculate?body_weight_g=250&prescribed_dose=400&vehicle_volume_ml=2&max_volume_ml_per_kg=10",
        headers=pi_h,
    )
    assert qv.status_code == 200
    assert qv.json()["animal_doses"][0]["drug_dose_mg"] == 100.0
    assert qv.json()["animal_doses"][0]["admin_volume_ml"] == 2.0
    assert qv.json()["resulting_concentration_mg_per_ml"] == 50.0
    assert qv.json()["safety_warning"] is False

    qv_kg = client.post(
        "/api/v1/doses/quick-calculate?body_weight_g=250&prescribed_dose=400&vehicle_volume_ml_per_kg=12&max_volume_ml_per_kg=10",
        headers=pi_h,
    )
    assert qv_kg.status_code == 200
    assert qv_kg.json()["animal_doses"][0]["admin_volume_ml"] == 3.0
    assert qv_kg.json()["safety_warning"] is True

    # Daily / Weekly body weights list & batch recording
    w_list = client.get(f"/api/v1/subjects/project/{pid}/weights", headers=pi_h)
    assert w_list.status_code == 200
    assert len(w_list.json()) >= 24
    first_sid = w_list.json()[0]["subject_id"]
    wb = client.post(
        f"/api/v1/subjects/project/{pid}/weights/batch",
        headers=pi_h,
        json={"recorded_date": "2026-12-29", "notes": "Batch test weigh-in", "entries": [{"subject_id": first_sid, "weight_g": 191.5}]},
    )
    assert wb.status_code == 200
    assert wb.json()["saved"] == 1

    # Dose plan exports (PDF & XLSX)
    plans = client.get(f"/api/v1/doses/project/{pid}", headers=pi_h).json()
    assert len(plans) >= 1
    assert client.get(f"/api/v1/doses/plans/{plans[0]['id']}/export/pdf", headers=pi_h).status_code == 200
    assert client.get(f"/api/v1/doses/plans/{plans[0]['id']}/export/xlsx", headers=pi_h).status_code == 200

    # Behavioral session save + amend preserving original event
    assays = client.get("/api/v1/behavior/assays", headers=obs_h).json()
    sess = client.post(
        "/api/v1/behavior/sessions",
        headers=obs_h,
        json={
            "project_id": pid,
            "assay_id": assays[0]["id"],
            "duration_sec": 300,
            "elapsed_sec": 120,
            "events": [
                {"event_key": "center_zone", "event_label": "Center Zone", "event_type": "state", "start_time_sec": 5.0, "end_time_sec": 25.0, "duration_sec": 20.0}
            ],
        },
    )
    assert sess.status_code == 201
    sid = sess.json()["id"]
    detail = client.get(f"/api/v1/behavior/sessions/{sid}", headers=pi_h).json()
    ev_id = detail["events"][0]["id"]
    amend = client.patch(
        f"/api/v1/behavior/events/{ev_id}/amend",
        headers=pi_h,
        json={"end_time_sec": 28.0, "reason": "Verified frame boundary correction"},
    )
    assert amend.status_code == 200
    detail2 = client.get(f"/api/v1/behavior/sessions/{sid}", headers=pi_h).json()
    assert detail2["events"][0]["is_original"] is False
    assert detail2["events"][0]["revision_count"] == 1


def test_strict_per_user_data_isolation(client):
    # Register two separate real researcher accounts
    r1 = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@lab.test", "full_name": "Alice Lab", "password": "password123", "role": "Researcher"},
    )
    r2 = client.post(
        "/api/v1/auth/register",
        json={"email": "bob@lab.test", "full_name": "Bob Lab", "password": "password123", "role": "Researcher"},
    )
    assert r1.status_code == 201 and r2.status_code == 201
    alice_h = {"Authorization": f"Bearer {r1.json()['access_token']}"}
    bob_h = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    # New real users start with completely empty isolated workspaces (no demo project leakage)
    assert client.get("/api/v1/projects", headers=alice_h).json() == []
    assert client.get("/api/v1/projects", headers=bob_h).json() == []

    # Alice creates a private project + group dose plan with manual weights
    ap = client.post(
        "/api/v1/projects",
        headers=alice_h,
        json={
            "title": "Alice Private Study",
            "pi_name": "Dr. Alice",
            "groups": [{"name": "Test Group", "code": "TST", "target_sample_size": 3}],
        },
    )
    assert ap.status_code == 201
    apid = ap.json()["id"]
    agid = ap.json()["groups"][0]["id"]

    dp = client.post(
        "/api/v1/doses/plans",
        headers=alice_h,
        json={
            "project_id": apid,
            "group_id": agid,
            "drug_name": "Extract A",
            "prescribed_dose": 400,
            "dose_unit": "mg/kg",
            "manual_weights_g": [200, 210, 190],
        },
    )
    assert dp.status_code == 201
    assert dp.json()["summary"]["dose_only_mode"] is True
    assert dp.json()["summary"]["active_animal_count"] == 3
    assert dp.json()["summary"]["animal_doses"][0]["drug_dose_mg"] == 80.0

    # Bob CANNOT see or access ANY of Alice's data
    assert client.get("/api/v1/projects", headers=bob_h).json() == []
    assert client.get(f"/api/v1/projects/{apid}", headers=bob_h).status_code == 404
    assert client.get(f"/api/v1/subjects/project/{apid}", headers=bob_h).status_code == 404
    assert client.get(f"/api/v1/subjects/project/{apid}/weights", headers=bob_h).status_code == 404
    assert client.get(f"/api/v1/doses/project/{apid}", headers=bob_h).status_code == 404
    assert client.get(f"/api/v1/randomization/project/{apid}", headers=bob_h).status_code == 404
    assert client.get(f"/api/v1/behavior/project/{apid}/sessions", headers=bob_h).status_code == 404
    assert client.get(f"/api/v1/audit?project_id={apid}", headers=bob_h).status_code == 404
    assert client.delete(f"/api/v1/projects/{apid}", headers=bob_h).status_code == 404

    # Bob's overview & audit trail only contain Bob's own activity
    bob_ov = client.get("/api/v1/projects/dashboard/overview", headers=bob_h).json()
    assert bob_ov["metrics"]["total_projects"] == 0
    assert bob_ov["metrics"]["registered_animals"] == 0
    bob_audit = client.get("/api/v1/audit", headers=bob_h).json()
    assert all(a["user_name"] == "Bob Lab" for a in bob_audit)

    # Alice CAN delete her own project even with Researcher role
    assert client.delete(f"/api/v1/projects/{apid}", headers=alice_h).status_code == 204
    assert client.get("/api/v1/projects", headers=alice_h).json() == []


def test_sex_id_endpoints(client):
    pi_h = _login(client, "pi@prelab.demo")
    st = client.get("/api/v1/sex-id/status", headers=pi_h)
    assert st.status_code == 200
    assert "ai_configured" in st.json()

    projects = client.get("/api/v1/projects", headers=pi_h).json()
    subjects = client.get(f"/api/v1/subjects/project/{projects[0]['id']}", headers=pi_h).json()
    sid = subjects[0]["id"]
    applied = client.post(
        "/api/v1/sex-id/apply",
        headers=pi_h,
        json={"subject_id": sid, "confirmed_sex": "Male", "method": "AGD Ruler", "agd_mm": 12.5, "notes": "Test AGD log"},
    )
    assert applied.status_code == 200
    assert applied.json()["sex"] == "Male"
    assert applied.json()["agd_index"] is not None


def test_forgot_and_reset_password_otp(client, monkeypatch):
    from app.routers import auth as auth_router

    # Register fresh user
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "resetme@lab.test", "full_name": "Reset User", "password": "oldpassword1", "role": "Researcher"},
    )
    assert reg.status_code == 201

    # Mock SMTP configured & capture sent OTP
    captured: dict[str, str] = {}

    def fake_send(*, to_email, full_name, otp_code, expiry_minutes=10):
        captured["to"] = to_email
        captured["otp"] = otp_code

    monkeypatch.setattr(auth_router, "is_smtp_configured", lambda: True)
    monkeypatch.setattr(auth_router, "send_otp_email", fake_send)

    # Request OTP
    r_req = client.post("/api/v1/auth/forgot-password", json={"email": "resetme@lab.test"})
    assert r_req.status_code == 200
    assert len(captured["otp"]) == 6
    assert captured["otp"] not in r_req.text  # Never leak OTP in API response!

    # Unknown email returns same generic 200 message (anti-enumeration)
    r_unk = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@lab.test"})
    assert r_unk.status_code == 200

    # Wrong OTP rejected
    r_bad = client.post(
        "/api/v1/auth/reset-password",
        json={"email": "resetme@lab.test", "otp": "000000" if captured["otp"] != "000000" else "111111", "new_password": "newpassword2"},
    )
    assert r_bad.status_code == 400

    # Correct OTP succeeds
    r_ok = client.post(
        "/api/v1/auth/reset-password",
        json={"email": "resetme@lab.test", "otp": captured["otp"], "new_password": "newpassword2"},
    )
    assert r_ok.status_code == 200

    # Reusing OTP fails
    r_reuse = client.post(
        "/api/v1/auth/reset-password",
        json={"email": "resetme@lab.test", "otp": captured["otp"], "new_password": "newpassword3"},
    )
    assert r_reuse.status_code == 400

    # Old password fails, new password succeeds
    assert client.post("/api/v1/auth/login", json={"email": "resetme@lab.test", "password": "oldpassword1"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "resetme@lab.test", "password": "newpassword2"}).status_code == 200


def test_tab_excel_exports_and_isolation(client):
    xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    pi_h = _login(client, "pi@prelab.demo")
    obs_h = _login(client, "observer@prelab.demo")

    # Isolated real user to verify 404 ownership checks on Excel exports
    r_other = client.post(
        "/api/v1/auth/register",
        json={"email": "otherxlsx@lab.test", "full_name": "Other User", "password": "password123", "role": "Researcher"},
    )
    assert r_other.status_code == 201
    other_h = {"Authorization": f"Bearer {r_other.json()['access_token']}"}

    projects = client.get("/api/v1/projects", headers=pi_h).json()
    pid = projects[0]["id"]
    runs = client.get(f"/api/v1/randomization/project/{pid}", headers=pi_h).json()
    run_id = runs[0]["id"]

    tab_urls = [
        f"/api/v1/reports/project/{pid}/projects/xlsx",
        f"/api/v1/reports/project/{pid}/subjects/xlsx",
        f"/api/v1/reports/project/{pid}/weights/xlsx",
        f"/api/v1/reports/project/{pid}/doses/xlsx",
        f"/api/v1/reports/project/{pid}/consolidated/xlsx",
        f"/api/v1/randomization/{run_id}/export/xlsx",
        f"/api/v1/behavior/project/{pid}/export/xlsx",
        f"/api/v1/reports/audit/xlsx?project_id={pid}",
    ]
    for url in tab_urls:
        resp = client.get(url, headers=pi_h)
        assert resp.status_code == 200, f"{url} returned {resp.status_code}: {resp.text}"
        assert xlsx_mime in resp.headers.get("content-type", ""), f"Bad content-type for {url}"
        assert resp.content[:2] == b"PK", f"Not a valid xlsx zip for {url}"
        # Another user cannot export PI's project Excel files
        assert client.get(url, headers=other_h).status_code == 404, f"Isolation failed for {url}"

    # Observer can download non-admin Excel tabs (blinded), forbidden on audit trail
    for url in (
        f"/api/v1/reports/project/{pid}/projects/xlsx",
        f"/api/v1/reports/project/{pid}/subjects/xlsx",
        f"/api/v1/reports/project/{pid}/weights/xlsx",
        f"/api/v1/reports/project/{pid}/consolidated/xlsx",
        f"/api/v1/randomization/{run_id}/export/xlsx",
    ):
        resp_obs = client.get(url, headers=obs_h)
        assert resp_obs.status_code == 200, f"Observer blocked on {url}"
    assert client.get(f"/api/v1/reports/audit/xlsx?project_id={pid}", headers=obs_h).status_code == 403


def test_body_weights_preserve_group_creation_order(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "grporder@lab.test", "full_name": "Order User", "password": "password123", "role": "Researcher"},
    )
    assert reg.status_code == 201
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    proj = client.post(
        "/api/v1/projects",
        headers=h,
        json={
            "title": "Group Order Study",
            "pi_name": "Dr. Order",
            "groups": [
                {"name": "Normal Control", "code": "NC", "target_sample_size": 2},
                {"name": "Negative Control", "code": "-VE", "target_sample_size": 2},
                {"name": "Treatment 1", "code": "T1", "target_sample_size": 2},
            ],
        },
    ).json()
    pid = proj["id"]
    g_nc, g_neg, g_t1 = proj["groups"][0]["id"], proj["groups"][1]["id"], proj["groups"][2]["id"]
    for aid, gid in [("-VE-01", g_neg), ("T1-01", g_t1), ("NC-01", g_nc), ("NC-02", g_nc), ("-VE-02", g_neg)]:
        assert client.post(
            f"/api/v1/subjects/project/{pid}",
            headers=h,
            json={"animal_id": aid, "species": "Rat", "strain": "Wistar", "sex": "Male", "baseline_weight_g": 150.0, "group_id": gid},
        ).status_code == 201

    weights = client.get(f"/api/v1/subjects/project/{pid}/weights", headers=h).json()
    assert [w["animal_id"] for w in weights] == ["NC-01", "NC-02", "-VE-01", "-VE-02", "T1-01"]


def test_disease_detection_and_evaluation_parameters(client):
    # Suggest endpoint detects T2DM, MASLD, PCOS, and returns False for generic titles
    s_t2dm = client.get("/api/v1/evaluations/suggest?title=DPP-4+Inhibitory+Activity+in+T2DM+Rats").json()
    assert s_t2dm["detected"] is True
    assert s_t2dm["primary_model"]["id"] == "t2dm"
    assert any(p["key"] == "ogtt" for p in s_t2dm["suggested_parameters"])

    s_pcos = client.get("/api/v1/evaluations/suggest?title=Letrozole+Induced+PCOS+in+Wistar+Rats").json()
    assert s_pcos["detected"] is True
    assert s_pcos["primary_model"]["id"] == "pcos"
    assert any(p["key"] == "lh_fsh_ratio" for p in s_pcos["suggested_parameters"])

    s_none = client.get("/api/v1/evaluations/suggest?title=General+Pilot+Cohort+Study").json()
    assert s_none["detected"] is False

    # Create isolated user with T2DM project + FBG & OGTT parameters
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "evaluser@lab.test", "full_name": "Eval User", "password": "password123", "role": "Researcher"},
    )
    reg2 = client.post(
        "/api/v1/auth/register",
        json={"email": "evalother@lab.test", "full_name": "Other User", "password": "password123", "role": "Researcher"},
    )
    h1 = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    h2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}

    proj = client.post(
        "/api/v1/projects",
        headers=h1,
        json={
            "title": "Antidiabetic Study in HFD/STZ T2DM Rats",
            "pi_name": "Dr. Eval",
            "evaluation_parameters": [
                {"key": "fbg", "label": "Fasting Blood Glucose", "unit": "mg/dL", "category": "Glycemic", "input_type": "numeric"},
                {"key": "ogtt", "label": "OGTT", "unit": "mg/dL", "category": "Glycemic", "input_type": "ogtt", "timepoints": [0, 30, 60, 120]},
            ],
            "groups": [{"name": "Normal Control", "code": "NC", "target_sample_size": 2}],
        },
    ).json()
    pid = proj["id"]
    assert proj["detected_disease"] == "t2dm"
    assert len(proj["evaluation_parameters_json"]) == 2

    subj = client.post(
        f"/api/v1/subjects/project/{pid}",
        headers=h1,
        json={"animal_id": "NC-01", "species": "Rat", "strain": "Wistar", "sex": "Male", "baseline_weight_g": 180.0, "group_id": proj["groups"][0]["id"]},
    ).json()
    sid = subj["id"]

    # Save FBG reading
    assert client.post(
        f"/api/v1/evaluations/project/{pid}/records/batch",
        headers=h1,
        json={
            "parameter_key": "fbg",
            "parameter_label": "Fasting Blood Glucose",
            "unit": "mg/dL",
            "recorded_date": "2026-12-31",
            "day_label": "Day 0",
            "entries": [{"subject_id": sid, "value_numeric": 95.5}],
        },
    ).status_code == 201

    # Save OGTT multi-timepoint reading -> verify trapezoidal AUC
    # 0->30: (100+200)/2 * 30 = 4500; 30->60: (200+150)/2 * 30 = 5250; 60->120: (150+100)/2 * 60 = 7500 => total = 17250
    assert client.post(
        f"/api/v1/evaluations/project/{pid}/records/batch",
        headers=h1,
        json={
            "parameter_key": "ogtt",
            "parameter_label": "OGTT",
            "unit": "mg/dL",
            "recorded_date": "2026-12-31",
            "day_label": "Day 0",
            "entries": [{"subject_id": sid, "timepoint_values": {"0": 100, "30": 200, "60": 150, "120": 100}}],
        },
    ).status_code == 201

    # Save Fasting Insulin (FI) -> verifies HOMA-IR auto-calculated = (95.5 * 16.2) / 405 = 3.82
    ins_resp = client.post(
        f"/api/v1/evaluations/project/{pid}/records/batch",
        headers=h1,
        json={
            "parameter_key": "serum_insulin",
            "parameter_label": "Fasting / Serum Insulin (FI)",
            "unit": "µIU/mL",
            "recorded_date": "2026-12-31",
            "day_label": "Day 0",
            "entries": [{"subject_id": sid, "value_numeric": 16.2}],
        },
    )
    assert ins_resp.status_code == 201
    assert ins_resp.json()["auto_homa_ir"] == 1

    recs = client.get(f"/api/v1/evaluations/project/{pid}/records", headers=h1).json()["records"]
    ogtt_rec = next(r for r in recs if r["parameter_key"] == "ogtt")
    assert ogtt_rec["computed_auc"] == 17250.0
    homa_rec = next(r for r in recs if r["parameter_key"] == "homa_ir")
    assert homa_rec["value_numeric"] == 3.82

    # Isolation check: other user gets 404
    assert client.get(f"/api/v1/evaluations/project/{pid}/records", headers=h2).status_code == 404
    assert client.get(f"/api/v1/evaluations/project/{pid}/export/xlsx", headers=h2).status_code == 404

    # Excel export valid zip
    xlsx = client.get(f"/api/v1/evaluations/project/{pid}/export/xlsx", headers=h1)
    assert xlsx.status_code == 200
    assert xlsx.content[:2] == b"PK"
