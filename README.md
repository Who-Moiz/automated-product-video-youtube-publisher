# Automated Product Video Scheduler & YouTube Publisher

> **Ecosystem Role:** **Project 4 / Phase 1** — *Publish & Distribute Creative Assets* in the 4-Phase Pakistani D2C Marketing Big Data Ecosystem (`Project 4 / Phase 1 Publisher` → `Project 1 / Phase 2 Sentiment` → `Project 3 / Phase 3 Audience Intelligence` → `Project 2 / Phase 4 Budget Optimizer` → feedback loop to Phase 1).

A full-stack FastAPI + React + SQLite + APScheduler platform for a Lahore-based Pakistani women's lawn fashion brand (**ZariLoom Lahore**) to manage products with multi-angle images, store externally generated promo videos and custom thumbnails in **Cloudflare R2** (with local `dry_run` mock storage), connect YouTube channels via **official Google OAuth 2.0**, and automatically schedule and publish videos through **YouTube Data API v3**.

## Key Features

- **User Auth:** Registration, login, PBKDF2 password hashing, and JWT Bearer protection across project/asset routes (seeded demo account: `demo@zariloom.pk` / `DemoPass123!`).
- **Multi-Angle Product Images:** Upload `front`, `back`, `detail`, and `packaging` views to Cloudflare R2 / mock R2 with an interactive product gallery.
- **Official Google OAuth 2.0 Integration:** `/api/auth/youtube/connect`, `/api/auth/youtube/callback`, `/api/auth/youtube/status`, `/api/auth/youtube/disconnect` requesting `youtube.upload` and `youtube.readonly` scopes, encrypting tokens at rest with **Fernet** + automatic refresh.
- **External Video Staging, Thumbnail & Browser Preview:** Note that video generation is done externally; upload `.mp4`, `.mov`, or `.webm` creatives plus custom `.jpg`/`.png`/`.webp` thumbnails, then preview inline with `<video controls>` before scheduling.
- **Automated Background Scheduler & Queue CRUD:** APScheduler polls due jobs automatically, sets `title`, `description`, `tags`, `thumbnail`, and `privacyStatus` (`public`, `unlisted`, `private`), tracks `Scheduled` / `Pending` / `Published` (`Successful`) / `Failed` counts & filters, supports editing, deletion with confirmation, and one-click retry on failed jobs.
- **Ecosystem Feedback Loop:** Displays Phase 4 PKR budget & top-ROAS campaign priorities from `Digital Advertising Budget Optimizer` and triggers Phase 2 sentiment analysis on published videos.

## Live Credential Setup (Cloudflare R2 & Google OAuth 2.0)

Out of the box, `.env.example` runs safely with `R2_MODE=dry_run` and `YOUTUBE_PUBLISH_MODE=dry_run` (no external keys needed). To switch to live cloud storage and live YouTube publishing:

### A. Cloudflare R2 Free Tier Setup
1. Log in to **Cloudflare Dashboard → R2 Object Storage** and create a bucket (e.g., `zariloom-product-videos`).
2. Under **Manage R2 API Tokens**, create an S3-compatible **Object Read & Write** token and note:
   - `R2_ACCOUNT_ID`
   - `R2_ACCESS_KEY_ID`
   - `R2_SECRET_ACCESS_KEY`
3. *(Optional)* Enable `r2.dev` public subdomain or custom domain for `R2_PUBLIC_BASE_URL`, and configure CORS on the bucket if playing videos directly in the browser.
4. Set `R2_MODE=live` and `R2_BUCKET_NAME=zariloom-product-videos` in `.env`.

### B. Google Cloud Console & YouTube OAuth 2.0 Setup
1. Open [Google Cloud Console](https://console.cloud.google.com/), create/select a project, and enable **YouTube Data API v3**.
2. Configure **OAuth consent screen** (External → add your Google account under **Test Users**, and add scopes `https://www.googleapis.com/auth/youtube.upload` and `https://www.googleapis.com/auth/youtube.readonly`).
3. Create **Credentials → OAuth client ID → Web application**:
   - **Authorized JavaScript origins:** `http://localhost:3004`, `http://localhost:8004`
   - **Authorized redirect URI:** `http://localhost:8004/api/auth/youtube/callback` *(must match `YOUTUBE_REDIRECT_URI` in `.env`)*
4. Download the JSON file to `./secrets/client_secrets.json` (or populate `YOUTUBE_CLIENT_ID` and `YOUTUBE_CLIENT_SECRET` in `.env`).
5. Generate a Fernet key for encrypting OAuth tokens at rest:
   ```powershell
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
   Set `YOUTUBE_TOKEN_ENCRYPTION_KEY=<generated_key>` and `YOUTUBE_PUBLISH_MODE=live` in `.env`.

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
