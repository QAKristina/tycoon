"""End-to-end API tests against a real (temporary) SQLite database."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # never read the developer's .env in tests
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        random_seed=42,
        ai_background=False,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def player(client: TestClient) -> dict[str, str]:
    response = client.post("/api/players", json={"university_name": "Integration University"})
    assert response.status_code == 201
    return {"X-Player-Id": response.json()["player_id"]}


def test_health_and_catalog(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    catalog = client.get("/api/catalog").json()
    ids = {i["id"] for i in catalog["items"]}
    assert {"small_classroom", "fist", "rubber_stamp", "ai_professor"} <= ids
    assert len(catalog["ranks"]) == 6
    assert any(a["id"] == "rector_simulator_2026" for a in catalog["achievements"])


def test_new_player_state(client: TestClient, player: dict[str, str]) -> None:
    state = client.get("/api/game", headers=player).json()
    assert state["university_name"] == "Integration University"
    assert state["resources"]["students"] == pytest.approx(1, abs=0.1)
    assert state["rank"]["title"] == "Student Representative"
    assert state["click_value"] == 1


def test_click_then_purchase_flow(client: TestClient, player: dict[str, str]) -> None:
    clicked = client.post("/api/game/click", json={"count": 10}, headers=player)
    assert clicked.status_code == 200
    assert clicked.json()["data"]["accepted"] == 10

    bought = client.post(
        "/api/game/purchase",
        json={"item_id": "small_classroom", "request_id": "purchase-0001"},
        headers=player,
    )
    assert bought.status_code == 200, bought.text
    body = bought.json()
    classroom = next(i for i in body["state"]["items"] if i["id"] == "small_classroom")
    assert classroom["level"] == 2
    assert body["state"]["resources"]["budget"] < 10
    assert "first_classroom" in body["state"]["achievements"]

    duplicate = client.post(
        "/api/game/purchase",
        json={"item_id": "small_classroom", "request_id": "purchase-0001"},
        headers=player,
    )
    assert duplicate.status_code == 409


@pytest.mark.parametrize(
    ("payload", "status"),
    [
        ({"item_id": "library"}, 400),  # not enough money
        ({"item_id": "computer_lab"}, 400),  # rank too low
        ({"item_id": "flux_capacitor"}, 404),
        ({"item_id": "small_classroom", "quantity": 0}, 400),
        ({"item_id": "small_classroom", "quantity": "lots"}, 422),
        ({"item_id": "DROP TABLE players"}, 422),
    ],
)
def test_invalid_purchases(
    client: TestClient, player: dict[str, str], payload: dict[str, object], status: int
) -> None:
    response = client.post("/api/game/purchase", json=payload, headers=player)
    assert response.status_code == status
    assert "detail" in response.json()


def test_client_cannot_send_money(client: TestClient, player: dict[str, str]) -> None:
    """Extra fields like a fake budget are simply ignored by the server."""
    response = client.post(
        "/api/game/click", json={"count": 1, "budget": 1e12, "earned": 1e12}, headers=player
    )
    assert response.json()["state"]["resources"]["budget"] < 20


@pytest.mark.parametrize("header", [{}, {"X-Player-Id": "not-a-valid-id"}])
def test_player_header_is_validated(client: TestClient, header: dict[str, str]) -> None:
    assert client.get("/api/game", headers=header).status_code == 422


def test_unknown_player_is_404(client: TestClient) -> None:
    assert client.get("/api/game", headers={"X-Player-Id": "f" * 32}).status_code == 404


def test_university_name_is_validated(client: TestClient) -> None:
    bad = client.post("/api/players", json={"university_name": "<script>alert(1)</script>"})
    assert bad.status_code == 422


def test_resolve_unknown_event(client: TestClient, player: dict[str, str]) -> None:
    response = client.post(
        "/api/game/events/abc/resolve", json={"choice_id": "pizza"}, headers=player
    )
    assert response.status_code == 404


def test_progress_survives_restart(settings: Settings) -> None:
    with TestClient(create_app(settings)) as first:
        headers = {"X-Player-Id": first.post("/api/players", json={}).json()["player_id"]}
        first.post("/api/game/click", json={"count": 20}, headers=headers)
        first.post("/api/game/purchase", json={"item_id": "coffee_machine"}, headers=headers)
        first.post("/api/game/purchase", json={"item_id": "small_classroom"}, headers=headers)
    with TestClient(create_app(settings)) as second:
        state = second.get("/api/game", headers=headers).json()
        levels = {i["id"]: i["level"] for i in state["items"]}
        assert levels["small_classroom"] == 2
        assert state["stats"]["total_clicks"] == 20
        assert second.get("/api/leaderboard").json()[0]["students"] >= 1


def test_security_headers_and_frontend(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Approve Another Administrative Document" in response.text
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]


def test_ai_rector_endpoints(client: TestClient, player: dict[str, str]) -> None:
    status = client.get("/api/ai", headers=player).json()
    assert status["mode"] == "off"
    assert status["provider"] == "planner" and status["online"] is True
    assert status["diary"] == []

    status = client.put("/api/ai/mode", json={"mode": "autopilot"}, headers=player).json()
    assert status["mode"] == "autopilot"
    # The background runner is off in tests: run one turn by hand.
    rector = client.app.state.container.rector  # type: ignore[attr-defined]
    record = rector.run_turn(player["X-Player-Id"])
    assert record is not None
    diary = client.get("/api/ai", headers=player).json()["diary"]
    assert diary[0]["id"] == record.id
    assert diary[0]["reasoning"].startswith("Day ")
    assert diary[0]["status"] in ("applied", "failed", "saving")

    assert client.post("/api/ai/decide", headers=player).status_code == 202
    missing = client.post("/api/ai/suggestions/" + "0" * 32 + "/accept", headers=player)
    assert missing.status_code == 404
    bad_mode = client.put("/api/ai/mode", json={"mode": "skynet"}, headers=player)
    assert bad_mode.status_code == 422


def test_hpc_lab_results_and_minisim(client: TestClient) -> None:
    results = client.get("/api/hpc/results").json()
    assert {"rector_comparison", "balance_sweep", "scaling"} <= set(results)
    assert results["scaling"]["environment"]["measured_on"] == "local-machine"
    assert client.post("/api/hpc/minisim", json={"seeds": 1000}).status_code == 422
    assert client.get("/api/hpc/minisim").json()["total"] == 0


def test_demo_mode(client: TestClient, player: dict[str, str]) -> None:
    demo = client.post("/api/demo")
    assert demo.status_code == 201
    body = demo.json()
    assert body["rank"]["title"] == "Dean" and body["resources"]["students"] > 500
    headers = {"X-Player-Id": body["player_id"]}
    assert client.put("/api/demo/speed", json={"speed": 100}, headers=headers).json() == {
        "speed": 100.0
    }
    assert client.put("/api/demo/speed", json={"speed": 7}, headers=headers).status_code == 422
    # Normal universities can never be sped up or get forced events.
    assert client.put("/api/demo/speed", json={"speed": 10}, headers=player).status_code == 400
    assert client.post("/api/demo/event", headers=player).status_code == 400
    event = client.post("/api/demo/event", headers=headers).json()
    assert event["state"]["pending_event"] or event["state"]["events"]


def test_system_status(client: TestClient) -> None:
    report = client.get("/api/status").json()
    assert report["ai_provider"] == "planner"
    assert report["ollama"] == {"configured": False}
    assert "scaling" in report["hpc_results"]


def test_level_purchases_bulk_milestone_and_idempotency(
    client: TestClient, player: dict[str, str]
) -> None:
    for _ in range(20):  # earn some money (rate limited, so in small batches)
        client.post("/api/game/click", json={"count": 2}, headers=player)
    state = client.get("/api/game", headers=player).json()
    classroom = next(i for i in state["items"] if i["id"] == "small_classroom")
    assert classroom["level"] == 1 and classroom["next_milestone"] == 10
    assert classroom["milestone_cost"]["budget"] > classroom["next_cost"]["budget"]

    body = {"item_id": "small_classroom", "quantity": 1, "request_id": "a" * 32}
    first = client.post("/api/game/purchase", json=body, headers=player)
    assert first.status_code == 200
    again = client.post("/api/game/purchase", json=body, headers=player)
    assert again.status_code == 409  # same idempotency key: refused, nothing bought twice
    after = client.get("/api/game", headers=player).json()
    assert next(i for i in after["items"] if i["id"] == "small_classroom")["level"] == 2

    unknown = client.post(
        "/api/game/purchase",
        json={"item_id": "small_classroom", "quantity": "lots"},
        headers=player,
    )
    assert unknown.status_code == 422
    broke = client.post(
        "/api/game/purchase",
        json={"item_id": "small_classroom", "quantity": "milestone"},
        headers=player,
    )
    assert broke.status_code == 400  # 8 levels to the milestone: not affordable yet
    assert after["happiness"] == 1.0 and after["balance_profile"] == "balance_v1"


def test_demo_pause_freezes_game_time_and_last_decision(client: TestClient) -> None:
    demo = client.post("/api/demo").json()
    headers = {"X-Player-Id": demo["player_id"]}
    assert client.put("/api/demo/speed", json={"speed": 0}, headers=headers).json() == {
        "speed": 0.0
    }
    assert client.get("/api/demo/speed", headers=headers).json() == {"speed": 0.0}
    t1 = client.get("/api/game", headers=headers).json()["server_time"]
    t2 = client.get("/api/game", headers=headers).json()["server_time"]
    assert t2 == pytest.approx(t1, abs=1e-3)  # paused: game time does not move
    assert client.get("/api/ai/last", headers=headers).json() == {}
    rector = client.app.state.container.rector  # type: ignore[attr-defined]
    client.put("/api/ai/mode", json={"mode": "advisor"}, headers=headers)
    rector.run_turn(demo["player_id"])
    last = client.get("/api/ai/last", headers=headers).json()
    assert last["observation"]["observation_version"] == 2
    assert last["action_id"] in {a["id"] for a in last["observation"]["legal_actions"]}
