import { useEffect, useState } from "react";
import {
  CalendarClock,
  Edit3,
  ExternalLink,
  Film,
  ImagePlus,
  LogOut,
  Play,
  RefreshCw,
  Send,
  Trash2,
  TrendingUp,
  Youtube,
} from "lucide-react";

type TabId = "products" | "videos" | "scheduler" | "budget";

export default function App() {
  const [token, setToken] = useState<string>(() => localStorage.getItem("pub_token") || "");
  const [user, setUser] = useState<any>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("demo@zariloom.pk");
  const [password, setPassword] = useState("DemoPass123!");

  const [tab, setTab] = useState<TabId>("products");
  const [ytStatus, setYtStatus] = useState<any>(null);
  const [products, setProducts] = useState<any[]>([]);
  const [videos, setVideos] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [budgetData, setBudgetData] = useState<any>(null);
  const [statusMsg, setStatusMsg] = useState("");

  // Product creation state
  const [sku, setSku] = useState("ZL-EID-NEW-01");
  const [prodName, setProdName] = useState("Chandni Eid Embroidered Lawn 3pc");
  const [fabric, setFabric] = useState("90/70 Swiss Voile Lawn");
  const [campaign, setCampaign] = useState("Eid Collection");
  const [pricePkr, setPricePkr] = useState("5850");
  const [targetCity, setTargetCity] = useState("Lahore");
  const [prodDesc, setProdDesc] = useState("3-piece unstitched festive lawn suit.");

  // Multi-angle image upload state
  const [imgProductId, setImgProductId] = useState<number>(1);
  const [imgAngle, setImgAngle] = useState("front");
  const [imgFiles, setImgFiles] = useState<FileList | null>(null);

  // External video upload state
  const [vidProductId, setVidProductId] = useState<number>(1);
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [thumbFile, setThumbFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string>("");

  // Schedule form state
  const [schedProductId, setSchedProductId] = useState<number>(1);
  const [schedVideoId, setSchedVideoId] = useState<number>(1);
  const [jobTitle, setJobTitle] = useState("Eid Collection Lawn Launch | ZariLoom Lahore");
  const [jobDesc, setJobDesc] = useState("Shop 90/70 Swiss Lawn with COD across Lahore, Karachi & Islamabad.");
  const [jobTags, setJobTags] = useState("Pakistan,LawnSuit,EidCollection,Lahore");
  const [privacy, setPrivacy] = useState("unlisted");
  const [scheduledAt, setScheduledAt] = useState(() => {
    const dt = new Date(Date.now() + 5 * 60_000);
    return dt.toISOString().slice(0, 16);
  });
  const [editingJobId, setEditingJobId] = useState<number | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("All");
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [expandedLogId, setExpandedLogId] = useState<number | null>(null);

  const authHeaders = (): HeadersInit => ({ Authorization: `Bearer ${token}` });

  const loadWorkspace = async () => {
    if (!token) return;
    const meRes = await fetch("/api/auth/me", { headers: authHeaders() });
    if (!meRes.ok) {
      localStorage.removeItem("pub_token");
      setToken("");
      return;
    }
    setUser(await meRes.json());
    const [yt, pr, vd, jb, bd] = await Promise.all([
      fetch("/api/auth/youtube/status", { headers: authHeaders() }).then((r) => r.json()),
      fetch("/api/products", { headers: authHeaders() }).then((r) => r.json()),
      fetch("/api/videos", { headers: authHeaders() }).then((r) => r.json()),
      fetch("/api/jobs", { headers: authHeaders() }).then((r) => r.json()),
      fetch("/api/ecosystem/budget-priorities").then((r) => r.json()),
    ]);
    setYtStatus(yt);
    setProducts(pr.products || []);
    setVideos(vd.videos || []);
    setJobs(jb.jobs || []);
    setBudgetData(bd);
    if (pr.products?.length) {
      setImgProductId((prev) => prev || pr.products[0].id);
      setVidProductId((prev) => prev || pr.products[0].id);
      setSchedProductId((prev) => prev || pr.products[0].id);
    }
    if (vd.videos?.length) {
      setSchedVideoId((prev) => prev || vd.videos[0].id);
      if (!previewUrl) setPreviewUrl(vd.videos[0].storage_url);
    }
  };

  useEffect(() => {
    loadWorkspace().catch((e) => setStatusMsg(e.message));
  }, [token]);

  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    const url = authMode === "login" ? "/api/auth/login" : "/api/auth/register";
    const body = authMode === "login" ? { email, password } : { full_name: fullName, email, password };
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      setStatusMsg(data.detail || "Authentication failed");
      return;
    }
    localStorage.setItem("pub_token", data.access_token);
    setToken(data.access_token);
    setStatusMsg("");
  };

  const connectYouTube = async () => {
    const res = await fetch("/api/auth/youtube/connect", { headers: authHeaders() }).then((r) =>
      r.json()
    );
    if (res.mode === "dry_run" && !res.oauth_configured) {
      const cb = await fetch(res.auth_url).then((r) => r.json());
      setStatusMsg(`YouTube OAuth connected (${cb.channel_title}) — encrypted at rest.`);
      await loadWorkspace();
    } else {
      window.location.href = res.auth_url;
    }
  };

  const disconnectYouTube = async () => {
    await fetch("/api/auth/youtube/disconnect", { method: "POST", headers: authHeaders() });
    setStatusMsg("YouTube account disconnected.");
    await loadWorkspace();
  };

  const createProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await fetch("/api/products", {
      method: "POST",
      headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({
        sku_code: sku,
        name: prodName,
        category: "Lawn suit",
        fabric,
        campaign,
        price_pkr: Number(pricePkr),
        target_city: targetCity,
        description: prodDesc,
      }),
    });
    const data = await res.json();
    setStatusMsg(res.ok ? `Created SKU ${data.sku_code}` : data.detail);
    await loadWorkspace();
  };

  const uploadImages = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!imgFiles || imgFiles.length === 0) return;
    const form = new FormData();
    Array.from(imgFiles).forEach((f) => {
      form.append("files", f);
      form.append("angles", imgAngle);
    });
    const res = await fetch(`/api/products/${imgProductId}/images`, {
      method: "POST",
      headers: authHeaders(),
      body: form,
    });
    const data = await res.json();
    setStatusMsg(res.ok ? `Uploaded ${data.uploaded.length} angle image(s) to R2/storage.` : data.detail);
    await loadWorkspace();
  };

  const uploadVideo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!videoFile) return;
    const form = new FormData();
    form.append("product_id", String(vidProductId));
    form.append("video_file", videoFile);
    if (thumbFile) form.append("thumbnail_file", thumbFile);
    const res = await fetch("/api/videos/upload", {
      method: "POST",
      headers: authHeaders(),
      body: form,
    });
    const data = await res.json();
    if (res.ok) {
      setPreviewUrl(data.storage_url);
      setSchedVideoId(data.id);
      setStatusMsg(`Uploaded ${data.filename} (${data.storage_mode}). Ready to preview & schedule.`);
    } else {
      setStatusMsg(data.detail || "Upload failed");
    }
    await loadWorkspace();
  };

  const saveScheduleJob = async (e: React.FormEvent) => {
    e.preventDefault();
    const isoTime = new Date(scheduledAt).toISOString();
    const url = editingJobId ? `/api/jobs/${editingJobId}` : "/api/jobs";
    const method = editingJobId ? "PUT" : "POST";
    const payload = editingJobId
      ? { title: jobTitle, description: jobDesc, tags_csv: jobTags, privacy_status: privacy, scheduled_at: isoTime }
      : {
          product_id: schedProductId,
          video_id: schedVideoId,
          title: jobTitle,
          description: jobDesc,
          tags_csv: jobTags,
          privacy_status: privacy,
          scheduled_at: isoTime,
          status: "Scheduled",
        };
    const res = await fetch(url, {
      method,
      headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    setStatusMsg(res.ok ? `Saved job #${data.id} (${data.status}).` : data.detail);
    setEditingJobId(null);
    await loadWorkspace();
  };

  const publishNow = async (jobId: number) => {
    const res = await fetch(`/api/jobs/${jobId}/publish-now`, {
      method: "POST",
      headers: authHeaders(),
    });
    const data = await res.json();
    setStatusMsg(res.ok ? `Published #${jobId} -> ${data.youtube_url}` : data.detail);
    await loadWorkspace();
  };

  const retryJob = async (jobId: number) => {
    const res = await fetch(`/api/jobs/${jobId}/retry`, {
      method: "POST",
      headers: authHeaders(),
    });
    const data = await res.json();
    setStatusMsg(res.ok ? `Retry succeeded #${jobId} -> ${data.youtube_url}` : data.detail || "Retry failed");
    await loadWorkspace();
  };

  const deleteJob = async (jobId: number) => {
    const res = await fetch(`/api/jobs/${jobId}`, { method: "DELETE", headers: authHeaders() });
    setConfirmDeleteId(null);
    setStatusMsg(res.ok ? `Deleted job #${jobId}.` : "Failed to delete job.");
    await loadWorkspace();
  };

  const triggerSentiment = async (jobId: number) => {
    const res = await fetch(`/api/jobs/${jobId}/trigger-sentiment`, {
      method: "POST",
      headers: authHeaders(),
    });
    const data = await res.json();
    setStatusMsg(
      data.triggered
        ? `Sent to Project 1 / Phase 2 Sentiment: ${data.phase2_response?.summary?.comments_analyzed} comments analyzed.`
        : data.note || "Run Phase 2 sentiment CLI manually."
    );
  };

  if (!token) {
    return (
      <div className="container" style={{ maxWidth: 480, marginTop: 48 }}>
        <div className="header">
          <span className="badge">Project 4 / Phase 1</span>
          <h1 style={{ margin: "6px 0", fontSize: 22 }}>Product Video Publisher</h1>
          <p style={{ margin: 0, fontSize: 13, opacity: 0.9 }}>
            Sign in to manage Pakistani lawn SKUs, R2 assets, YouTube OAuth 2.0 &amp; schedules.
          </p>
        </div>
        <div className="card">
          <div className="tabs">
            <button className={`tab-btn ${authMode === "login" ? "active" : ""}`} onClick={() => setAuthMode("login")}>
              Login
            </button>
            <button className={`tab-btn ${authMode === "register" ? "active" : ""}`} onClick={() => setAuthMode("register")}>
              Register
            </button>
          </div>
          {statusMsg && <p style={{ color: "#dc2626", fontSize: 13 }}>{statusMsg}</p>}
          <form onSubmit={handleAuth}>
            {authMode === "register" && (
              <input className="input" placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            )}
            <input className="input" type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            <input className="input" type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            <button className="btn" type="submit" style={{ width: "100%", justifyContent: "center" }}>
              {authMode === "login" ? "Sign In (Demo Seed Pre-filled)" : "Create Studio Account"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="container">
      <div className="header">
        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
          <div>
            <span className="badge">Project 4 / Phase 1</span>
            <span className="badge">Cloudflare R2 + YouTube OAuth 2.0 + APScheduler</span>
            <span className="badge">Port 8004 / 3004</span>
            <h1 style={{ margin: "6px 0 4px", fontSize: 23 }}>
              Automated Product Video Scheduler &amp; YouTube Publisher
            </h1>
            <p style={{ margin: 0, fontSize: 13, opacity: 0.9 }}>
              Signed in as <strong>{user?.email}</strong> · Videos are generated externally; upload
              MP4/MOV/WebM, preview, schedule, and publish automatically.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            {ytStatus?.connected ? (
              <button className="btn secondary" onClick={disconnectYouTube}>
                <Youtube size={14} /> {ytStatus.channel_title} (Disconnect)
              </button>
            ) : (
              <button className="btn" style={{ background: "#dc2626" }} onClick={connectYouTube}>
                <Youtube size={14} /> Connect YouTube OAuth 2.0
              </button>
            )}
            <button
              className="btn secondary"
              onClick={() => {
                localStorage.removeItem("pub_token");
                setToken("");
              }}
            >
              <LogOut size={14} /> Logout
            </button>
          </div>
        </div>
      </div>

      {statusMsg && (
        <div className="card" style={{ background: "#eef2ff", borderColor: "#6366f1", display: "flex", justifyContent: "space-between" }}>
          <span style={{ fontSize: 13, fontWeight: 600 }}>{statusMsg}</span>
          <button className="btn secondary" onClick={() => setStatusMsg("")}>Dismiss</button>
        </div>
      )}

      <div className="tabs">
        <button className={`tab-btn ${tab === "products" ? "active" : ""}`} onClick={() => setTab("products")}>
          <ImagePlus size={15} /> 1. Products &amp; Multi-Angle Images
        </button>
        <button className={`tab-btn ${tab === "videos" ? "active" : ""}`} onClick={() => setTab("videos")}>
          <Film size={15} /> 2. Upload &amp; Preview Video
        </button>
        <button className={`tab-btn ${tab === "scheduler" ? "active" : ""}`} onClick={() => setTab("scheduler")}>
          <CalendarClock size={15} /> 3. Scheduler &amp; YouTube Queue
        </button>
        <button className={`tab-btn ${tab === "budget" ? "active" : ""}`} onClick={() => setTab("budget")}>
          <TrendingUp size={15} /> 4. Phase 4 Budget Feedback
        </button>
      </div>

      {tab === "products" && (
        <div className="grid-2">
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Create Lawn Suit Product Project</h3>
            <form onSubmit={createProduct}>
              <input className="input" placeholder="SKU Code" value={sku} onChange={(e) => setSku(e.target.value)} required />
              <input className="input" placeholder="Product Name" value={prodName} onChange={(e) => setProdName(e.target.value)} required />
              <input className="input" placeholder="Fabric (e.g. 90/70 Lawn)" value={fabric} onChange={(e) => setFabric(e.target.value)} />
              <select value={campaign} onChange={(e) => setCampaign(e.target.value)}>
                <option>Eid Collection</option>
                <option>11.11 Sale</option>
                <option>12.12 Sale</option>
                <option>Summer Lawn</option>
              </select>
              <input className="input" type="number" placeholder="Price (PKR)" value={pricePkr} onChange={(e) => setPricePkr(e.target.value)} required />
              <select value={targetCity} onChange={(e) => setTargetCity(e.target.value)}>
                <option>Lahore</option>
                <option>Karachi</option>
                <option>Islamabad</option>
                <option>Rawalpindi</option>
                <option>Faisalabad</option>
              </select>
              <textarea className="input" rows={2} placeholder="Description" value={prodDesc} onChange={(e) => setProdDesc(e.target.value)} />
              <button className="btn" type="submit">Create Product</button>
            </form>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Upload Multi-Angle Product Images (R2)</h3>
            <form onSubmit={uploadImages}>
              <select value={imgProductId} onChange={(e) => setImgProductId(Number(e.target.value))}>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>{p.sku_code} — {p.name}</option>
                ))}
              </select>
              <select value={imgAngle} onChange={(e) => setImgAngle(e.target.value)}>
                <option value="front">Angle: Front</option>
                <option value="back">Angle: Back</option>
                <option value="detail">Angle: Fabric Detail</option>
                <option value="packaging">Angle: Packaging</option>
              </select>
              <input className="input" type="file" multiple accept=".png,.jpg,.jpeg,.webp" onChange={(e) => setImgFiles(e.target.files)} />
              <button className="btn" type="submit">Upload Images</button>
            </form>

            <h4 style={{ marginBottom: 8 }}>Product Gallery</h4>
            {products.map((p) => (
              <div key={p.id} style={{ borderTop: "1px solid #e2e8f0", paddingTop: 8, marginTop: 8 }}>
                <strong>{p.sku_code}</strong> · {p.name} (Rs. {Number(p.price_pkr).toLocaleString()} · {p.campaign} · {p.target_city})
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 6 }}>
                  {(p.images || []).map((img: any) => (
                    <div key={img.id} style={{ textAlign: "center", fontSize: 11 }}>
                      <img src={img.storage_url} alt={img.angle} style={{ width: 64, height: 64, objectFit: "cover", borderRadius: 6, border: "1px solid #cbd5e1" }} />
                      <div>{img.angle}</div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "videos" && (
        <div className="grid-2">
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Upload Externally Generated Video to R2</h3>
            <p style={{ fontSize: 12, color: "#475569" }}>
              Note: Video generation is performed externally. Upload finished <code>.mp4</code>,{" "}
              <code>.mov</code>, or <code>.webm</code> product creatives + optional thumbnail.
            </p>
            <form onSubmit={uploadVideo}>
              <select value={vidProductId} onChange={(e) => setVidProductId(Number(e.target.value))}>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>{p.sku_code} — {p.name}</option>
                ))}
              </select>
              <label style={{ fontSize: 12, fontWeight: 600 }}>Video File (.mp4/.mov/.webm)</label>
              <input className="input" type="file" accept=".mp4,.mov,.webm" onChange={(e) => setVideoFile(e.target.files?.[0] || null)} required />
              <label style={{ fontSize: 12, fontWeight: 600 }}>Optional Thumbnail (.jpg/.png/.webp)</label>
              <input className="input" type="file" accept=".jpg,.jpeg,.png,.webp" onChange={(e) => setThumbFile(e.target.files?.[0] || null)} />
              <button className="btn" type="submit">Upload Video Asset</button>
            </form>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>In-Browser Video Preview</h3>
            {previewUrl ? (
              <video key={previewUrl} controls style={{ width: "100%", borderRadius: 10, maxHeight: 280, background: "#000" }}>
                <source src={previewUrl} />
              </video>
            ) : (
              <p style={{ fontSize: 13, color: "#64748b" }}>Upload or select a video below to preview.</p>
            )}
            <table style={{ marginTop: 10 }}>
              <thead>
                <tr><th>File</th><th>Thumbnail</th><th>Product</th><th>Mode</th><th>Action</th></tr>
              </thead>
              <tbody>
                {videos.map((v) => (
                  <tr key={v.id}>
                    <td>{v.filename}</td>
                    <td>
                      {v.thumbnail_url ? (
                        <img
                          src={v.thumbnail_url}
                          alt="thumb"
                          style={{ width: 48, height: 32, objectFit: "cover", borderRadius: 4 }}
                        />
                      ) : (
                        <span style={{ fontSize: 11, color: "#94a3b8" }}>None</span>
                      )}
                    </td>
                    <td>{v.product_name}</td>
                    <td>{v.storage_mode}</td>
                    <td>
                      <button className="btn secondary" onClick={() => setPreviewUrl(v.storage_url)}>
                        Preview
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "scheduler" && (
        <div className="grid-2">
          <div className="card">
            <h3 style={{ marginTop: 0 }}>{editingJobId ? `Edit Scheduled Job #${editingJobId}` : "Schedule YouTube Publish"}</h3>
            <form onSubmit={saveScheduleJob}>
              {!editingJobId && (
                <>
                  <select value={schedProductId} onChange={(e) => setSchedProductId(Number(e.target.value))}>
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>{p.sku_code} — {p.name}</option>
                    ))}
                  </select>
                  <select value={schedVideoId} onChange={(e) => setSchedVideoId(Number(e.target.value))}>
                    {videos.map((v) => (
                      <option key={v.id} value={v.id}>#{v.id} — {v.filename}</option>
                    ))}
                  </select>
                </>
              )}
              <input className="input" placeholder="YouTube Title (max 100 chars)" value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} maxLength={100} required />
              <textarea className="input" rows={3} placeholder="YouTube Description" value={jobDesc} onChange={(e) => setJobDesc(e.target.value)} />
              <input className="input" placeholder="Comma-separated Tags" value={jobTags} onChange={(e) => setJobTags(e.target.value)} />
              <select value={privacy} onChange={(e) => setPrivacy(e.target.value)}>
                <option value="unlisted">Privacy: unlisted</option>
                <option value="private">Privacy: private</option>
                <option value="public">Privacy: public</option>
              </select>
              <label style={{ fontSize: 12, fontWeight: 600 }}>Scheduled Date &amp; Time (Local)</label>
              <input className="input" type="datetime-local" value={scheduledAt} onChange={(e) => setScheduledAt(e.target.value)} required />
              <div style={{ display: "flex", gap: 8 }}>
                <button className="btn" type="submit">{editingJobId ? "Update Schedule" : "Schedule Job"}</button>
                {editingJobId && (
                  <button className="btn secondary" type="button" onClick={() => setEditingJobId(null)}>Cancel</button>
                )}
              </div>
            </form>
          </div>

          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <h3 style={{ margin: 0 }}>Publish Queue &amp; Status Logs</h3>
              <button
                className="btn secondary"
                onClick={async () => {
                  await fetch("/api/scheduler/run-due", { method: "POST", headers: authHeaders() });
                  await loadWorkspace();
                }}
              >
                <RefreshCw size={13} /> Poll Due Jobs
              </button>
            </div>

            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
              {[
                { key: "All", label: `All (${jobs.length})` },
                { key: "Scheduled", label: `Scheduled (${jobs.filter((x) => x.status === "Scheduled").length})` },
                { key: "Pending", label: `Pending (${jobs.filter((x) => x.status === "Pending").length})` },
                { key: "Published", label: `Successful (${jobs.filter((x) => x.status === "Published").length})` },
                { key: "Failed", label: `Failed (${jobs.filter((x) => x.status === "Failed").length})` },
                { key: "Draft", label: `Draft (${jobs.filter((x) => x.status === "Draft").length})` },
              ].map((st) => (
                <button
                  key={st.key}
                  className={`tab-btn ${statusFilter === st.key ? "active" : ""}`}
                  style={{ padding: "6px 10px", fontSize: 12 }}
                  onClick={() => setStatusFilter(st.key)}
                >
                  {st.label}
                </button>
              ))}
            </div>

            {jobs
              .filter((j) => statusFilter === "All" || j.status === statusFilter)
              .map((j) => (
                <div key={j.id} className="card" style={{ padding: 12, marginBottom: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      {j.thumbnail_url && (
                        <img
                          src={j.thumbnail_url}
                          alt="thumb"
                          style={{ width: 52, height: 34, objectFit: "cover", borderRadius: 6, border: "1px solid #cbd5e1" }}
                        />
                      )}
                      <strong>#{j.id} {j.title}</strong>
                    </div>
                    <span className={`pill pill-${j.status}`}>
                      {j.status === "Published" ? "Successful (Published)" : j.status}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: "#475569", margin: "6px 0" }}>
                    SKU: {j.sku_code} · {j.campaign} · Visibility: <strong>{j.privacy_status}</strong> · Scheduled:{" "}
                    {j.scheduled_at ? new Date(j.scheduled_at).toLocaleString() : "—"}
                  </div>
                  {j.tags?.length > 0 && (
                    <div style={{ fontSize: 11, color: "#64748b", marginBottom: 6 }}>
                      Tags: {j.tags.map((t: string) => `#${t}`).join(" ")}
                    </div>
                  )}
                  {j.status === "Failed" && j.last_error && (
                    <div style={{ fontSize: 12, color: "#991b1b", background: "#fee2e2", padding: "6px 8px", borderRadius: 6, marginBottom: 6 }}>
                      Error (retries: {j.retry_count}): {j.last_error}
                    </div>
                  )}
                  {j.youtube_url && (
                    <div style={{ fontSize: 12, marginBottom: 6 }}>
                      <a href={j.youtube_url} target="_blank" rel="noreferrer" style={{ color: "#2563eb", fontWeight: 600 }}>
                        <ExternalLink size={12} /> {j.youtube_url} ({j.publish_mode})
                      </a>
                    </div>
                  )}
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                    {j.status !== "Published" && j.status !== "Failed" && (
                      <>
                        <button className="btn" onClick={() => publishNow(j.id)}><Play size={12} /> Publish Now</button>
                        <button
                          className="btn secondary"
                          onClick={() => {
                            setEditingJobId(j.id);
                            setJobTitle(j.title);
                            setJobDesc(j.description || "");
                            setJobTags(j.tags_csv || "");
                            setPrivacy(j.privacy_status);
                            if (j.scheduled_at) {
                              const d = new Date(j.scheduled_at);
                              const localIso = new Date(d.getTime() - d.getTimezoneOffset() * 60000)
                                .toISOString()
                                .slice(0, 16);
                              setScheduledAt(localIso);
                            }
                          }}
                        >
                          <Edit3 size={12} /> Edit
                        </button>
                      </>
                    )}
                    {j.status === "Failed" && (
                      <button className="btn" onClick={() => retryJob(j.id)}>
                        <RefreshCw size={12} /> Retry Publish
                      </button>
                    )}
                    {j.status === "Published" && (
                      <button className="btn secondary" onClick={() => triggerSentiment(j.id)}>
                        <Send size={12} /> Send to Phase 2 Sentiment
                      </button>
                    )}
                    <button
                      className="btn secondary"
                      onClick={() => setExpandedLogId(expandedLogId === j.id ? null : j.id)}
                    >
                      Logs ({j.logs?.length || 0})
                    </button>
                    {confirmDeleteId === j.id ? (
                      <>
                        <button className="btn danger" onClick={() => deleteJob(j.id)}>Confirm Delete</button>
                        <button className="btn secondary" onClick={() => setConfirmDeleteId(null)}>Cancel</button>
                      </>
                    ) : (
                      <button className="btn danger" onClick={() => setConfirmDeleteId(j.id)}>
                        <Trash2 size={12} /> Delete
                      </button>
                    )}
                  </div>
                  {expandedLogId === j.id && j.logs?.length > 0 && (
                    <ul style={{ marginTop: 8, paddingLeft: 18, fontSize: 11, color: "#334155" }}>
                      {j.logs.map((lg: any) => (
                        <li key={lg.id}>
                          <strong>[{lg.level}]</strong> {lg.message}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
          </div>
        </div>
      )}

      {tab === "budget" && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Closed Feedback Loop: Project 2 / Phase 4 Budget Priorities</h3>
          <p style={{ fontSize: 13, color: "#475569" }}>
            Source: <code>{budgetData?.source || "unavailable"}</code> — guides which platforms and
            top-ROAS campaigns get upcoming product video drops.
          </p>
          <div className="grid-2">
            <table>
              <thead>
                <tr><th>Platform</th><th>Recommended (PKR)</th><th>Share %</th><th>Delta (pp)</th><th>Adj ROAS</th></tr>
              </thead>
              <tbody>
                {(budgetData?.recommendations || []).map((r: any) => (
                  <tr key={r.platform}>
                    <td><strong>{r.platform}</strong></td>
                    <td>Rs. {Number(r.recommended_budget || 0).toLocaleString()}</td>
                    <td>{Number(r.recommended_share_pct || 0).toFixed(2)}%</td>
                    <td>{Number(r.share_change_pp || 0).toFixed(2)}</td>
                    <td>{Number(r.adjusted_roas || 0).toFixed(2)}x</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <table>
              <thead>
                <tr><th>Top Campaign</th><th>Revenue (PKR)</th><th>ROAS</th></tr>
              </thead>
              <tbody>
                {(budgetData?.top_campaigns || []).slice(0, 8).map((c: any) => (
                  <tr key={c.campaign}>
                    <td>{c.campaign}</td>
                    <td>Rs. {Number(c.revenue || 0).toLocaleString()}</td>
                    <td>{Number(c.roas || 0).toFixed(2)}x</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
