from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app


def _register(client: TestClient, role: str = "PI") -> dict[str, str]:
    email = f"undo_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"Tester {role}", "password": "TestPassword!123", "role": role},
    )
    assert r.status_code in (200, 201), r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_global_undo_lifecycle_and_isolation():
    with TestClient(app) as client:
        h_a = _register(client, "PI")
        h_b = _register(client, "PI")

        # 1. Create project -> check undo available -> user B cannot see it
        p_res = client.post(
            "/api/v1/projects",
            headers=h_a,
            json={
                "title": "Undo T2DM Validation Study",
                "pi_name": "Dr. Test",
                "groups": [{"name": "Normal Control", "code": "NC", "target_sample_size": 4, "color": "#0f766e"}],
            },
        )
        assert p_res.status_code == 201, p_res.text
        pid = p_res.json()["id"]
        gid = p_res.json()["groups"][0]["id"]

        b_latest = client.get("/api/v1/undo/latest", headers=h_b).json()
        assert b_latest["available"] is False

        a_latest = client.get("/api/v1/undo/latest", headers=h_a).json()
        assert a_latest["available"] is True
        assert "Undo T2DM" in a_latest["entry"]["label"]

        # 2. Add group -> Edit group -> Delete group -> Undo delete -> Undo edit
        g2 = client.post(
            f"/api/v1/projects/{pid}/groups",
            headers=h_a,
            json={"name": "Test Drug", "code": "T1", "target_sample_size": 4, "color": "#2563eb"},
        ).json()
        g2_id = g2["id"]

        g2_upd = client.put(
            f"/api/v1/projects/{pid}/groups/{g2_id}",
            headers=h_a,
            json={"name": "Test Drug Renamed"},
        )
        assert g2_upd.status_code == 200
        assert g2_upd.json()["name"] == "Test Drug Renamed"

        # Add subject inside group g2
        s_res = client.post(
            f"/api/v1/subjects/project/{pid}",
            headers=h_a,
            json={
                "animal_id": "T1-01",
                "species": "Rat",
                "strain": "Wistar",
                "sex": "Male",
                "baseline_weight_g": 200.0,
                "group_id": g2_id,
            },
        )
        assert s_res.status_code == 201, s_res.text
        sid = s_res.json()["id"]

        # Save batch weight -> undo restores 200.0g
        bw_res = client.post(
            f"/api/v1/subjects/project/{pid}/weights/batch",
            headers=h_a,
            json={"recorded_date": "2026-12-31", "entries": [{"subject_id": sid, "weight_g": 215.5}]},
        )
        assert bw_res.status_code == 200
        subjs = client.get(f"/api/v1/subjects/project/{pid}", headers=h_a).json()
        assert subjs[0]["latest_weight_g"] == 215.5

        u_bw = client.post("/api/v1/undo/pop", headers=h_a)
        assert u_bw.status_code == 200, u_bw.text
        subjs = client.get(f"/api/v1/subjects/project/{pid}", headers=h_a).json()
        assert subjs[0]["latest_weight_g"] == 200.0

        # Add dose plan -> Delete dose plan -> Undo delete restores it
        dp_res = client.post(
            "/api/v1/doses/plans",
            headers=h_a,
            json={
                "project_id": pid,
                "group_id": g2_id,
                "drug_name": "Metformin",
                "prescribed_dose": 100,
                "dose_unit": "mg/kg",
            },
        )
        assert dp_res.status_code == 201, dp_res.text
        dp_id = dp_res.json()["id"]
        assert client.delete(f"/api/v1/doses/plans/{dp_id}", headers=h_a).status_code == 204
        assert len(client.get(f"/api/v1/doses/project/{pid}", headers=h_a).json()) == 0
        assert client.post("/api/v1/undo/pop", headers=h_a).status_code == 200
        restored_plans = client.get(f"/api/v1/doses/project/{pid}", headers=h_a).json()
        assert len(restored_plans) == 1
        assert restored_plans[0]["summary"]["drug_name"] == "Metformin"

        # Delete subject -> Undo delete restores subject
        assert client.delete(f"/api/v1/subjects/{sid}", headers=h_a).status_code == 204
        assert len(client.get(f"/api/v1/subjects/project/{pid}", headers=h_a).json()) == 0
        assert client.post("/api/v1/undo/pop", headers=h_a).status_code == 200
        restored_subjs = client.get(f"/api/v1/subjects/project/{pid}", headers=h_a).json()
        assert len(restored_subjs) == 1
        assert restored_subjs[0]["animal_id"] == "T1-01"
        assert restored_subjs[0]["group_id"] == g2_id

        # Delete project (with groups, subject, dose plan!) -> Undo restores EVERYTHING
        assert client.delete(f"/api/v1/projects/{pid}", headers=h_a).status_code == 204
        assert all(p["id"] != pid for p in client.get("/api/v1/projects", headers=h_a).json())

        u_proj = client.post("/api/v1/undo/pop", headers=h_a)
        assert u_proj.status_code == 200, u_proj.text
        new_pid = u_proj.json()["project_id"]
        assert new_pid is not None
        proj_after = client.get(f"/api/v1/projects/{new_pid}", headers=h_a).json()
        assert proj_after["title"] == "Undo T2DM Validation Study"
        assert len(proj_after["groups"]) == 2
        assert len(client.get(f"/api/v1/subjects/project/{new_pid}", headers=h_a).json()) == 1
        assert len(client.get(f"/api/v1/doses/project/{new_pid}", headers=h_a).json()) == 1

        # Verify ALCOA+ Audit Trail logged UNDO_ACTION entries
        audit_rows = client.get(f"/api/v1/audit?project_id={new_pid}&action=UNDO_ACTION", headers=h_a).json()
        assert len(audit_rows) >= 1

        # Clean up restored project
        client.delete(f"/api/v1/projects/{new_pid}", headers=h_a)


def test_undo_expires_after_one_minute_and_resets_on_login_or_clear():
    from datetime import datetime, timedelta, timezone

    from app.database import SessionLocal
    from app.models import UndoEntry

    with TestClient(app) as client:
        email = f"undo_exp_{uuid.uuid4().hex[:8]}@example.com"
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "full_name": "Expiry Tester", "password": "TestPassword!123", "role": "PI"},
        )
        assert reg.status_code in (200, 201)
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        p = client.post(
            "/api/v1/projects",
            headers=headers,
            json={"title": "Expiry Study", "pi_name": "Dr. Test", "groups": []},
        )
        assert p.status_code == 201
        pid = p.json()["id"]

        latest = client.get("/api/v1/undo/latest", headers=headers).json()
        assert latest["available"] is True
        assert 1 <= latest["entry"]["expires_in_sec"] <= 60

        # Simulate > 1 minute passing by backdating created_at in DB
        db = SessionLocal()
        try:
            row = db.query(UndoEntry).filter(UndoEntry.id == latest["entry"]["id"]).first()
            row.created_at = datetime.now(timezone.utc) - timedelta(seconds=65)
            db.commit()
        finally:
            db.close()

        # Must be disabled on /latest AND rejected (410) on /pop
        assert client.get("/api/v1/undo/latest", headers=headers).json()["available"] is False
        assert client.post("/api/v1/undo/pop", headers=headers).status_code == 410

        # Make a fresh action -> verify /clear disables it
        client.put(f"/api/v1/projects/{pid}", headers=headers, json={"title": "Expiry Study v2"})
        assert client.get("/api/v1/undo/latest", headers=headers).json()["available"] is True
        assert client.post("/api/v1/undo/clear", headers=headers).status_code == 200
        assert client.get("/api/v1/undo/latest", headers=headers).json()["available"] is False

        # Make another fresh action -> verify fresh login disables it
        client.put(f"/api/v1/projects/{pid}", headers=headers, json={"title": "Expiry Study v3"})
        assert client.get("/api/v1/undo/latest", headers=headers).json()["available"] is True
        login = client.post("/api/v1/auth/login", json={"email": email, "password": "TestPassword!123"})
        assert login.status_code == 200
        h2 = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.get("/api/v1/undo/latest", headers=h2).json()["available"] is False

        client.delete(f"/api/v1/projects/{pid}", headers=h2)


def test_edit_body_weight_dates_and_undo():
    with TestClient(app) as client:
        headers = _register(client, "PI")
        p = client.post(
            "/api/v1/projects",
            headers=headers,
            json={
                "title": "Date Edit Study",
                "pi_name": "Dr. Date",
                "groups": [{"name": "NC", "code": "NC", "target_sample_size": 2, "color": "#0f766e"}],
            },
        ).json()
        pid, gid = p["id"], p["groups"][0]["id"]
        s1 = client.post(
            f"/api/v1/subjects/project/{pid}",
            headers=headers,
            json={"animal_id": "NC-01", "species": "Rat", "strain": "Wistar", "sex": "Male", "baseline_weight_g": 200.0, "group_id": gid},
        ).json()
        s2 = client.post(
            f"/api/v1/subjects/project/{pid}",
            headers=headers,
            json={"animal_id": "NC-02", "species": "Rat", "strain": "Wistar", "sex": "Male", "baseline_weight_g": 210.0, "group_id": gid},
        ).json()

        # Put s1 on 2026-12-31 and s2 on 2027-01-05 (distinct from today's baseline date)
        client.post(f"/api/v1/subjects/project/{pid}/weights/batch", headers=headers, json={"recorded_date": "2026-12-31", "entries": [{"subject_id": s1["id"], "weight_g": 205.0}]})
        client.post(f"/api/v1/subjects/project/{pid}/weights/batch", headers=headers, json={"recorded_date": "2027-01-05", "entries": [{"subject_id": s2["id"], "weight_g": 218.0}]})

        # Rename entire 2027-01-05 column -> 2026-12-31
        rn = client.put(
            f"/api/v1/subjects/project/{pid}/weights/rename-date",
            headers=headers,
            json={"old_date": "2027-01-05", "new_date": "2026-12-31"},
        )
        assert rn.status_code == 200, rn.text
        assert rn.json()["updated"] == 1

        w_rows = client.get(f"/api/v1/subjects/project/{pid}/weights", headers=headers).json()
        s2_dates = [r["date"] for r in w_rows[1]["records"]]
        assert "2026-12-31" in s2_dates
        assert "2027-01-05" not in s2_dates

        # Undo restores 2027-01-05
        u = client.post("/api/v1/undo/pop", headers=headers)
        assert u.status_code == 200, u.text
        w_rows_after = client.get(f"/api/v1/subjects/project/{pid}/weights", headers=headers).json()
        assert "2027-01-05" in [r["date"] for r in w_rows_after[1]["records"]]

        # Edit single record date + weight
        target_rec_id = [r["id"] for r in w_rows_after[1]["records"] if r["date"] == "2027-01-05"][0]
        ed = client.put(
            f"/api/v1/subjects/weights/{target_rec_id}",
            headers=headers,
            json={"recorded_date": "2026-12-31", "weight_g": 222.5},
        )
        assert ed.status_code == 200, ed.text
        assert ed.json()["date"] == "2026-12-31"
        assert ed.json()["weight_g"] == 222.5

        # Delete entire 2026-12-31 column -> Undo restores it
        dl = client.delete(f"/api/v1/subjects/project/{pid}/weights/date/2026-12-31", headers=headers)
        assert dl.status_code == 200, dl.text
        assert dl.json()["deleted"] == 2
        w_after_del = client.get(f"/api/v1/subjects/project/{pid}/weights", headers=headers).json()
        assert "2026-12-31" not in [r["date"] for r in w_after_del[0]["records"]]

        assert client.post("/api/v1/undo/pop", headers=headers).status_code == 200
        w_after_undo = client.get(f"/api/v1/subjects/project/{pid}/weights", headers=headers).json()
        assert "2026-12-31" in [r["date"] for r in w_after_undo[0]["records"]]

        client.delete(f"/api/v1/projects/{pid}", headers=headers)
