"""Cloudflare R2 storage adapter with zero-credential local mock fallback."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import boto3
from botocore.config import Config

import backend.models as models_mod


def get_r2_mode() -> str:
    mode = os.getenv("R2_MODE", "dry_run").strip().lower()
    if mode == "live":
        required = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME")
        if all(os.getenv(k, "").strip() for k in required):
            return "live"
    return "dry_run"


def _r2_client():
    account_id = os.getenv("R2_ACCOUNT_ID", "").strip()
    return boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=os.getenv("R2_ACCESS_KEY_ID", "").strip(),
        aws_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY", "").strip(),
        config=Config(signature_version="s3v4"),
        region_name="auto",
    )


def upload_bytes(
    object_key: str,
    data: bytes,
    content_type: str = "application/octet-stream",
) -> dict:
    """Upload image, video, or thumbnail bytes to Cloudflare R2 or local r2_mock storage."""
    mode = get_r2_mode()
    sha256_hex = hashlib.sha256(data).hexdigest()

    if mode == "live":
        bucket = os.getenv("R2_BUCKET_NAME", "").strip()
        client = _r2_client()
        client.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )
        public_base = os.getenv("R2_PUBLIC_BASE_URL", "").strip().rstrip("/")
        if public_base:
            url = f"{public_base}/{object_key}"
        else:
            url = client.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": object_key},
                ExpiresIn=3600,
            )
        return {
            "storage_mode": "live",
            "object_key": object_key,
            "storage_url": url,
            "size_bytes": len(data),
            "sha256_hex": sha256_hex,
        }

    # Local dry_run storage mirrors R2 object keys so local streaming & thumbnails work seamlessly.
    target = (models_mod.STORAGE_DIR / object_key).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return {
        "storage_mode": "dry_run",
        "object_key": object_key,
        "storage_url": f"/api/media/{object_key}",
        "size_bytes": len(data),
        "sha256_hex": sha256_hex,
    }


def resolve_local_media_path(object_key: str) -> Path:
    root = models_mod.STORAGE_DIR.resolve()
    target = (root / object_key).resolve()
    if root not in target.parents and target != root:
        raise ValueError("Invalid media object key.")
    return target
