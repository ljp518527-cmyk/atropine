"""Phase 9 Full End-to-End Acceptance Suite against Live M4 Environment & Built Vue 3 SPA (Spec Chapter 12)."""
from __future__ import annotations

from backend.app import create_app
from backend.core.config import reset_config_for_tests
from backend.hardware.scanner import reset_hardware_adapter
from backend.storage.database import reset_db_for_tests


def test_full_workstation_live_acceptance_and_spa_routes():
    # Connect to default OS user data directory populated by real M4 runs
    cfg = reset_config_for_tests(data_dir=None)
    reset_db_for_tests(db_path=cfg.db_path)
    reset_hardware_adapter()

    app = create_app(start_background_services=False)
    app.config["TESTING"] = True
    client = app.test_client()

    # 1. All 8 Vue Router SPA routes must return built index.html (HTTP 200)
    for route in ("/", "/overview", "/hardware", "/models", "/benchmark-lab", "/leaderboard", "/comparison", "/reports", "/settings"):
        r = client.get(route)
        assert r.status_code == 200, f"SPA route {route} failed"
        assert b'id="app"' in r.data

    # 2. System Status & Hardware Snapshot
    st = client.get("/api/v1/system/status").get_json()
    assert st["success"] is True
    assert st["data"]["collector"]["native_binary_ready"] is True

    hw = client.get("/api/v1/hardware/snapshot").get_json()
    assert hw["success"] is True
    assert len(hw["data"]["sensors"]) >= 20

    # 3. Leaderboard & CSV Export & Multi-Model Comparison
    lb = client.get("/api/v1/leaderboard?scenario=balanced").get_json()
    assert lb["success"] is True
    entries = lb["data"]["entries"]
    assert len(entries) >= 3

    csv_res = client.get("/api/v1/leaderboard?scenario=balanced&export=csv")
    assert csv_res.status_code == 200
    assert "Suitability" in csv_res.get_data(as_text=True)

    top_ids = [e["model_id"] for e in entries[:3]]
    cmp_res = client.post("/api/v1/comparison", json={"model_ids": top_ids, "scenario": "balanced"}).get_json()
    assert cmp_res["success"] is True
    assert len(cmp_res["data"]["models"]) == 3

    # 4. Reports & HTML / PDF Export
    rpts = client.get("/api/v1/reports").get_json()
    assert rpts["success"] is True
    assert rpts["data"]["count"] >= 3
    first_rpt_id = rpts["data"]["reports"][0]["report_id"]

    det = client.get(f"/api/v1/reports/{first_rpt_id}").get_json()
    assert det["success"] is True

    html_exp = client.get(f"/api/v1/reports/{first_rpt_id}/export?format=html")
    assert html_exp.status_code == 200
    assert b"Atropine 1.0 Report" in html_exp.data

    pdf_exp = client.get(f"/api/v1/reports/{first_rpt_id}/export?format=pdf")
    assert pdf_exp.status_code == 200
    assert pdf_exp.data.startswith(b"%PDF-")

    # 5. Demo Mode strict isolation check
    demo_lb = client.get("/api/v1/leaderboard", headers={"X-Atropine-Mode": "demo"}).get_json()
    assert demo_lb["mode"] == "demo"
    assert all(e["is_demo"] is True for e in demo_lb["data"]["entries"])

    demo_write = client.post(
        "/api/v1/benchmarks/runs",
        json={"model_names": ["qwen3:1.7b"], "dataset_ids": ["ifeval"]},
        headers={"X-Atropine-Mode": "demo"},
    )
    assert demo_write.status_code == 400
    assert demo_write.get_json()["error"]["code"] == "DEMO_MODE_READONLY"
