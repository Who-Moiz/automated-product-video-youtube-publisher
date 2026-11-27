"""FastAPI backend for Project 4 / Phase 1 (port 8004)."""

from __future__ import annotations

import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

import httpx
import jwt
import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field

from backend.models import (
    BASE_DIR,
    Product,
    ProductImage,
    PublishJob,
    PublishLog,
    User,
    VideoAsset,
    YouTubeAccount,
    configure_db,
    create_access_token,
    decode_access_token,
    get_session,
    hash_password,
    verify_password,
)
from backend.scheduler import process_due_jobs, start_scheduler, stop_scheduler
from backend.storage import get_r2_mode, resolve_local_media_path, upload_bytes
from backend.youtube_service import (
    build_youtube_connect_url,
    complete_youtube_callback,
    execute_publish_job,
    export_published_manifest,
    get_youtube_mode,
)

load_dotenv()

ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".webm"}
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_db()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title="Automated Product Video Scheduler & YouTube Publisher",
    description="Project 4 / Phase 1 — Multi-angle product showcase, Cloudflare R2 storage, OAuth 2.0 & Automated Scheduler",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_current_user(authorization: Optional[str] = Header(default=None)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer authentication token.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc

    db = get_session()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=401, detail="User not found.")
        return user
    finally:
        db.close()


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProductCreate(BaseModel):
    sku_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=200)
    category: str = "Lawn suit"
    fabric: str = "90/70 Swiss Lawn"
    campaign: str = "Eid Collection"
    price_pkr: float = Field(..., gt=0)
    target_city: str = "Lahore"
    description: str = ""


class JobCreate(BaseModel):
    product_id: int
    video_id: int
    title: str = Field(..., min_length=2, max_length=100)
    description: str = ""
    tags_csv: str = "Pakistan,LawnSuit,Lahore,Fashion"
    privacy_status: str = Field(default="unlisted", pattern="^(public|unlisted|private)$")
    scheduled_at: Optional[str] = None
    status: str = Field(default="Scheduled", pattern="^(Draft|Scheduled)$")


class JobUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=100)
    description: Optional[str] = None
    tags_csv: Optional[str] = None
    privacy_status: Optional[str] = Field(default=None, pattern="^(public|unlisted|private)$")
    scheduled_at: Optional[str] = None
    status: Optional[str] = Field(default=None, pattern="^(Draft|Scheduled)$")


def _parse_iso_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    normalized = raw.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _serialize_product(prod: Product) -> dict:
    return {
        "id": prod.id,
        "sku_code": prod.sku_code,
        "name": prod.name,
        "category": prod.category,
        "fabric": prod.fabric,
        "campaign": prod.campaign,
        "price_pkr": prod.price_pkr,
        "target_city": prod.target_city,
        "description": prod.description,
        "created_at": prod.created_at.isoformat() if prod.created_at else None,
        "images": [
            {
                "id": img.id,
                "angle": img.angle,
                "filename": img.filename,
                "object_key": img.object_key,
                "storage_url": img.storage_url,
                "storage_mode": img.storage_mode,
                "size_bytes": img.size_bytes,
            }
            for img in prod.images
        ],
        "videos": [
            {
                "id": v.id,
                "filename": v.filename,
                "content_type": v.content_type,
                "object_key": v.object_key,
                "storage_url": v.storage_url,
                "thumbnail_url": v.thumbnail_url,
                "storage_mode": v.storage_mode,
                "size_bytes": v.size_bytes,
            }
            for v in prod.videos
        ],
    }


def _serialize_job(job: PublishJob) -> dict:
    return {
        "id": job.id,
        "product_id": job.product_id,
        "product_name": job.product.name if job.product else None,
        "sku_code": job.product.sku_code if job.product else None,
        "campaign": job.product.campaign if job.product else None,
        "video_id": job.video_id,
        "video_url": job.video.storage_url if job.video else None,
        "thumbnail_url": job.video.thumbnail_url if job.video else None,
        "title": job.title,
        "description": job.description,
        "tags_csv": job.tags_csv,
        "tags": [t.strip() for t in (job.tags_csv or "").split(",") if t.strip()],
        "privacy_status": job.privacy_status,
        "scheduled_at": job.scheduled_at.isoformat() if job.scheduled_at else None,
        "status": job.status,
        "publish_mode": job.publish_mode,
        "youtube_video_id": job.youtube_video_id,
        "youtube_url": job.youtube_url,
        "retry_count": job.retry_count,
        "last_error": job.last_error,
        "published_at": job.published_at.isoformat() if job.published_at else None,
        "logs": [
            {
                "id": log.id,
                "level": log.level,
                "message": log.message,
                "is_dry_run": log.is_dry_run,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in sorted(job.logs, key=lambda x: x.id, reverse=True)
        ],
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "project": "Project 4 / Phase 1",
        "service": "automated-product-video-youtube-publisher",
        "r2_mode": get_r2_mode(),
        "youtube_mode": get_youtube_mode(),
    }


@app.post("/api/auth/register")
def register(payload: RegisterRequest):
    db = get_session()
    try:
        email_norm = payload.email.strip().lower()
        if db.query(User).filter(User.email == email_norm).first():
            raise HTTPException(status_code=409, detail="Email is already registered.")
        user = User(
            full_name=payload.full_name.strip(),
            email=email_norm,
            password_hash=hash_password(payload.password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_access_token(user.id, user.email)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {"id": user.id, "full_name": user.full_name, "email": user.email},
        }
    finally:
        db.close()


@app.post("/api/auth/login")
def login(payload: LoginRequest):
    db = get_session()
    try:
        user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
        if not user or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        token = create_access_token(user.id, user.email)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {"id": user.id, "full_name": user.full_name, "email": user.email},
        }
    finally:
        db.close()


@app.get("/api/auth/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "full_name": user.full_name, "email": user.email}


@app.get("/api/auth/youtube/connect")
def youtube_connect(user: User = Depends(get_current_user)):
    return build_youtube_connect_url(user.id)


@app.get("/api/auth/youtube/callback")
def youtube_callback(
    request: Request,
    code: str = Query(...),
    state: str = Query(...),
    redirect_ui: bool = Query(default=False),
):
    try:
        result = complete_youtube_callback(code=code, state=state)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"YouTube OAuth callback failed: {exc}") from exc

    if redirect_ui or "text/html" in request.headers.get("accept", ""):
        frontend = os.getenv("FRONTEND_ORIGIN", "http://localhost:3004").rstrip("/")
        return RedirectResponse(url=f"{frontend}/?youtube_connected=1")
    return result


@app.get("/api/auth/youtube/status")
def youtube_status(user: User = Depends(get_current_user)):
    db = get_session()
    try:
        acct = db.query(YouTubeAccount).filter(YouTubeAccount.user_id == user.id).first()
        if not acct:
            return {
                "connected": False,
                "publish_mode": get_youtube_mode(),
                "channel_title": None,
            }
        return {
            "connected": True,
            "channel_id": acct.channel_id,
            "channel_title": acct.channel_title,
            "mode": acct.mode,
            "publish_mode": get_youtube_mode(),
            "scopes": acct.scopes.split(),
            "encrypted_at_rest": True,
            "connected_at": acct.connected_at.isoformat() if acct.connected_at else None,
        }
    finally:
        db.close()


@app.post("/api/auth/youtube/disconnect")
def youtube_disconnect(user: User = Depends(get_current_user)):
    db = get_session()
    try:
        acct = db.query(YouTubeAccount).filter(YouTubeAccount.user_id == user.id).first()
        if acct:
            db.delete(acct)
            db.commit()
        return {"connected": False}
    finally:
        db.close()


@app.get("/api/products")
def list_products(user: User = Depends(get_current_user)):
    db = get_session()
    try:
        items = (
            db.query(Product)
            .filter(Product.user_id == user.id)
            .order_by(Product.id.desc())
            .all()
        )
        return {"products": [_serialize_product(p) for p in items]}
    finally:
        db.close()


@app.post("/api/products")
def create_product(payload: ProductCreate, user: User = Depends(get_current_user)):
    db = get_session()
    try:
        if db.query(Product).filter(Product.sku_code == payload.sku_code.strip()).first():
            raise HTTPException(status_code=409, detail="SKU code already exists.")
        prod = Product(
            user_id=user.id,
            sku_code=payload.sku_code.strip(),
            name=payload.name.strip(),
            category=payload.category.strip(),
            fabric=payload.fabric.strip(),
            campaign=payload.campaign.strip(),
            price_pkr=payload.price_pkr,
            target_city=payload.target_city.strip(),
            description=payload.description.strip(),
        )
        db.add(prod)
        db.commit()
        db.refresh(prod)
        return _serialize_product(prod)
    finally:
        db.close()


@app.post("/api/products/{product_id}/images")
async def upload_product_images(
    product_id: int,
    files: List[UploadFile] = File(...),
    angles: List[str] = Form(default=["front"]),
    user: User = Depends(get_current_user),
):
    db = get_session()
    try:
        prod = db.query(Product).filter(Product.id == product_id, Product.user_id == user.id).first()
        if not prod:
            raise HTTPException(status_code=404, detail="Product not found.")

        created = []
        for idx, file in enumerate(files):
            ext = Path(file.filename or "image.png").suffix.lower()
            if ext not in ALLOWED_IMAGE_EXTS:
                raise HTTPException(status_code=400, detail=f"Unsupported image format: {ext}")
            angle = angles[idx] if idx < len(angles) else "detail"
            data = await file.read()
            key = f"products/{prod.sku_code}/angles/{angle}_{secrets.token_hex(4)}{ext}"
            stored = upload_bytes(key, data, file.content_type or "image/png")

            img = ProductImage(
                product_id=prod.id,
                angle=angle,
                filename=file.filename or f"{angle}{ext}",
                object_key=stored["object_key"],
                storage_url=stored["storage_url"],
                storage_mode=stored["storage_mode"],
                size_bytes=stored["size_bytes"],
            )
            db.add(img)
            db.commit()
            db.refresh(img)
            created.append(
                {
                    "id": img.id,
                    "angle": img.angle,
                    "filename": img.filename,
                    "storage_url": img.storage_url,
                    "storage_mode": img.storage_mode,
                }
            )
        return {"uploaded": created}
    finally:
        db.close()


@app.post("/api/videos/upload")
async def upload_video(
    product_id: int = Form(...),
    video_file: UploadFile = File(...),
    thumbnail_file: Optional[UploadFile] = File(default=None),
    user: User = Depends(get_current_user),
):
    db = get_session()
    try:
        prod = db.query(Product).filter(Product.id == product_id, Product.user_id == user.id).first()
        if not prod:
            raise HTTPException(status_code=404, detail="Product not found.")

        v_ext = Path(video_file.filename or "video.mp4").suffix.lower()
        if v_ext not in ALLOWED_VIDEO_EXTS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported video format '{v_ext}'. Allowed: .mp4, .mov, .webm",
            )
        v_bytes = await video_file.read()
        v_key = f"videos/{prod.sku_code}/{secrets.token_hex(6)}{v_ext}"
        v_stored = upload_bytes(v_key, v_bytes, video_file.content_type or "video/mp4")

        t_key = None
        t_url = None
        if thumbnail_file is not None and thumbnail_file.filename:
            t_ext = Path(thumbnail_file.filename).suffix.lower()
            if t_ext not in ALLOWED_IMAGE_EXTS:
                raise HTTPException(status_code=400, detail=f"Unsupported thumbnail format: {t_ext}")
            t_bytes = await thumbnail_file.read()
            t_key = f"thumbnails/{prod.sku_code}/{secrets.token_hex(4)}{t_ext}"
            t_stored = upload_bytes(t_key, t_bytes, thumbnail_file.content_type or "image/jpeg")
            t_url = t_stored["storage_url"]

        asset = VideoAsset(
            product_id=prod.id,
            user_id=user.id,
            filename=video_file.filename or f"video{v_ext}",
            content_type=video_file.content_type or "video/mp4",
            object_key=v_stored["object_key"],
            storage_url=v_stored["storage_url"],
            thumbnail_key=t_key,
            thumbnail_url=t_url,
            storage_mode=v_stored["storage_mode"],
            size_bytes=v_stored["size_bytes"],
            sha256_hex=v_stored["sha256_hex"],
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return {
            "id": asset.id,
            "product_id": asset.product_id,
            "filename": asset.filename,
            "storage_url": asset.storage_url,
            "thumbnail_url": asset.thumbnail_url,
            "storage_mode": asset.storage_mode,
            "size_bytes": asset.size_bytes,
            "note": "Video generated externally; stored in Cloudflare R2 / mock R2 for scheduling.",
        }
    finally:
        db.close()


@app.post("/api/videos/{video_id}/thumbnail")
async def update_video_thumbnail(
    video_id: int,
    thumbnail_file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    db = get_session()
    try:
        asset = (
            db.query(VideoAsset)
            .filter(VideoAsset.id == video_id, VideoAsset.user_id == user.id)
            .first()
        )
        if not asset:
            raise HTTPException(status_code=404, detail="Video asset not found.")
        t_ext = Path(thumbnail_file.filename or "thumb.jpg").suffix.lower()
        if t_ext not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(status_code=400, detail=f"Unsupported thumbnail format: {t_ext}")
        t_bytes = await thumbnail_file.read()
        sku = asset.product.sku_code if asset.product else f"VID-{video_id}"
        t_key = f"thumbnails/{sku}/{secrets.token_hex(4)}{t_ext}"
        t_stored = upload_bytes(t_key, t_bytes, thumbnail_file.content_type or "image/jpeg")
        asset.thumbnail_key = t_key
        asset.thumbnail_url = t_stored["storage_url"]
        db.commit()
        return {"video_id": asset.id, "thumbnail_url": asset.thumbnail_url}
    finally:
        db.close()


@app.get("/api/videos")
def list_videos(user: User = Depends(get_current_user)):
    db = get_session()
    try:
        items = (
            db.query(VideoAsset)
            .filter(VideoAsset.user_id == user.id)
            .order_by(VideoAsset.id.desc())
            .all()
        )
        return {
            "videos": [
                {
                    "id": v.id,
                    "product_id": v.product_id,
                    "product_name": v.product.name if v.product else None,
                    "filename": v.filename,
                    "storage_url": v.storage_url,
                    "thumbnail_url": v.thumbnail_url,
                    "storage_mode": v.storage_mode,
                    "size_bytes": v.size_bytes,
                }
                for v in items
            ]
        }
    finally:
        db.close()


@app.get("/api/media/{object_key:path}")
def serve_local_media(object_key: str):
    try:
        path = resolve_local_media_path(object_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media object not found.")
    return FileResponse(path)


@app.get("/api/jobs")
def list_jobs(user: User = Depends(get_current_user)):
    db = get_session()
    try:
        jobs = (
            db.query(PublishJob)
            .filter(PublishJob.user_id == user.id)
            .order_by(PublishJob.id.desc())
            .all()
        )
        return {"jobs": [_serialize_job(j) for j in jobs]}
    finally:
        db.close()


@app.post("/api/jobs")
def create_job(payload: JobCreate, user: User = Depends(get_current_user)):
    db = get_session()
    try:
        prod = db.query(Product).filter(Product.id == payload.product_id, Product.user_id == user.id).first()
        vid = db.query(VideoAsset).filter(VideoAsset.id == payload.video_id, VideoAsset.user_id == user.id).first()
        if not prod or not vid:
            raise HTTPException(status_code=404, detail="Product or video asset not found.")
        sched_dt = _parse_iso_datetime(payload.scheduled_at)
        if payload.status == "Scheduled" and not sched_dt:
            raise HTTPException(status_code=400, detail="scheduled_at is required for Scheduled jobs.")

        job = PublishJob(
            user_id=user.id,
            product_id=prod.id,
            video_id=vid.id,
            title=payload.title.strip(),
            description=payload.description.strip(),
            tags_csv=payload.tags_csv.strip(),
            privacy_status=payload.privacy_status,
            scheduled_at=sched_dt,
            status=payload.status,
            publish_mode=get_youtube_mode(),
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        db.add(
            PublishLog(
                job_id=job.id,
                level="INFO",
                message=f"Job created with status={job.status} scheduled_at={job.scheduled_at}.",
                is_dry_run=get_youtube_mode() == "dry_run",
            )
        )
        db.commit()
        db.refresh(job)
        return _serialize_job(job)
    finally:
        db.close()


@app.put("/api/jobs/{job_id}")
def update_job(job_id: int, payload: JobUpdate, user: User = Depends(get_current_user)):
    db = get_session()
    try:
        job = db.query(PublishJob).filter(PublishJob.id == job_id, PublishJob.user_id == user.id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Publish job not found.")
        if job.status == "Published":
            raise HTTPException(status_code=400, detail="Published jobs cannot be edited.")

        if payload.title is not None:
            job.title = payload.title.strip()
        if payload.description is not None:
            job.description = payload.description.strip()
        if payload.tags_csv is not None:
            job.tags_csv = payload.tags_csv.strip()
        if payload.privacy_status is not None:
            job.privacy_status = payload.privacy_status
        if payload.scheduled_at is not None:
            job.scheduled_at = _parse_iso_datetime(payload.scheduled_at)
        if payload.status is not None:
            job.status = payload.status

        db.add(
            PublishLog(
                job_id=job.id,
                level="INFO",
                message=f"Scheduled job updated (status={job.status}, scheduled_at={job.scheduled_at}).",
                is_dry_run=get_youtube_mode() == "dry_run",
            )
        )
        db.commit()
        db.refresh(job)
        return _serialize_job(job)
    finally:
        db.close()


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: int, user: User = Depends(get_current_user)):
    db = get_session()
    try:
        job = db.query(PublishJob).filter(PublishJob.id == job_id, PublishJob.user_id == user.id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Publish job not found.")
        db.delete(job)
        db.commit()
        return {"deleted": True, "job_id": job_id}
    finally:
        db.close()


@app.post("/api/jobs/{job_id}/publish-now")
def publish_now(job_id: int, user: User = Depends(get_current_user)):
    db = get_session()
    try:
        job = db.query(PublishJob).filter(PublishJob.id == job_id, PublishJob.user_id == user.id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Publish job not found.")
    finally:
        db.close()

    try:
        return execute_publish_job(job_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Publish failed: {exc}") from exc


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: int, user: User = Depends(get_current_user)):
    db = get_session()
    try:
        job = db.query(PublishJob).filter(PublishJob.id == job_id, PublishJob.user_id == user.id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Publish job not found.")
        if job.status == "Published":
            raise HTTPException(status_code=400, detail="Job is already published.")
        db.add(
            PublishLog(
                job_id=job.id,
                level="INFO",
                message=f"Manual retry initiated (previous retry_count={job.retry_count}).",
                is_dry_run=get_youtube_mode() == "dry_run",
            )
        )
        db.commit()
    finally:
        db.close()

    try:
        return execute_publish_job(job_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Retry failed: {exc}") from exc


@app.post("/api/scheduler/run-due")
def run_due_now(user: User = Depends(get_current_user)):
    processed = process_due_jobs()
    return {"processed": processed, "count": len(processed)}


@app.get("/api/videos/published")
def published_manifest():
    """Public read-only ecosystem manifest consumed by Phase 2 (Sentiment) and Phase 3 (Intelligence)."""
    db = get_session()
    try:
        out_path = export_published_manifest(db)
        return json.loads(out_path.read_text(encoding="utf-8"))
    finally:
        db.close()


@app.get("/api/ecosystem/budget-priorities")
def budget_priorities():
    """Feedback loop: read Project 2 / Phase 4 recommendations via HTTP or local CSV."""
    opt_url = os.getenv("OPTIMIZER_API_URL", "http://localhost:8002").rstrip("/")
    try:
        resp = httpx.get(f"{opt_url}/api/recommendations/latest", timeout=2.0)
        if resp.status_code == 200:
            data = resp.json()
            data["source"] = f"live_api:{opt_url}"
            return data
    except Exception:
        pass

    rec_csv = os.getenv(
        "BUDGET_RECOMMENDATIONS_CSV",
        "../Digital Advertising Budget Optimizer/examples/results/budget_recommendations.csv",
    )
    camp_csv = os.getenv(
        "CAMPAIGN_PERFORMANCE_CSV",
        "../Digital Advertising Budget Optimizer/examples/results/campaign_performance.csv",
    )
    rec_path = (BASE_DIR / rec_csv).resolve() if not Path(rec_csv).is_absolute() else Path(rec_csv)
    camp_path = (BASE_DIR / camp_csv).resolve() if not Path(camp_csv).is_absolute() else Path(camp_csv)

    if not rec_path.exists():
        return {"source": "unavailable", "recommendations": [], "top_campaigns": []}

    rec_df = pd.read_csv(rec_path)
    campaigns = (
        pd.read_csv(camp_path).sort_values("roas", ascending=False).head(8).to_dict("records")
        if camp_path.exists()
        else []
    )
    return {
        "source": str(rec_path),
        "recommendations": rec_df.where(pd.notna(rec_df), None).to_dict(orient="records"),
        "top_campaigns": campaigns,
    }


@app.post("/api/jobs/{job_id}/trigger-sentiment")
def trigger_phase2_sentiment(job_id: int, user: User = Depends(get_current_user)):
    db = get_session()
    try:
        job = db.query(PublishJob).filter(PublishJob.id == job_id, PublishJob.user_id == user.id).first()
        if not job or not job.youtube_url:
            raise HTTPException(status_code=400, detail="Job must be published before sentiment analysis.")
        payload = {
            "url_or_id": job.youtube_url,
            "campaign": job.product.campaign if job.product else "Eid Collection",
            "product_id": job.product.sku_code if job.product else None,
            "video_title": job.title,
            "dry_run": job.publish_mode == "dry_run",
        }
    finally:
        db.close()

    sent_url = os.getenv("SENTIMENT_API_URL", "http://localhost:8001").rstrip("/")
    try:
        resp = httpx.post(f"{sent_url}/api/analyze-video", json=payload, timeout=15.0)
        resp.raise_for_status()
        return {"triggered": True, "phase2_response": resp.json()}
    except Exception as exc:
        return {
            "triggered": False,
            "note": f"Phase 2 API ({sent_url}) unreachable: {exc}",
            "cli_command": (
                f'python main.py --url "{payload["url_or_id"]}" '
                f'--campaign "{payload["campaign"]}" --dry-run'
            ),
        }


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("APP_PORT", "8004"))
    uvicorn.run("backend.app:app", host="127.0.0.1", port=port, reload=False)
