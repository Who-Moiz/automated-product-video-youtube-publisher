"""SQLite database models, auth helpers, and Fernet token encryption."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from cryptography.fernet import Fernet
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
STORAGE_DIR = BASE_DIR / "storage" / "r2_mock"
EXPORTS_DIR = BASE_DIR / "exports"

# Deterministic dev-fallback Fernet key derived only when env key is absent.
_FALLBACK_FERNET_KEY = Fernet.generate_key()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_database_url() -> str:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    raw = os.getenv("DATABASE_URL", "").strip()
    if raw:
        return raw
    return f"sqlite:///{(DATA_DIR / 'publisher.db').as_posix()}"


def get_fernet() -> Fernet:
    raw = os.getenv("YOUTUBE_TOKEN_ENCRYPTION_KEY", "").strip()
    if raw:
        return Fernet(raw.encode("utf-8"))
    # Keep deterministic key file in local storage so tokens remain readable across restarts in dev.
    key_file = DATA_DIR / ".dev_fernet.key"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if key_file.exists():
        return Fernet(key_file.read_text(encoding="utf-8").strip().encode("utf-8"))
    key_file.write_text(_FALLBACK_FERNET_KEY.decode("utf-8"), encoding="utf-8")
    return Fernet(_FALLBACK_FERNET_KEY)


def encrypt_secret(plain: str) -> str:
    return get_fernet().encrypt(plain.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    return get_fernet().decrypt(token.encode("utf-8")).decode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


def create_access_token(user_id: int, email: str) -> str:
    secret = os.getenv("JWT_SECRET_KEY", "dev-only-change-me-jwt-secret-key-2026")
    hours = int(os.getenv("JWT_EXPIRE_HOURS", "24"))
    payload = {
        "sub": str(user_id),
        "email": email,
        "exp": utcnow() + timedelta(hours=hours),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    secret = os.getenv("JWT_SECRET_KEY", "dev-only-change-me-jwt-secret-key-2026")
    return jwt.decode(token, secret, algorithms=["HS256"])


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(160), unique=True, index=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    products = relationship("Product", back_populates="owner")
    youtube_account = relationship("YouTubeAccount", back_populates="user", uselist=False)


class YouTubeAccount(Base):
    __tablename__ = "youtube_accounts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    channel_id = Column(String(80), nullable=True)
    channel_title = Column(String(160), nullable=True)
    scopes = Column(Text, nullable=False)
    encrypted_access_token = Column(Text, nullable=False)
    encrypted_refresh_token = Column(Text, nullable=True)
    token_expiry = Column(DateTime(timezone=True), nullable=True)
    mode = Column(String(20), default="dry_run")
    connected_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", back_populates="youtube_account")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    sku_code = Column(String(64), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    category = Column(String(80), default="Lawn suit")
    fabric = Column(String(120), default="90/70 Swiss Lawn")
    campaign = Column(String(80), default="Eid Collection")
    price_pkr = Column(Float, nullable=False)
    target_city = Column(String(60), default="Lahore")
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    owner = relationship("User", back_populates="products")
    images = relationship("ProductImage", back_populates="product", cascade="all, delete-orphan")
    videos = relationship("VideoAsset", back_populates="product", cascade="all, delete-orphan")


class ProductImage(Base):
    __tablename__ = "product_images"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    angle = Column(String(40), nullable=False)  # front | back | detail | packaging
    filename = Column(String(200), nullable=False)
    object_key = Column(String(300), nullable=False)
    storage_url = Column(String(500), nullable=False)
    storage_mode = Column(String(20), default="dry_run")
    size_bytes = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    product = relationship("Product", back_populates="images")


class VideoAsset(Base):
    __tablename__ = "video_assets"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String(200), nullable=False)
    content_type = Column(String(80), default="video/mp4")
    object_key = Column(String(300), nullable=False)
    storage_url = Column(String(500), nullable=False)
    thumbnail_key = Column(String(300), nullable=True)
    thumbnail_url = Column(String(500), nullable=True)
    storage_mode = Column(String(20), default="dry_run")
    size_bytes = Column(Integer, default=0)
    sha256_hex = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    product = relationship("Product", back_populates="videos")
    jobs = relationship("PublishJob", back_populates="video", cascade="all, delete-orphan")


class PublishJob(Base):
    __tablename__ = "publish_jobs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    video_id = Column(Integer, ForeignKey("video_assets.id"), nullable=False)
    title = Column(String(100), nullable=False)
    description = Column(Text, default="")
    tags_csv = Column(Text, default="Pakistan,LawnSuit,Fashion,Lahore")
    privacy_status = Column(String(20), default="unlisted")
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(30), default="Draft")  # Draft | Scheduled | Pending | Published | Failed
    publish_mode = Column(String(20), default="dry_run")
    youtube_video_id = Column(String(40), nullable=True)
    youtube_url = Column(String(255), nullable=True)
    retry_count = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    video = relationship("VideoAsset", back_populates="jobs")
    product = relationship("Product")
    logs = relationship("PublishLog", back_populates="job", cascade="all, delete-orphan")


class PublishLog(Base):
    __tablename__ = "publish_logs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("publish_jobs.id"), nullable=False)
    level = Column(String(20), default="INFO")
    message = Column(Text, nullable=False)
    is_dry_run = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    job = relationship("PublishJob", back_populates="logs")


_ENGINE = None
_SESSION_LOCAL = None


def configure_db(db_url: str | None = None):
    global _ENGINE, _SESSION_LOCAL
    url = db_url or get_database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    _ENGINE = create_engine(url, connect_args=connect_args)
    _SESSION_LOCAL = sessionmaker(autocommit=False, autoflush=False, bind=_ENGINE)
    Base.metadata.create_all(bind=_ENGINE)
    seed_demo_account()
    return _ENGINE


def get_session():
    if _SESSION_LOCAL is None:
        configure_db()
    return _SESSION_LOCAL()


def seed_demo_account():
    if _SESSION_LOCAL is None:
        return
    db = _SESSION_LOCAL()
    try:
        demo_email = "demo@zariloom.pk"
        user = db.query(User).filter(User.email == demo_email).first()
        if not user:
            user = User(
                full_name="ZariLoom Lahore Studio",
                email=demo_email,
                password_hash=hash_password("DemoPass123!"),
            )
            db.add(user)
            db.commit()
            db.refresh(user)

            # Seed two Pakistani lawn suit projects so the dashboard is immediately meaningful.
            p1 = Product(
                user_id=user.id,
                sku_code="ZL-EID-01",
                name="Meherbaan Embroidered Chiffon Dupatta Lawn",
                category="Lawn suit",
                fabric="90/70 Swiss Lawn",
                campaign="Eid Collection",
                price_pkr=5490.0,
                target_city="Lahore",
                description="3-piece unstitched Eid lawn suit with embroidered chiffon dupatta.",
            )
            p2 = Product(
                user_id=user.id,
                sku_code="ZL-1111-01",
                name="Zeenat Flash-Drop Embroidered Lawn",
                category="Lawn suit",
                fabric="Combed Lawn",
                campaign="11.11 Sale",
                price_pkr=4130.0,
                target_city="Karachi",
                description="11.11 Sale special 3-piece lawn collection with free Karachi COD.",
            )
            db.add_all([p1, p2])
            db.commit()
    finally:
        db.close()
