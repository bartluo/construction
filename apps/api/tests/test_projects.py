"""Demo projects are isolated in memory and never use infrastructure connections."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app

BASE = "/api/v1/projects"


def test_project_crud_search_status_and_cursor() -> None:
    with TestClient(create_app()) as client:
        first = client.post(BASE, json={"code": "A", "name": "Alpha", "start_date": "2026-01-01"})
        assert first.status_code == 201
        project = first.json()["data"]
        assert "runtime-only" in first.json()["notice"]
        assert first.json()["request_id"] == first.headers["X-Request-ID"]
        second = client.post(BASE, json={"code": "B", "name": "Beta", "status": "paused"})
        assert second.status_code == 201
        assert client.get(f"{BASE}/{project['id']}").json()["data"] == project

        page = client.get(BASE, params={"limit": 1}).json()
        assert [item["code"] for item in page["data"]] == ["A"]
        assert page["page"] == {
            "limit": 1, "has_more": True, "next_cursor": "1",
            "page": 1, "total": 2, "total_pages": 2,
        }
        following = client.get(BASE, params={"limit": 1, "cursor": "1"}).json()
        assert [item["code"] for item in following["data"]] == ["B"]
        assert following["page"]["has_more"] is False
        numbered = client.get(BASE, params={"page": 2, "limit": 1}).json()
        assert numbered["data"] == following["data"]
        assert numbered["page"]["page"] == 2
        assert numbered["page"]["total_pages"] == 2
        beyond = client.get(BASE, params={"page": 3, "limit": 1}).json()
        assert beyond["data"] == []
        assert beyond["page"]["total"] == 2
        assert client.get(BASE, params={"status": "paused", "page": 1, "limit": 1}).json()[
            "page"
        ]["total"] == 1
        assert len(client.get(BASE, params={"search": "alp"}).json()["data"]) == 1
        assert len(client.get(BASE, params={"search": "b"}).json()["data"]) == 1
        assert len(client.get(BASE, params={"status": "paused"}).json()["data"]) == 1

        changed = client.patch(f"{BASE}/{project['id']}", json={"name": "Renamed"})
        assert changed.status_code == 200
        assert changed.json()["data"]["created_at"] == project["created_at"]
        assert changed.json()["data"]["updated_at"] > project["updated_at"]
        assert changed.json()["data"]["start_date"] == "2026-01-01"
        assert client.delete(f"{BASE}/{project['id']}").status_code == 200
        assert client.get(f"{BASE}/{project['id']}").status_code == 404
        assert client.post(BASE, json={"code": "A", "name": "Reusable"}).status_code == 201


def test_validation_conflicts_and_unified_errors() -> None:
    with TestClient(create_app()) as client:
        created = client.post(BASE, json={"code": "X", "name": "One", "end_date": "2026-01-02"})
        project = created.json()["data"]
        duplicate = client.post(BASE, json={"code": "X", "name": "Two"})
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "CONFLICT"
        assert client.post(BASE, json={"code": "Y", "name": "Two"}).status_code == 201
        assert client.patch(f"{BASE}/{project['id']}", json={"code": "Y"}).status_code == 409
        invalid = client.patch(f"{BASE}/{project['id']}", json={"start_date": "2026-02-01"})
        assert invalid.status_code == 422
        assert invalid.json()["error"]["code"] == "BUSINESS_RULE_VIOLATED"
        assert client.get(f"{BASE}/{project['id']}").json()["data"]["start_date"] is None
        invalid_dates = {"code": "Z", "name": "Bad", "start_date": "2027-01-01",
                         "end_date": "2026-01-01"}
        assert client.post(BASE, json=invalid_dates).status_code == 422
        for params in ({"limit": 0}, {"limit": 101}, {"page": 0},
                       {"cursor": "abc"}, {"cursor": "-1"}):
            assert client.get(BASE, params=params).status_code == 422
        assert client.patch(f"{BASE}/{project['id']}", json={"name": ""}).status_code == 422
        assert client.delete(f"{BASE}/missing").json()["error"]["code"] == "NOT_FOUND"


def test_member_lifecycle_and_project_cascade() -> None:
    with TestClient(create_app()) as client:
        project_id = client.post(BASE, json={"code": "M", "name": "Members"}).json()["data"]["id"]
        url = f"{BASE}/{project_id}/members"
        assert client.get(url).json()["data"] == []
        added = client.post(url, json={"name": "Alice", "role": "manager", "status": "active"})
        assert added.status_code == 201
        member = added.json()["data"]
        assert member["project_id"] == project_id
        assert client.get(url).json()["data"] == [member]
        assert client.get(url).json()["page"]["has_more"] is False
        other = client.post(url, json={"name": "Bob", "role": "engineer"}).json()["data"]
        assert [m["id"] for m in client.get(url, params={"search": "ALI"}).json()["data"]] == [
            member["id"]
        ]
        assert [m["id"] for m in client.get(url, params={"search": "eng"}).json()["data"]] == [
            other["id"]
        ]
        members_page = client.get(url, params={"page": 2, "limit": 1}).json()
        assert [m["id"] for m in members_page["data"]] == [other["id"]]
        assert members_page["page"]["total_pages"] == 2
        assert members_page["page"]["total"] == 2
        changed = client.patch(f"{url}/{member['id']}", json={"role": "lead", "status": "away"})
        assert changed.status_code == 200
        assert changed.json()["data"]["name"] == "Alice"
        assert changed.json()["data"]["role"] == "lead"
        assert changed.json()["data"]["status"] == "away"
        assert changed.json()["data"]["updated_at"] > member["updated_at"]
        assert client.get(url, params={"search": "lead"}).json()["data"] == [changed.json()["data"]]
        assert client.patch(f"{url}/{member['id']}", json={"role": ""}).status_code == 422
        assert client.patch(f"{url}/{member['id']}", json={"status": None}).status_code == 422
        assert client.patch(f"{url}/missing", json={"role": "lead"}).status_code == 404
        assert client.post(url, json={"name": "", "role": "manager"}).status_code == 422
        assert client.delete(f"{url}/missing").status_code == 404
        assert client.delete(f"{url}/{member['id']}").status_code == 200
        assert [m["id"] for m in client.get(url).json()["data"]] == [other["id"]]
        client.delete(f"{BASE}/{project_id}")
        assert client.get(url).status_code == 404
        assert client.post(url, json={"name": "A", "role": "B"}).status_code == 404


def test_missing_projects_and_members_have_request_id_in_error_envelope() -> None:
    with TestClient(create_app()) as client:
        missing_url = f"{BASE}/missing"
        project_id = client.post(BASE, json={"code": "P", "name": "Present"}).json()["data"]["id"]
        member_url = f"{BASE}/{project_id}/members"
        cases = (
            ("get", missing_url, None),
            ("patch", missing_url, {"name": "New"}),
            ("delete", missing_url, None),
            ("get", f"{missing_url}/members", None),
            ("post", f"{missing_url}/members", {"name": "A", "role": "B"}),
            ("patch", f"{missing_url}/members/missing", {"role": "Lead"}),
            ("delete", f"{missing_url}/members/missing", None),
            ("patch", f"{member_url}/missing", {"role": "Lead"}),
            ("delete", f"{member_url}/missing", None),
        )
        for method, url, payload in cases:
            response = client.request(
                method, url, json=payload, headers={"X-Request-ID": "missing-req"},
            )
            assert response.status_code == 404
            assert response.json() == {
                "error": {"code": "NOT_FOUND", "message": response.json()["error"]["message"],
                          "details": []},
                "request_id": "missing-req",
            }
            assert response.headers["X-Request-ID"] == "missing-req"


def test_repository_is_per_app_and_lives_across_requests_only_within_app() -> None:
    first_app = create_app()
    second_app = create_app()
    with TestClient(first_app) as first, TestClient(second_app) as second:
        project = first.post(BASE, json={"code": "LOCAL", "name": "Only first"}).json()["data"]
        project_url = f"{BASE}/{project['id']}"
        member = first.post(f"{project_url}/members", json={"name": "Alice", "role": "Lead"})
        assert member.status_code == 201
        assert first.get(project_url).json()["data"] == project
        assert first.get(f"{project_url}/members").json()["data"] == [member.json()["data"]]
        assert second.get(BASE).json()["data"] == []
        assert second.get(project_url).status_code == 404
        spec = first.get("/api/v1/openapi.json").json()
        assert "no authentication or permissions" in spec["paths"][BASE]["post"]["description"]
    with TestClient(first_app) as first_again:
        assert first_again.get(project_url).json()["data"] == project
    with TestClient(create_app()) as fresh:
        assert fresh.get(BASE).json()["data"] == []
        assert fresh.get(project_url).status_code == 404
