"""Official Google OAuth 2.0 YouTube flow & Data API v3 publisher (with dry_run mode)."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import httpx
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from backend.models import (
    EXPORTS_DIR,
    PublishJob,
    PublishLog,
    YouTubeAccount,
    decrypt_secret,
    encrypt_secret,
    get_session,
    utcnow,
)
from backend.storage import resolve_local_media_path

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
_PENDING_OAUTH_STATES: dict[str, int] = {}


def get_youtube_mode() -> str:
    mode = os.getenv("YOUTUBE_PUBLISH_MODE", "dry_run").strip().lower()
    if mode == "live":
        return "live"
    return "dry_run"


def _load_oauth_client_config() -> tuple[str, str, str] | None:
    cid = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    csec = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv(
        "YOUTUBE_REDIRECT_URI", "http://localhost:8004/api/auth/youtube/callback"
    ).strip()
    if cid and csec:
        return cid, csec, redirect_uri

    secrets_file = os.getenv("YOUTUBE_CLIENT_SECRETS_FILE", "").strip()
    if secrets_file and Path(secrets_file).exists():
        data = json.loads(Path(secrets_file).read_text(encoding="utf-8"))
        block = data.get("web") or data.get("installed") or {}
        if block.get("client_id") and block.get("client_secret"):
            return (
                block["client_id"],
                block["client_secret"],
                (block.get("redirect_uris") or [redirect_uri])[0],
            )
    return None


def build_youtube_connect_url(user_id: int) -> dict:
    state = secrets.token_urlsafe(24)
    _PENDING_OAUTH_STATES[state] = user_id
    cfg = _load_oauth_client_config()
    mode = get_youtube_mode()

    if cfg is None:
        # Dry-run fallback: return local simulated callback link so UI testing works without secrets.
        callback = f"/api/auth/youtube/callback?code=dry_run_auth_code&state={state}"
        return {
            "mode": "dry_run",
            "oauth_configured": False,
            "auth_url": callback,
            "state": state,
            "note": (
                "Google OAuth client_secrets not configured. Using local dry-run OAuth simulation."
            ),
        }

    client_id, _secret, redirect_uri = cfg
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(YOUTUBE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return {
        "mode": mode,
        "oauth_configured": True,
        "auth_url": f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}",
        "state": state,
    }


def complete_youtube_callback(code: str, state: str, fallback_user_id: int | None = None) -> dict:
    user_id = _PENDING_OAUTH_STATES.pop(state, fallback_user_id)
    if not user_id:
        raise ValueError("Invalid or expired OAuth state parameter.")

    cfg = _load_oauth_client_config()
    if cfg is None or code == "dry_run_auth_code":
        access_tok = f"dry-access-{secrets.token_hex(12)}"
        refresh_tok = f"dry-refresh-{secrets.token_hex(12)}"
        expiry = utcnow() + timedelta(days=30)
        channel_id = f"UC_ZARILOOM_{user_id:04d}"
        channel_title = "ZariLoom Lahore Official (Dry-Run)"
        mode = "dry_run"
    else:
        client_id, client_secret, redirect_uri = cfg
        token_resp = httpx.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=15.0,
        )
        token_resp.raise_for_status()
        tok = token_resp.json()
        access_tok = tok["access_token"]
        refresh_tok = tok.get("refresh_token", "")
        expiry = utcnow() + timedelta(seconds=int(tok.get("expires_in", 3600)))

        creds = Credentials(
            token=access_tok,
            refresh_token=refresh_tok or None,
            token_uri=GOOGLE_TOKEN_ENDPOINT,
            client_id=client_id,
            client_secret=client_secret,
            scopes=YOUTUBE_SCOPES,
        )
        yt = build("youtube", "v3", credentials=creds)
        ch_resp = yt.channels().list(part="snippet", mine=True).execute()
        items = ch_resp.get("items", [])
        channel_id = items[0]["id"] if items else "UC_CONNECTED"
        channel_title = items[0]["snippet"]["title"] if items else "Connected YouTube Channel"
        mode = "live"

    db = get_session()
    try:
        acct = db.query(YouTubeAccount).filter(YouTubeAccount.user_id == user_id).first()
        if not acct:
            acct = YouTubeAccount(user_id=user_id, scopes=" ".join(YOUTUBE_SCOPES))
            db.add(acct)
        acct.channel_id = channel_id
        acct.channel_title = channel_title
        acct.scopes = " ".join(YOUTUBE_SCOPES)
        acct.encrypted_access_token = encrypt_secret(access_tok)
        acct.encrypted_refresh_token = encrypt_secret(refresh_tok) if refresh_tok else None
        acct.token_expiry = expiry
        acct.mode = mode
        acct.connected_at = utcnow()
        db.commit()
        return {
            "connected": True,
            "channel_id": channel_id,
            "channel_title": channel_title,
            "mode": mode,
            "encrypted_at_rest": True,
        }
    finally:
        db.close()


def _refresh_credentials_if_needed(acct: YouTubeAccount, db) -> Credentials | None:
    cfg = _load_oauth_client_config()
    if cfg is None or acct.mode == "dry_run":
        return None
    client_id, client_secret, _ = cfg
    access_tok = decrypt_secret(acct.encrypted_access_token)
    refresh_tok = decrypt_secret(acct.encrypted_refresh_token) if acct.encrypted_refresh_token else None
    creds = Credentials(
        token=access_tok,
        refresh_token=refresh_tok,
        token_uri=GOOGLE_TOKEN_ENDPOINT,
        client_id=client_id,
        client_secret=client_secret,
        scopes=YOUTUBE_SCOPES,
    )
    if creds.expired and creds.refresh_token:
        creds.refresh(GoogleAuthRequest())
        acct.encrypted_access_token = encrypt_secret(creds.token)
        acct.token_expiry = utcnow() + timedelta(seconds=3500)
        db.commit()
    return creds


def export_published_manifest(db) -> Path:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    jobs = (
        db.query(PublishJob)
        .filter(PublishJob.status == "Published")
        .order_by(PublishJob.published_at.desc())
        .all()
    )
    payload = []
    for job in jobs:
        prod = job.product
        payload.append(
            {
                "job_id": job.id,
                "product_id": f"PK-LAWN-{prod.id:03d}" if prod else f"PROD-{job.product_id}",
                "sku_code": prod.sku_code if prod else None,
                "product_name": prod.name if prod else job.title,
                "price_pkr": prod.price_pkr if prod else 0,
                "campaign": prod.campaign if prod else "Eid Collection",
                "platform": "YouTube",
                "target_city": prod.target_city if prod else "Lahore",
                "r2_object_key": job.video.object_key if job.video else None,
                "youtube_video_id": job.youtube_video_id,
                "youtube_url": job.youtube_url,
                "publish_mode": job.publish_mode,
                "published_at": job.published_at.isoformat() if job.published_at else None,
            }
        )
    out = EXPORTS_DIR / "published_videos.json"
    out.write_text(json.dumps({"videos": payload}, indent=2), encoding="utf-8")
    return out


def execute_publish_job(job_id: int) -> dict:
    """Publish a single job via YouTube Data API v3 (or deterministic dry_run simulation)."""
    db = get_session()
    try:
        job = db.query(PublishJob).filter(PublishJob.id == job_id).first()
        if not job:
            raise ValueError(f"PublishJob {job_id} not found.")

        job.status = "Pending"
        db.add(
            PublishLog(
                job_id=job.id,
                level="INFO",
                message=f"Starting publish pipeline for '{job.title}' ({job.privacy_status}).",
                is_dry_run=get_youtube_mode() == "dry_run",
            )
        )
        db.commit()

        acct = db.query(YouTubeAccount).filter(YouTubeAccount.user_id == job.user_id).first()
        mode = get_youtube_mode()
        tags = [t.strip() for t in (job.tags_csv or "").split(",") if t.strip()]
        if not job.title or len(job.title) > 100:
            raise ValueError("YouTube title must be 1..100 characters.")
        if job.privacy_status not in ("public", "unlisted", "private"):
            raise ValueError("privacy_status must be public, unlisted, or private.")

        thumb_attached = False
        if job.video and job.video.thumbnail_key:
            thumb_path = resolve_local_media_path(job.video.thumbnail_key)
            thumb_attached = thumb_path.exists() or mode == "live"

        if mode == "live" and acct and acct.mode == "live":
            creds = _refresh_credentials_if_needed(acct, db)
            local_video = resolve_local_media_path(job.video.object_key)
            if not local_video.exists():
                raise FileNotFoundError(
                    "Local video staging copy required for live YouTube upload."
                )
            youtube = build("youtube", "v3", credentials=creds)
            body = {
                "snippet": {
                    "title": job.title[:100],
                    "description": job.description or "",
                    "tags": tags,
                    "categoryId": "26",  # Howto & Style
                },
                "status": {"privacyStatus": job.privacy_status},
            }
            media = MediaFileUpload(str(local_video), chunksize=-1, resumable=True)
            insert_req = youtube.videos().insert(
                part="snippet,status",
                body=body,
                media_body=media,
            )
            response = insert_req.execute()
            yt_vid_id = response["id"]
            if job.video.thumbnail_key:
                thumb_path = resolve_local_media_path(job.video.thumbnail_key)
                if thumb_path.exists():
                    youtube.thumbnails().set(
                        videoId=yt_vid_id,
                        media_body=MediaFileUpload(str(thumb_path)),
                    ).execute()
                    thumb_attached = True
            job.publish_mode = "live"
        else:
            local_video = resolve_local_media_path(job.video.object_key)
            if not local_video.exists():
                raise FileNotFoundError(f"Staged video asset missing: {job.video.object_key}")
            # Deterministic 11-char YouTube-compatible synthetic video ID for dry_run verification.
            digest = hashlib.sha1(f"{job.id}:{job.title}:{job.video.sha256_hex}".encode()).hexdigest()
            yt_vid_id = f"DRY{digest[:8].upper()}"
            job.publish_mode = "dry_run"

        job.youtube_video_id = yt_vid_id
        job.youtube_url = f"https://www.youtube.com/watch?v={yt_vid_id}"
        job.status = "Published"
        job.published_at = utcnow()
        job.last_error = None
        db.add(
            PublishLog(
                job_id=job.id,
                level="SUCCESS",
                message=(
                    f"Published ({job.publish_mode}): video_id={yt_vid_id}, "
                    f"title='{job.title}', tags={tags}, privacy={job.privacy_status}, "
                    f"desc_chars={len(job.description or '')}, thumbnail_set={thumb_attached}, "
                    f"url={job.youtube_url}"
                ),
                is_dry_run=job.publish_mode == "dry_run",
            )
        )
        db.commit()
        export_published_manifest(db)
        return {
            "job_id": job.id,
            "status": job.status,
            "youtube_video_id": job.youtube_video_id,
            "youtube_url": job.youtube_url,
            "publish_mode": job.publish_mode,
        }
    except Exception as exc:
        job = db.query(PublishJob).filter(PublishJob.id == job_id).first()
        if job:
            job.status = "Failed"
            job.retry_count += 1
            job.last_error = str(exc)
            db.add(
                PublishLog(
                    job_id=job.id,
                    level="ERROR",
                    message=f"Publish failed (attempt {job.retry_count}): {exc}",
                    is_dry_run=get_youtube_mode() == "dry_run",
                )
            )
            db.commit()
        raise
    finally:
        db.close()
