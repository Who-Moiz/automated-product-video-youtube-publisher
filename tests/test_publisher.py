from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

import backend.app as app_mod
import backend.models as models_mod
from backend.models import YouTubeAccount, configure_db, decrypt_secret, get_session
from backend.scheduler import process_due_jobs


def test_full_publisher_workflow_with_auth_r2_oauth_scheduler(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "publisher_test.db"
    storage_dir = tmp_path / "r2_mock"
    exports_dir = tmp_path / "exports"

    monkeypatch.setattr(models_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(models_mod, "STORAGE_DIR", storage_dir)
    monkeypatch.setattr(models_mod, "EXPORTS_DIR", exports_dir)
    monkeypatch.setenv("R2_MODE", "dry_run")
    monkeypatch.setenv("YOUTUBE_PUBLISH_MODE", "dry_run")

    configure_db(f"sqlite:///{db_file.as_posix()}")
    client = TestClient(app_mod.app)

    # 1. Protected routes reject unauthenticated calls
    assert client.get("/api/products").status_code == 401

    # 2. Register & login user
    reg = client.post(
        "/api/auth/register",
        json={"full_name": "Ayesha Lawn Studio", "email": "ayesha@zariloom.pk", "password": "Secret123!"},
    )
    assert reg.status_code == 200
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Official Google OAuth 2.0 YouTube connect + encrypted token storage
    conn_resp = client.get("/api/auth/youtube/connect", headers=headers)
    assert conn_resp.status_code == 200
    state = conn_resp.json()["state"]
    cb = client.get(f"/api/auth/youtube/callback?code=dry_run_auth_code&state={state}")
    assert cb.status_code == 200
    assert cb.json()["encrypted_at_rest"] is True

    db = get_session()
    try:
        acct = db.query(YouTubeAccount).first()
        assert acct is not None
        assert decrypt_secret(acct.encrypted_access_token).startswith("dry-access-")
    finally:
        db.close()

    # 4. Create product & upload multi-angle images (front, back, detail)
    prod_resp = client.post(
        "/api/products",
        headers=headers,
        json={
            "sku_code": "ZL-TEST-99",
            "name": "Gulnar Luxury Lawn 3pc",
            "category": "Lawn suit",
            "fabric": "Swiss Voile",
            "campaign": "Eid Collection",
            "price_pkr": 6200.0,
            "target_city": "Lahore",
        },
    )
    assert prod_resp.status_code == 200
    prod_id = prod_resp.json()["id"]

    img_resp = client.post(
        f"/api/products/{prod_id}/images",
        headers=headers,
        files=[
            ("files", ("front.png", b"fake-png-front", "image/png")),
            ("files", ("back.png", b"fake-png-back", "image/png")),
            ("files", ("detail.jpg", b"fake-jpg-detail", "image/jpeg")),
        ],
        data={"angles": ["front", "back", "detail"]},
    )
    assert img_resp.status_code == 200
    assert len(img_resp.json()["uploaded"]) == 3

    # 5. Upload external video + thumbnail & verify browser streaming endpoint
    vid_resp = client.post(
        "/api/videos/upload",
        headers=headers,
        data={"product_id": str(prod_id)},
        files={
            "video_file": ("promo.mp4", b"\x00\x00\x00\x18ftypmp42fakevideo", "video/mp4"),
            "thumbnail_file": ("thumb.jpg", b"fakethumb", "image/jpeg"),
        },
    )
    assert vid_resp.status_code == 200
    video_id = vid_resp.json()["id"]
    media_resp = client.get(vid_resp.json()["storage_url"])
    assert media_resp.status_code == 200

    # 6. Schedule, edit, and automatically publish via scheduler worker
    past_due = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
    job_resp = client.post(
        "/api/jobs",
        headers=headers,
        json={
            "product_id": prod_id,
            "video_id": video_id,
            "title": "Gulnar Eid Lawn Promo",
            "description": "Shop 3-piece lawn in Lahore & Karachi",
            "tags_csv": "Pakistan,LawnSuit,Eid",
            "privacy_status": "unlisted",
            "scheduled_at": past_due,
            "status": "Scheduled",
        },
    )
    assert job_resp.status_code == 200
    job_id = job_resp.json()["id"]

    upd = client.put(
        f"/api/jobs/{job_id}",
        headers=headers,
        json={"title": "Gulnar Eid Lawn 2026 Promo"},
    )
    assert upd.status_code == 200
    assert upd.json()["title"] == "Gulnar Eid Lawn 2026 Promo"

    processed = process_due_jobs()
    assert len(processed) == 1
    assert processed[0]["status"] == "Published"
    assert processed[0]["youtube_video_id"].startswith("DRY")

    # 7. Verify published manifest & budget priorities feedback endpoint
    manifest = client.get("/api/videos/published").json()
    assert len(manifest["videos"]) == 1
    assert manifest["videos"][0]["youtube_video_id"] == processed[0]["youtube_video_id"]
    assert client.get("/api/ecosystem/budget-priorities").status_code == 200
