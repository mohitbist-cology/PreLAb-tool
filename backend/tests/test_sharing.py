from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app


def _register(client: TestClient, role: str = "Researcher") -> tuple[str, dict[str, str]]:
    email = f"share_{role.lower()}_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"User {role}", "password": "TestPassword!123", "role": role},
    )
    assert r.status_code in (200, 201), r.text
    return email, {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_pi_researcher_email_invite_permissions_and_lab_code():
    with TestClient(app) as client:
        _, h_res = _register(client, "Researcher")
        pi_email, h_pi = _register(client, "PI")
        _, h_stranger = _register(client, "PI")
        obs_email, h_obs = _register(client, "Observer")

        # 1. Researcher creates a private project
        p = client.post(
            "/api/v1/projects",
            headers=h_res,
            json={
                "title": "Shared T2DM Study",
                "pi_name": "Dr. Supervisor",
                "groups": [{"name": "Normal Control", "code": "NC", "target_sample_size": 4, "color": "#0f766e"}],
            },
        )
        assert p.status_code == 201, p.text
        pid = p.json()["id"]
        gid = p.json()["groups"][0]["id"]

        # Unrelated user gets 404
        assert client.get(f"/api/v1/projects/{pid}", headers=h_stranger).status_code == 404
        assert client.get(f"/api/v1/projects/{pid}", headers=h_pi).status_code == 404

        # 2. Researcher invites PI with View Only permission
        inv = client.post(
            f"/api/v1/sharing/project/{pid}/invite",
            headers=h_res,
            json={"email": pi_email, "permission": "view"},
        )
        assert inv.status_code == 201, inv.text
        member_id = inv.json()["id"]
        assert inv.json()["status"] == "pending"

        # PI sees pending invite, still cannot access project before accepting
        pi_invites = client.get("/api/v1/sharing/invitations", headers=h_pi).json()
        assert len(pi_invites) == 1
        assert client.get(f"/api/v1/projects/{pid}", headers=h_pi).status_code == 404

        # 3. PI accepts invite -> can read project, tagged shared & view-only
        acc = client.post(f"/api/v1/sharing/invitations/{member_id}/accept", headers=h_pi)
        assert acc.status_code == 200, acc.text
        pi_proj = client.get(f"/api/v1/projects/{pid}", headers=h_pi).json()
        assert pi_proj["is_shared"] is True
        assert pi_proj["access_level"] == "view"

        # PI can READ subjects, weights, audit
        assert client.get(f"/api/v1/subjects/project/{pid}", headers=h_pi).status_code == 200
        assert client.get(f"/api/v1/audit?project_id={pid}", headers=h_pi).status_code == 200

        # PI with View Only CANNOT write or delete (403!)
        assert client.post(
            f"/api/v1/subjects/project/{pid}",
            headers=h_pi,
            json={"animal_id": "NC-01", "species": "Rat", "strain": "Wistar", "sex": "Male", "baseline_weight_g": 200, "group_id": gid},
        ).status_code == 403
        assert client.delete(f"/api/v1/projects/{pid}", headers=h_pi).status_code == 403

        # 4. Upgrade PI to Edit -> can add animal, STILL cannot delete project (owner-only!)
        upd = client.patch(
            f"/api/v1/sharing/project/{pid}/members/{member_id}",
            headers=h_res,
            json={"permission": "edit"},
        )
        assert upd.status_code == 200
        assert client.post(
            f"/api/v1/subjects/project/{pid}",
            headers=h_pi,
            json={"animal_id": "NC-01", "species": "Rat", "strain": "Wistar", "sex": "Male", "baseline_weight_g": 200, "group_id": gid},
        ).status_code == 201
        assert client.delete(f"/api/v1/projects/{pid}", headers=h_pi).status_code == 403

        # 5. Revoke PI -> immediately 404 again
        assert client.delete(f"/api/v1/sharing/project/{pid}/members/{member_id}", headers=h_res).status_code == 204
        assert client.get(f"/api/v1/projects/{pid}", headers=h_pi).status_code == 404

        # 6. One-time Lab Code flow
        lc = client.post("/api/v1/sharing/lab-codes", headers=h_pi, json={"permission": "view"})
        assert lc.status_code == 201, lc.text
        code = lc.json()["code"]
        assert code.startswith("PL-")

        redeem = client.post(
            "/api/v1/sharing/lab-codes/redeem",
            headers=h_res,
            json={"code": code, "project_ids": [pid]},
        )
        assert redeem.status_code == 200, redeem.text
        assert redeem.json()["linked_projects"] == 1
        assert client.get(f"/api/v1/projects/{pid}", headers=h_pi).json()["access_level"] == "view"

        # Single-use Lab Code cannot be reused
        assert client.post(
            "/api/v1/sharing/lab-codes/redeem",
            headers=h_res,
            json={"code": code, "project_ids": [pid]},
        ).status_code == 404

        # 7. Linked Observer sees blinded group label, not real group name
        inv_o = client.post(
            f"/api/v1/sharing/project/{pid}/invite",
            headers=h_res,
            json={"email": obs_email, "permission": "view"},
        ).json()
        client.post(f"/api/v1/sharing/invitations/{inv_o['id']}/accept", headers=h_obs)
        obs_subjs = client.get(f"/api/v1/subjects/project/{pid}", headers=h_obs).json()
        assert len(obs_subjs) == 1
        assert obs_subjs[0]["group_name"] != "Normal Control"

        # 8. Clean up (owner deletes project)
        assert client.delete(f"/api/v1/projects/{pid}", headers=h_res).status_code == 204
