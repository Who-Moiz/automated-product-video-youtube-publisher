# Automated Product Video Scheduler & YouTube Publisher

> **Ecosystem Role:** **Project 4 / Phase 1** — *Publish & Distribute Creative Assets* in the 4-Phase Pakistani D2C Marketing Big Data Ecosystem (`Project 4 / Phase 1 Publisher` → `Project 1 / Phase 2 Sentiment` → `Project 3 / Phase 3 Audience Intelligence` → `Project 2 / Phase 4 Budget Optimizer` → feedback loop to Phase 1).

A full-stack FastAPI + React + SQLite + APScheduler platform for a Lahore-based Pakistani women's lawn fashion brand to manage products with multi-angle images, store externally generated promo videos in **Cloudflare R2** (with local `dry_run` mock storage), connect YouTube channels via **official Google OAuth 2.0**, and automatically schedule and publish videos through **YouTube Data API v3**.

## Key Features

- **User Auth:** Registration, login, PBKDF2 password hashing, and JWT Bearer protection across project/asset routes (seeded demo account: `demo@zariloom.pk` / `DemoPass123!`).
- **Multi-Angle Product Images:** Upload `front`, `back`, `detail`, and `packaging` views to Cloudflare R2 / mock R2 with in-app product gallery.
- **Official Google OAuth 2.0 Integration:** `/api/auth/youtube/connect`, `/api/auth/youtube/callback`, `/api/auth/youtube/status`, `/api/auth/youtube/disconnect` requesting `youtube.upload` and `youtube.readonly` scopes, encrypting tokens at rest with **Fernet** + automatic token refresh.
- **External Video Staging & Browser Preview:** Accepts `.mp4`, `.mov`, and `.webm` videos (plus custom thumbnails) with in-browser `<video controls>` streaming preview prior to scheduling.
- **Automated Background Scheduler:** APScheduler polls due jobs automatically, sets `title`, `description`, `tags`, `thumbnail`, and `privacyStatus` (`public`, `unlisted`, `private`), logs attempts/retries, and saves clickable `youtube_url` results.
- **Ecosystem Feedback Loop:** Displays Phase 4 PKR budget & top-ROAS campaign priorities from `Digital Advertising Budget Optimizer` and triggers Phase 2 sentiment analysis on published videos.

## Setup & Local Run

### 1. Backend (Port `8004`)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8004
```

### 2. Frontend (Port `3004`)

```powershell
cd frontend
npm install
npm run dev
```

### 3. Run Tests

```powershell
python -m pytest -q
```
