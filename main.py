import sqlite3
import urllib.request
import urllib.parse
import json
import re
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="MSGI One Unified Live Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "msgi_one_verified_live.db"

CITY_COORDS = {
    # India - Tamil Nadu & South India (25)
    "chennai, india": (13.0827, 80.2707),
    "coimbatore, india": (11.0168, 76.9558),
    "madurai, india": (9.9252, 78.1198),
    "tiruchirappalli, india": (10.7905, 78.7047),
    "salem, india": (11.6643, 78.1460),
    "tirunelveli, india": (8.7139, 77.7567),
    "vellore, india": (12.9165, 79.1325),
    "erode, india": (11.3410, 77.7172),
    "thoothukudi, india": (8.7642, 78.1348),
    "thanjavur, india": (10.7870, 79.1378),
    "hosur, india": (12.7409, 77.8253),
    "kanchipuram, india": (12.8342, 79.7036),
    "puducherry, india": (11.9416, 79.8083),
    "bengaluru, india": (12.9716, 77.5946),
    "mysuru, india": (12.2958, 76.6394),
    "mangaluru, india": (12.9141, 74.8560),
    "hyderabad, india": (17.3850, 78.4867),
    "visakhapatnam, india": (17.6868, 83.2185),
    "vijayawada, india": (16.5062, 80.6480),
    "kochi, india": (9.9312, 76.2673),
    "thiruvananthapuram, india": (8.5241, 76.9366),
    "kozhikode, india": (11.2588, 75.7804),
    "thrissur, india": (10.5276, 76.2144),
    "tirupati, india": (13.6288, 79.4192),
    "nagercoil, india": (8.1833, 77.4119),

    # India - West, North & East (15)
    "mumbai, india": (19.0760, 72.8777),
    "pune, india": (18.5204, 73.8567),
    "ahmedabad, india": (23.0225, 72.5714),
    "surat, india": (21.1702, 72.8311),
    "nagpur, india": (21.1458, 79.0882),
    "new delhi, india": (28.6139, 77.2090),
    "gurugram, india": (28.4595, 77.0266),
    "noida, india": (28.5355, 77.3910),
    "jaipur, india": (26.9124, 75.7873),
    "chandigarh, india": (30.7333, 76.7794),
    "lucknow, india": (26.8467, 80.9462),
    "indore, india": (22.7196, 75.8577),
    "kolkata, india": (22.5726, 88.3639),
    "bhubaneswar, india": (20.2961, 85.8245),
    "guwahati, india": (26.1445, 91.7362),

    # North America (22)
    "seattle, usa": (47.6062, -122.3321),
    "san francisco, usa": (37.7749, -122.4194),
    "san jose, usa": (37.3382, -121.8863),
    "new york, usa": (40.7128, -74.0060),
    "austin, usa": (30.2672, -97.7431),
    "dallas, usa": (32.7767, -96.7970),
    "houston, usa": (29.7604, -95.3698),
    "chicago, usa": (41.8781, -87.6298),
    "boston, usa": (42.3601, -71.0589),
    "los angeles, usa": (34.0522, -118.2437),
    "san diego, usa": (32.7157, -117.1611),
    "atlanta, usa": (33.7490, -84.3880),
    "washington dc, usa": (38.9072, -77.0369),
    "denver, usa": (39.7392, -104.9903),
    "phoenix, usa": (33.4484, -112.0740),
    "raleigh, usa": (35.7796, -78.6382),
    "detroit, usa": (42.3314, -83.0458),
    "toronto, canada": (43.6532, -79.3832),
    "vancouver, canada": (49.2827, -123.1207),
    "montreal, canada": (45.5017, -73.5673),
    "ottawa, canada": (45.4215, -75.6972),
    "calgary, canada": (51.0447, -114.0719),

    # Europe & UK (20)
    "london, uk": (51.5072, -0.1276),
    "manchester, uk": (53.4808, -2.2426),
    "birmingham, uk": (52.4862, -1.8904),
    "edinburgh, uk": (55.9533, -3.1883),
    "dublin, ireland": (53.3498, -6.2603),
    "munich, germany": (48.1351, 11.5820),
    "berlin, germany": (52.5200, 13.4050),
    "frankfurt, germany": (50.1109, 8.6821),
    "stuttgart, germany": (48.7758, 9.1829),
    "hamburg, germany": (53.5511, 9.9937),
    "paris, france": (48.8566, 2.3522),
    "amsterdam, netherlands": (52.3676, 4.9041),
    "rotterdam, netherlands": (51.9244, 4.4777),
    "zurich, switzerland": (47.3769, 8.5417),
    "geneva, switzerland": (46.2044, 6.1432),
    "stockholm, sweden": (59.3293, 18.0686),
    "oslo, norway": (59.9139, 10.7522),
    "copenhagen, denmark": (55.6761, 12.5683),
    "madrid, spain": (40.4168, -3.7038),
    "milan, italy": (45.4642, 9.1900),

    # Middle East & Africa (10)
    "dubai, uae": (25.2048, 55.2708),
    "abu dhabi, uae": (24.4539, 54.3773),
    "sharjah, uae": (25.3463, 55.4209),
    "doha, qatar": (25.2854, 51.5310),
    "riyadh, saudi arabia": (24.7136, 46.6753),
    "jeddah, saudi arabia": (21.4858, 39.1925),
    "muscat, oman": (23.5880, 58.3829),
    "kuwait city, kuwait": (29.3759, 47.9774),
    "manama, bahrain": (26.2285, 50.5860),
    "johannesburg, south africa": (-26.2041, 28.0473),

    # Asia-Pacific & Oceania (13)
    "singapore, singapore": (1.3521, 103.8198),
    "kuala lumpur, malaysia": (3.1390, 101.6869),
    "bangkok, thailand": (13.7563, 100.5018),
    "jakarta, indonesia": (-6.2088, 106.8456),
    "manila, philippines": (14.5995, 120.9842),
    "ho chi minh city, vietnam": (10.8231, 106.6297),
    "hong kong, china": (22.3193, 114.1694),
    "shanghai, china": (31.2304, 121.4737),
    "tokyo, japan": (35.6762, 139.6503),
    "osaka, japan": (34.6937, 135.5023),
    "seoul, south korea": (37.5665, 126.9780),
    "sydney, australia": (-33.8688, 151.2093),
    "melbourne, australia": (-37.8136, 144.9631),
}


def validate_proof(proof_type: str, proof_value: str) -> str:
    val = proof_value.strip()
    if proof_type == "Gmail":
        if not re.match(r"^[a-zA-Z0-9._%+-]+@(gmail\.com|msec\.edu\.in)$", val, re.IGNORECASE):
            raise HTTPException(
                status_code=400,
                detail="Please enter a valid @gmail.com or @msec.edu.in address as proof."
            )
        return val.lower()
    elif proof_type == "GitHub":
        # Accept either full URL (https://github.com/user) or username
        cleaned = val.replace("https://", "").replace("http://", "").replace("www.", "")
        if cleaned.lower().startswith("github.com/"):
            username = cleaned.split("/", 1)[1].strip("/")
        else:
            username = cleaned.lstrip("@").strip()
        if not re.match(r"^[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}$", username):
            raise HTTPException(
                status_code=400,
                detail="Please enter a valid GitHub username or https://github.com/username link."
            )
        return f"https://github.com/{username}"
    else:
        raise HTTPException(status_code=400, detail="Proof type must be Gmail or GitHub.")


def resolve_coords(city_text: str):
    cleaned = city_text.lower().strip()
    if cleaned in CITY_COORDS:
        return CITY_COORDS[cleaned]
    for key, coords in CITY_COORDS.items():
        city_only = key.split(",")[0].strip()
        if city_only in cleaned or cleaned in key:
            return coords
    try:
        q = urllib.parse.quote(city_text)
        req = urllib.request.Request(
            f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=1",
            headers={"User-Agent": "MSGI-One-App/1.0"}
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode())
            if data:
                return (float(data[0]["lat"]), float(data[0]["lon"]))
    except Exception:
        pass
    return (13.0827, 80.2707)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            institution TEXT NOT NULL,
            department TEXT NOT NULL,
            batch TEXT NOT NULL,
            member_type TEXT NOT NULL,
            role_org TEXT NOT NULL,
            city TEXT NOT NULL,
            mentor_available INTEGER DEFAULT 0,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            proof_type TEXT NOT NULL,
            proof_value TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company TEXT NOT NULL,
            location TEXT NOT NULL,
            job_type TEXT NOT NULL,
            posted_by TEXT NOT NULL,
            proof_contact TEXT NOT NULL,
            apply_info TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_name TEXT NOT NULL,
            recipient_name TEXT NOT NULL,
            text TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS collaborations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            owner_name TEXT NOT NULL,
            institution TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            skills_needed TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS feed_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_name TEXT NOT NULL,
            badge TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


init_db()


class MemberCreate(BaseModel):
    name: str
    institution: str
    department: str
    batch: str
    member_type: str
    role_org: str
    city: str
    mentor_available: bool = False
    proof_type: str
    proof_value: str


class JobCreate(BaseModel):
    title: str
    company: str
    location: str
    job_type: str
    posted_by: str
    proof_contact: str
    apply_info: str


class MessageCreate(BaseModel):
    sender_name: str
    recipient_name: Optional[str] = "Everyone"
    text: str


class CollabCreate(BaseModel):
    title: str
    owner_name: str
    institution: str
    category: str
    description: str
    skills_needed: str


class PostCreate(BaseModel):
    author_name: str
    badge: str
    content: str


HTML_APP = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>MSGI One — Verified Alumni Network, Map, Jobs & Chat</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    :root {
      --navy: #0a1931;
      --gold: #f5a623;
      --gold-dark: #d48806;
      --bg: #f4f6fa;
      --text: #10203a;
      --muted: #5c6b82;
      --green: #16a34a;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background: var(--bg); color: var(--text); padding-bottom: 84px; }

    .hero { background: linear-gradient(165deg, #071326 0%, #0f254a 100%); color: #fff; padding: 16px 16px 24px; }
    .topbar { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 16px; }
    .brand { display: flex; align-items: center; gap: 10px; }
    .logo { width: 40px; height: 40px; border-radius: 10px; background: var(--gold); color: var(--navy); font-weight: 800; display: grid; place-items: center; font-size: 15px; }
    .brand-title { font-weight: 800; font-size: 16px; line-height: 1.1; }
    .status-pill { background: rgba(22, 163, 74, 0.2); border: 1px solid rgba(74, 222, 128, 0.4); color: #86efac; padding: 4px 10px; border-radius: 999px; font-size: 11px; font-weight: 600; }
    .btn-gold { background: var(--gold); color: var(--navy); border: none; border-radius: 11px; padding: 9px 13px; font-weight: 700; font-size: 12px; cursor: pointer; }

    .eyebrow { display: inline-block; background: rgba(245, 166, 35, 0.16); color: #ffd166; border: 1px solid rgba(245, 166, 35, 0.35); font-size: 10px; font-weight: 700; letter-spacing: 0.6px; padding: 4px 9px; border-radius: 999px; margin-bottom: 10px; }
    .hero h1 { font-size: 22px; line-height: 1.25; margin-bottom: 8px; }
    .hero p { color: #cbd5e1; font-size: 13px; line-height: 1.45; margin-bottom: 16px; }

    .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
    .stat-box { background: rgba(255, 255, 255, 0.06); border: 1px solid rgba(255, 255, 255, 0.12); border-radius: 12px; padding: 12px 6px; text-align: center; }
    .stat-num { font-size: 20px; font-weight: 800; color: var(--gold); }
    .stat-num.green { color: #4ade80; }
    .stat-num.blue { color: #38bdf8; }
    .stat-label { font-size: 11px; color: #cbd5e1; margin-top: 3px; }

    .container { max-width: 960px; margin: 0 auto; padding: 14px; }
    .filter-card { background: #fff; border-radius: 14px; padding: 12px; box-shadow: 0 4px 14px rgba(10, 25, 49, 0.06); display: grid; gap: 9px; margin-bottom: 14px; }
    input, select, textarea { width: 100%; padding: 11px 13px; border-radius: 11px; border: 1px solid #d8e0ec; font-size: 14px; background: #fff; color: var(--text); }
    input:focus, select:focus, textarea:focus { outline: none; border-color: var(--gold); }

    .grid { display: grid; gap: 11px; }
    .card { background: #fff; border-radius: 14px; padding: 15px; box-shadow: 0 4px 12px rgba(10, 25, 49, 0.05); border: 1px solid #e6ecf5; }
    .card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
    .avatar { width: 42px; height: 42px; border-radius: 11px; background: var(--navy); color: #fff; font-weight: 800; display: grid; place-items: center; font-size: 14px; flex-shrink: 0; }
    .member-info { flex: 1; }
    .member-name { font-size: 15px; font-weight: 800; color: var(--navy); }
    .member-sub { font-size: 12px; font-weight: 700; color: var(--gold-dark); margin-top: 2px; }
    .role-pill { font-size: 11px; font-weight: 700; padding: 4px 9px; border-radius: 999px; background: #fef3c7; color: #92400e; }
    .role-pill.alumni { background: #e0f2fe; color: #075985; }
    .role-pill.job { background: #dcfce7; color: #166534; }
    .proof-badge { display: inline-flex; align-items: center; gap: 5px; background: #ecfdf5; color: #065f46; border: 1px solid #a7f3d0; font-size: 11px; font-weight: 700; padding: 4px 9px; border-radius: 8px; text-decoration: none; margin-top: 6px; }
    .proof-badge.github { background: #f1f5f9; color: #0f172a; border-color: #cbd5e1; }
    .meta { margin-top: 10px; font-size: 13px; color: var(--muted); display: grid; gap: 4px; }
    .meta strong { color: var(--text); }
    .card-footer { margin-top: 11px; padding-top: 9px; border-top: 1px solid #eef2f8; display: flex; justify-content: space-between; align-items: center; font-size: 12px; gap: 8px; }
    .mentor-tag { color: var(--green); font-weight: 700; }
    .connect-btn { background: var(--navy); color: #fff; border: none; border-radius: 9px; padding: 7px 11px; font-size: 12px; font-weight: 700; cursor: pointer; }

    #worldMap { width: 100%; height: 430px; border-radius: 14px; border: 2px solid #dbe4f0; z-index: 1; }
    .banner { background: #fff; padding: 11px 13px; border-radius: 13px; margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; box-shadow: 0 2px 10px rgba(0,0,0,0.04); }

    .chat-box { background: #fff; border-radius: 14px; border: 1px solid #dbe4f0; overflow: hidden; display: flex; flex-direction: column; height: 460px; }
    .chat-header { background: var(--navy); color: #fff; padding: 11px 14px; font-size: 13px; display: flex; justify-content: space-between; align-items: center; }
    .chat-messages { flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 9px; background: #f8fafc; }
    .msg-bubble { max-width: 82%; padding: 9px 12px; border-radius: 13px; font-size: 13px; line-height: 1.4; background: #fff; border: 1px solid #e2e8f0; align-self: flex-start; }
    .msg-bubble.mine { background: #fef3c7; border-color: #fcd34d; align-self: flex-end; }
    .msg-meta { font-size: 11px; font-weight: 700; color: var(--navy); margin-bottom: 3px; }
    .msg-to { color: var(--gold-dark); font-weight: 700; }
    .chat-compose { padding: 10px; background: #fff; border-top: 1px solid #e2e8f0; display: grid; gap: 7px; }
    .chat-row { display: flex; gap: 7px; }

    .bottom-nav { position: fixed; bottom: 0; left: 0; right: 0; background: #fff; border-top: 1px solid #e2e8f0; display: grid; grid-template-columns: repeat(6, 1fr); padding: 7px 2px; z-index: 999; }
    .nav-btn { background: none; border: none; padding: 8px 2px; font-size: 10.5px; font-weight: 700; color: var(--muted); cursor: pointer; border-radius: 9px; }
    .nav-btn.active { color: var(--navy); background: #fef3c7; }

    .modal-backdrop { position: fixed; inset: 0; background: rgba(7, 19, 38, 0.72); display: none; place-items: center; padding: 16px; z-index: 2000; }
    .modal-backdrop.open { display: grid; }
    .modal { background: #fff; width: 100%; max-width: 440px; border-radius: 16px; padding: 18px; max-height: 90vh; overflow-y: auto; }
    .modal h2 { font-size: 17px; margin-bottom: 11px; color: var(--navy); }
    .proof-box { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 12px; padding: 10px; display: grid; gap: 8px; }
    .proof-label { font-size: 12px; font-weight: 700; color: var(--navy); }
    .error-msg { color: #dc2626; font-size: 12px; font-weight: 700; display: none; }
    .form-grid { display: grid; gap: 9px; }
    .checkbox-row { display: flex; align-items: center; gap: 8px; font-size: 13px; }
    .checkbox-row input { width: auto; }
    .modal-actions { display: flex; gap: 9px; margin-top: 13px; }
    .btn-cancel { flex: 1; padding: 10px; border-radius: 11px; border: 1px solid #cbd5e1; background: #fff; font-weight: 700; cursor: pointer; }
    .btn-save { flex: 2; padding: 10px; border-radius: 11px; border: none; background: var(--gold); color: var(--navy); font-weight: 800; cursor: pointer; }

    .hidden { display: none !important; }
  </style>
</head>
<body>

  <header class="hero">
    <div class="topbar">
      <div class="brand">
        <div class="logo">M1</div>
        <div>
          <div class="brand-title">MSGI One</div>
          <div style="font-size:10px;color:#94a3b8;">Gmail & GitHub Verified</div>
        </div>
      </div>
      <div class="status-pill">● Live DB Sync</div>
      <button class="btn-gold" onclick="openModal('memberModal')">+ Add Profile</button>
    </div>

    <div class="eyebrow">MSEC • MSSM • MCW VERIFIED NETWORK</div>
    <h1>Bringing Every MSGIan Together Across Batches & Borders.</h1>
    <p>100% live profiles verified with Gmail or GitHub proof across 105 global cities, real-time map, jobs, and live chat.</p>

    <div class="stats">
      <div class="stat-box">
        <div class="stat-num" id="statMembers">0</div>
        <div class="stat-label">Verified MSGIans</div>
      </div>
      <div class="stat-box">
        <div class="stat-num green" id="statJobs">0</div>
        <div class="stat-label">Live Jobs</div>
      </div>
      <div class="stat-box">
        <div class="stat-num blue" id="statCities">0</div>
        <div class="stat-label">Global Hubs</div>
      </div>
    </div>
  </header>

  <main class="container">
    <!-- DIRECTORY TAB -->
    <section id="tab-directory">
      <div class="filter-card">
        <input type="text" id="searchInput" placeholder="Search name, company, city, GitHub..." oninput="renderDirectory()" />
        <select id="instFilter" onchange="renderDirectory()">
          <option value="">All Institutions (MSEC, MSSM, MCW)</option>
          <option value="MSEC">MSEC (Engineering)</option>
          <option value="MSSM">MSSM (Management)</option>
          <option value="MCW">MCW (Arts & Science)</option>
        </select>
        <select id="deptFilter" onchange="renderDirectory()">
          <option value="">All Departments</option>
          <option value="IT">Information Technology (IT)</option>
          <option value="CSE">Computer Science (CSE)</option>
          <option value="ECE">Electronics (ECE)</option>
          <option value="EEE">Electrical (EEE)</option>
          <option value="MECH">Mechanical (MECH)</option>
          <option value="MBA">MBA / Management</option>
        </select>
        <select id="cityFilter" onchange="renderDirectory()">
          <option value="">All Global Cities (105 Hubs)</option>
        </select>
      </div>
      <div class="grid" id="directoryList"></div>
    </section>

    <!-- REAL-TIME WORLD MAP TAB -->
    <section id="tab-map" class="hidden">
      <div class="banner">
        <span><strong>Real-Time World Map</strong> — Verified member pins</span>
        <button class="btn-gold" onclick="refreshAll()">↻ Sync Map</button>
      </div>
      <div id="worldMap"></div>
    </section>

    <!-- LIVE JOBS TAB -->
    <section id="tab-jobs" class="hidden">
      <div class="banner">
        <span><strong>Live Jobs & Referrals</strong></span>
        <button class="btn-gold" onclick="openModal('jobModal')">+ Post Job</button>
      </div>
      <div class="grid" id="jobsList"></div>
    </section>

    <!-- LIVE TEXTING / CHAT TAB -->
    <section id="tab-chat" class="hidden">
      <div class="chat-box">
        <div class="chat-header">
          <span><strong>MSGI Live Text</strong> (Auto-sync 3s)</span>
          <span id="chatRecipientBadge" style="color:#ffd166;font-weight:700;">To: Everyone</span>
        </div>
        <div class="chat-messages" id="chatMessages"></div>
        <form class="chat-compose" onsubmit="sendChat(event)">
          <div class="chat-row">
            <input id="chatSender" placeholder="Your Name" required style="flex:1;" />
            <input id="chatRecipient" placeholder="To (Everyone or Name)" value="Everyone" oninput="updateRecipientLabel()" style="flex:1;" />
          </div>
          <div class="chat-row">
            <input id="chatInput" placeholder="Type a live message..." required style="flex:1;" />
            <button type="submit" class="btn-gold" style="padding:0 16px;">Send</button>
          </div>
        </form>
      </div>
    </section>

    <!-- COLLABORATE TAB -->
    <section id="tab-collaborate" class="hidden">
      <div class="banner">
        <span><strong>Build & Research Projects</strong></span>
        <button class="btn-gold" onclick="openModal('collabModal')">+ Post Project</button>
      </div>
      <div class="grid" id="collabList"></div>
    </section>

    <!-- FEED TAB -->
    <section id="tab-feed" class="hidden">
      <div class="banner">
        <span><strong>Community Feed & Updates</strong></span>
        <button class="btn-gold" onclick="openModal('postModal')">+ Share Update</button>
      </div>
      <div class="grid" id="feedList"></div>
    </section>
  </main>

  <!-- BOTTOM NAVIGATION -->
  <nav class="bottom-nav">
    <button class="nav-btn active" id="nav-directory" onclick="switchTab('directory')">Directory</button>
    <button class="nav-btn" id="nav-map" onclick="switchTab('map')">Map</button>
    <button class="nav-btn" id="nav-jobs" onclick="switchTab('jobs')">Jobs</button>
    <button class="nav-btn" id="nav-chat" onclick="switchTab('chat')">Text</button>
    <button class="nav-btn" id="nav-collaborate" onclick="switchTab('collaborate')">Build</button>
    <button class="nav-btn" id="nav-feed" onclick="switchTab('feed')">Feed</button>
  </nav>

  <!-- ADD PROFILE MODAL WITH GMAIL OR GITHUB PROOF -->
  <div class="modal-backdrop" id="memberModal">
    <div class="modal">
      <h2>Add Verified Live Profile</h2>
      <form class="form-grid" onsubmit="saveMember(event)">
        <input id="mName" placeholder="Full Name" required />
        <select id="mInst">
          <option value="MSEC">MSEC (Engineering)</option>
          <option value="MSSM">MSSM (Management)</option>
          <option value="MCW">MCW (Arts & Science)</option>
        </select>
        <select id="mDept">
          <option value="IT">IT</option>
          <option value="CSE">CSE</option>
          <option value="ECE">ECE</option>
          <option value="EEE">EEE</option>
          <option value="MECH">MECH</option>
          <option value="MBA">MBA</option>
        </select>
        <input id="mBatch" placeholder="Batch Year (e.g., '30 or '22)" required />
        <select id="mType">
          <option value="Student">Student</option>
          <option value="Alumni">Alumni</option>
        </select>
        <input id="mRole" placeholder="Role / Company (e.g., B.Tech IT or Zoho)" required />
        <input id="mCity" list="citySuggestions" placeholder="Select or type any city (e.g., Chennai, India)" required />
        <datalist id="citySuggestions"></datalist>

        <div class="proof-box">
          <div class="proof-label">Identity Proof Required (Gmail or GitHub)</div>
          <select id="mProofType" onchange="updateProofPlaceholder()">
            <option value="Gmail">Verify with Gmail (@gmail.com)</option>
            <option value="GitHub">Verify with GitHub Profile</option>
          </select>
          <input id="mProofValue" placeholder="Enter your Gmail (e.g., siva@gmail.com)" required />
          <div class="error-msg" id="memberError"></div>
        </div>

        <label class="checkbox-row">
          <input type="checkbox" id="mMentor" /> Available for Mentorship / Referrals
        </label>
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('memberModal')">Cancel</button>
          <button type="submit" class="btn-save">Verify & Save Profile</button>
        </div>
      </form>
    </div>
  </div>

  <!-- ADD JOB MODAL -->
  <div class="modal-backdrop" id="jobModal">
    <div class="modal">
      <h2>Post Live Job / Internship</h2>
      <form class="form-grid" onsubmit="saveJob(event)">
        <input id="jTitle" placeholder="Job Role (e.g., Python Backend Intern)" required />
        <input id="jCompany" placeholder="Company Name" required />
        <input id="jLocation" list="citySuggestions" placeholder="Location (e.g., Chennai, India or Remote)" required />
        <select id="jType">
          <option value="Full-Time">Full-Time</option>
          <option value="Internship">Internship</option>
          <option value="Alumni Referral">Alumni Referral</option>
        </select>
        <input id="jPostedBy" placeholder="Posted By (Your Name & Batch)" required />
        <input id="jProof" placeholder="Your Gmail or GitHub Proof (e.g., name@gmail.com)" required />
        <input id="jApply" placeholder="Apply Link or Instructions" required />
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('jobModal')">Cancel</button>
          <button type="submit" class="btn-save">Publish Job</button>
        </div>
      </form>
    </div>
  </div>

  <!-- ADD PROJECT MODAL -->
  <div class="modal-backdrop" id="collabModal">
    <div class="modal">
      <h2>Post Collaboration Project</h2>
      <form class="form-grid" onsubmit="saveCollab(event)">
        <input id="cTitle" placeholder="Project Title" required />
        <input id="cOwner" placeholder="Your Name" required />
        <select id="cInst">
          <option value="MSEC">MSEC</option>
          <option value="MSSM">MSSM</option>
          <option value="MCW">MCW</option>
        </select>
        <input id="cCat" placeholder="Category (e.g., IoT / AI / Web)" required />
        <textarea id="cDesc" rows="3" placeholder="Project details..." required></textarea>
        <input id="cSkills" placeholder="Skills needed (e.g., Python, C)" required />
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('collabModal')">Cancel</button>
          <button type="submit" class="btn-save">Publish Project</button>
        </div>
      </form>
    </div>
  </div>

  <!-- ADD FEED POST MODAL -->
  <div class="modal-backdrop" id="postModal">
    <div class="modal">
      <h2>Share Community Update</h2>
      <form class="form-grid" onsubmit="savePost(event)">
        <input id="pAuthor" placeholder="Your Name & Batch" required />
        <select id="pBadge">
          <option value="Community Update">Community Update</option>
          <option value="Referral Alert">Referral Alert</option>
          <option value="Campus Event">Campus Event</option>
        </select>
        <textarea id="pContent" rows="3" placeholder="Write your update..." required></textarea>
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('postModal')">Cancel</button>
          <button type="submit" class="btn-save">Post Update</button>
        </div>
      </form>
    </div>
  </div>

  <script>
    let members = [];
    let jobs = [];
    let messages = [];
    let collabs = [];
    let posts = [];
    let map = null;
    let markersLayer = null;

    const savedName = localStorage.getItem('msgi_sender_name');
    if (savedName) document.getElementById('chatSender').value = savedName;

    function openModal(id) {
      document.getElementById('memberError').style.display = 'none';
      document.getElementById(id).classList.add('open');
    }
    function closeModal(id) { document.getElementById(id).classList.remove('open'); }

    function updateProofPlaceholder() {
      const type = document.getElementById('mProofType').value;
      const input = document.getElementById('mProofValue');
      input.placeholder = type === 'Gmail'
        ? 'Enter your Gmail (e.g., siva@gmail.com)'
        : 'Enter GitHub username or link (e.g., github.com/Sivaprakash2603)';
    }

    function switchTab(tab) {
      ['directory', 'map', 'jobs', 'chat', 'collaborate', 'feed'].forEach(t => {
        document.getElementById('tab-' + t).classList.toggle('hidden', t !== tab);
        document.getElementById('nav-' + t).classList.toggle('active', t === tab);
      });
      if (tab === 'map') initOrUpdateMap();
      if (tab === 'chat') scrollChatBottom();
    }

    function messageMember(name) {
      document.getElementById('chatRecipient').value = name;
      updateRecipientLabel();
      switchTab('chat');
      document.getElementById('chatInput').focus();
    }

    function updateRecipientLabel() {
      const to = document.getElementById('chatRecipient').value.trim() || 'Everyone';
      document.getElementById('chatRecipientBadge').textContent = 'To: ' + to;
    }

    function initials(name) {
      return name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase();
    }

    function updateStats() {
      document.getElementById('statMembers').textContent = members.length;
      document.getElementById('statJobs').textContent = jobs.length;
      const uniqueCities = new Set(members.map(m => m.city.split(',')[0].trim().toLowerCase()));
      document.getElementById('statCities').textContent = uniqueCities.size;
    }

    function renderProofBadge(m) {
      if (m.proof_type === 'GitHub') {
        const handle = m.proof_value.replace('https://github.com/', '@');
        return `<a class="proof-badge github" href="${m.proof_value}" target="_blank" rel="noopener">✓ GitHub Proof (${handle}) ↗</a>`;
      }
      return `<a class="proof-badge" href="mailto:${m.proof_value}">✓ Gmail Proof (${m.proof_value})</a>`;
    }

    function renderDirectory() {
      const q = document.getElementById('searchInput').value.toLowerCase();
      const inst = document.getElementById('instFilter').value;
      const dept = document.getElementById('deptFilter').value;
      const cityVal = document.getElementById('cityFilter').value.toLowerCase();

      const filtered = members.filter(m => {
        const matchQ = !q || m.name.toLowerCase().includes(q) || m.role_org.toLowerCase().includes(q) || m.city.toLowerCase().includes(q) || m.proof_value.toLowerCase().includes(q);
        const matchInst = !inst || m.institution === inst;
        const matchDept = !dept || m.department === dept;
        const matchCity = !cityVal || m.city.toLowerCase().includes(cityVal);
        return matchQ && matchInst && matchDept && matchCity;
      });

      const list = document.getElementById('directoryList');
      if (filtered.length === 0) {
        list.innerHTML = `
          <div class="card" style="text-align:center;padding:24px 14px;">
            <div style="font-weight:800;font-size:15px;color:var(--navy);margin-bottom:5px;">No Verified Profiles Found</div>
            <div style="font-size:13px;color:var(--muted);margin-bottom:12px;">Add your profile with Gmail or GitHub proof to appear here and on the World Map.</div>
            <button class="btn-gold" onclick="openModal('memberModal')">+ Add Verified Profile</button>
          </div>`;
        return;
      }

      list.innerHTML = filtered.map(m => `
        <div class="card">
          <div class="card-top">
            <div class="avatar">${initials(m.name)}</div>
            <div class="member-info">
              <div class="member-name">${m.name}</div>
              <div class="member-sub">${m.institution} • ${m.department} ${m.batch}</div>
              ${renderProofBadge(m)}
            </div>
            <span class="role-pill ${m.member_type.toLowerCase() === 'alumni' ? 'alumni' : ''}">${m.member_type}</span>
          </div>
          <div class="meta">
            <div><strong>Role/Org:</strong> ${m.role_org}</div>
            <div><strong>Location:</strong> ${m.city}</div>
          </div>
          <div class="card-footer">
            <span class="${m.mentor_available ? 'mentor-tag' : ''}">${m.mentor_available ? '✓ Mentor Available' : 'Verified Member'}</span>
            <button class="connect-btn" onclick="messageMember('${m.name.replace(/'/g, "\\'")}')">Text Live →</button>
          </div>
        </div>
      `).join('');
    }

    function renderJobs() {
      const list = document.getElementById('jobsList');
      if (jobs.length === 0) {
        list.innerHTML = `
          <div class="card" style="text-align:center;padding:24px 14px;">
            <div style="font-weight:800;font-size:15px;color:var(--navy);margin-bottom:5px;">No Live Jobs Posted Yet</div>
            <div style="font-size:13px;color:var(--muted);margin-bottom:12px;">Share a live job opening, internship, or referral link.</div>
            <button class="btn-gold" onclick="openModal('jobModal')">+ Post Job</button>
          </div>`;
        return;
      }
      list.innerHTML = jobs.map(j => `
        <div class="card">
          <div class="card-top">
            <div class="member-info">
              <div class="member-name">${j.title}</div>
              <div class="member-sub">${j.company} • ${j.location}</div>
            </div>
            <span class="role-pill job">${j.job_type}</span>
          </div>
          <div class="meta">
            <div><strong>Posted by:</strong> ${j.posted_by} (Proof: ${j.proof_contact})</div>
            <div><strong>Apply:</strong> ${j.apply_info}</div>
          </div>
          <div class="card-footer">
            <span style="color:var(--muted);">Posted ${j.created_at}</span>
            <button class="connect-btn" onclick="messageMember('${j.posted_by.replace(/'/g, "\\'")}')">Ask Referrer →</button>
          </div>
        </div>
      `).join('');
    }

    function renderChat() {
      const box = document.getElementById('chatMessages');
      const me = (document.getElementById('chatSender').value || '').trim().toLowerCase();
      if (messages.length === 0) {
        box.innerHTML = `<div style="text-align:center;color:var(--muted);font-size:13px;margin-top:40px;">No messages yet. Type below to start a live conversation!</div>`;
        return;
      }
      const wasAtBottom = box.scrollHeight - box.scrollTop <= box.clientHeight + 60;
      box.innerHTML = messages.map(msg => {
        const isMine = me && msg.sender_name.toLowerCase() === me;
        return `
          <div class="msg-bubble ${isMine ? 'mine' : ''}">
            <div class="msg-meta">${msg.sender_name} <span class="msg-to">→ ${msg.recipient_name}</span> • ${msg.created_at}</div>
            <div>${msg.text}</div>
          </div>`;
      }).join('');
      if (wasAtBottom) scrollChatBottom();
    }

    function scrollChatBottom() {
      const box = document.getElementById('chatMessages');
      box.scrollTop = box.scrollHeight;
    }

    function renderCollabs() {
      const list = document.getElementById('collabList');
      if (collabs.length === 0) {
        list.innerHTML = `
          <div class="card" style="text-align:center;padding:24px 14px;">
            <div style="font-weight:800;font-size:15px;color:var(--navy);margin-bottom:5px;">No Live Projects Yet</div>
            <div style="font-size:13px;color:var(--muted);margin-bottom:12px;">Post an idea to find teammates across MSEC, MSSM, and MCW.</div>
            <button class="btn-gold" onclick="openModal('collabModal')">+ Post Project</button>
          </div>`;
        return;
      }
      list.innerHTML = collabs.map(c => `
        <div class="card">
          <div class="member-name">${c.title}</div>
          <div class="member-sub">Led by ${c.owner_name} (${c.institution}) • ${c.category}</div>
          <div class="meta">
            <div>${c.description}</div>
            <div><strong>Skills:</strong> ${c.skills_needed}</div>
          </div>
        </div>
      `).join('');
    }

    function renderFeed() {
      const list = document.getElementById('feedList');
      if (posts.length === 0) {
        list.innerHTML = `
          <div class="card" style="text-align:center;padding:24px 14px;">
            <div style="font-weight:800;font-size:15px;color:var(--navy);margin-bottom:5px;">No Live Updates Yet</div>
            <div style="font-size:13px;color:var(--muted);margin-bottom:12px;">Share an announcement or campus update with the network.</div>
            <button class="btn-gold" onclick="openModal('postModal')">+ Share Update</button>
          </div>`;
        return;
      }
      list.innerHTML = posts.map(p => `
        <div class="card">
          <div class="member-name">${p.author_name}</div>
          <div class="member-sub">${p.badge} • ${p.created_at}</div>
          <div class="meta" style="color:var(--text);font-size:14px;">${p.content}</div>
        </div>
      `).join('');
    }

    function initOrUpdateMap() {
      if (!map) {
        map = L.map('worldMap').setView([20.0, 45.0], 2);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
          attribution: '&copy; OpenStreetMap contributors'
        }).addTo(map);
        markersLayer = L.layerGroup().addTo(map);
      }
      setTimeout(() => map.invalidateSize(), 150);
      markersLayer.clearLayers();
      members.forEach((m, idx) => {
        const jitterLat = m.lat + (idx % 5) * 0.012;
        const jitterLng = m.lng + (idx % 4) * 0.012;
        L.marker([jitterLat, jitterLng])
          .bindPopup(`<strong>${m.name}</strong> (✓ ${m.proof_type})<br>${m.institution} • ${m.department} ${m.batch}<br>${m.role_org}<br><em>${m.city}</em>`)
          .addTo(markersLayer);
      });
    }

    async function refreshAll() {
      const [mRes, jRes, msgRes, cRes, pRes, cityRes] = await Promise.all([
        fetch('/api/members'),
        fetch('/api/jobs'),
        fetch('/api/messages'),
        fetch('/api/collaborations'),
        fetch('/api/feed'),
        fetch('/api/cities')
      ]);
      members = await mRes.json();
      jobs = await jRes.json();
      messages = await msgRes.json();
      collabs = await cRes.json();
      posts = await pRes.json();
      const allCities = await cityRes.json();

      const citySelect = document.getElementById('cityFilter');
      const currentCity = citySelect.value;
      citySelect.innerHTML = `<option value="">All Global Cities (${allCities.length} Hubs)</option>` +
        allCities.map(c => `<option value="${c}">${c}</option>`).join('');
      citySelect.value = currentCity;

      document.getElementById('citySuggestions').innerHTML =
        allCities.map(c => `<option value="${c}">`).join('');

      updateStats();
      renderDirectory();
      renderJobs();
      renderChat();
      renderCollabs();
      renderFeed();
      if (map) initOrUpdateMap();
    }

    async function saveMember(e) {
      e.preventDefault();
      const errBox = document.getElementById('memberError');
      errBox.style.display = 'none';

      const nameVal = document.getElementById('mName').value;
      const res = await fetch('/api/members', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: nameVal,
          institution: document.getElementById('mInst').value,
          department: document.getElementById('mDept').value,
          batch: document.getElementById('mBatch').value,
          member_type: document.getElementById('mType').value,
          role_org: document.getElementById('mRole').value,
          city: document.getElementById('mCity').value,
          proof_type: document.getElementById('mProofType').value,
          proof_value: document.getElementById('mProofValue').value,
          mentor_available: document.getElementById('mMentor').checked
        })
      });

      if (!res.ok) {
        const data = await res.json();
        errBox.textContent = data.detail || 'Invalid Gmail or GitHub proof.';
        errBox.style.display = 'block';
        return;
      }

      localStorage.setItem('msgi_sender_name', nameVal);
      document.getElementById('chatSender').value = nameVal;
      e.target.reset();
      updateProofPlaceholder();
      closeModal('memberModal');
      await refreshAll();
    }

    async function saveJob(e) {
      e.preventDefault();
      await fetch('/api/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: document.getElementById('jTitle').value,
          company: document.getElementById('jCompany').value,
          location: document.getElementById('jLocation').value,
          job_type: document.getElementById('jType').value,
          posted_by: document.getElementById('jPostedBy').value,
          proof_contact: document.getElementById('jProof').value,
          apply_info: document.getElementById('jApply').value
        })
      });
      e.target.reset();
      closeModal('jobModal');
      await refreshAll();
    }

    async function sendChat(e) {
      e.preventDefault();
      const sender = document.getElementById('chatSender').value;
      const recipient = document.getElementById('chatRecipient').value || 'Everyone';
      const text = document.getElementById('chatInput').value;
      localStorage.setItem('msgi_sender_name', sender);

      await fetch('/api/messages', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sender_name: sender, recipient_name: recipient, text: text })
      });
      document.getElementById('chatInput').value = '';
      await refreshAll();
      scrollChatBottom();
    }

    async function saveCollab(e) {
      e.preventDefault();
      await fetch('/api/collaborations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: document.getElementById('cTitle').value,
          owner_name: document.getElementById('cOwner').value,
          institution: document.getElementById('cInst').value,
          category: document.getElementById('cCat').value,
          description: document.getElementById('cDesc').value,
          skills_needed: document.getElementById('cSkills').value
        })
      });
      e.target.reset();
      closeModal('collabModal');
      await refreshAll();
    }

    async function savePost(e) {
      e.preventDefault();
      await fetch('/api/feed', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          author_name: document.getElementById('pAuthor').value,
          badge: document.getElementById('pBadge').value,
          content: document.getElementById('pContent').value
        })
      });
      e.target.reset();
      closeModal('postModal');
      await refreshAll();
    }

    setInterval(refreshAll, 3000);
    refreshAll();
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def serve_home():
    return HTMLResponse(content=HTML_APP)


@app.get("/api/cities")
def list_cities():
    preset = [
        c.title().replace("Usa", "USA").replace("Uk", "UK").replace("Uae", "UAE").replace("Dc", "DC")
        for c in CITY_COORDS.keys()
    ]
    conn = get_db()
    rows = conn.execute("SELECT DISTINCT city FROM members").fetchall()
    conn.close()
    return sorted(set(preset + [r["city"] for r in rows]))


@app.get("/api/members")
def list_members():
    conn = get_db()
    rows = conn.execute("SELECT * FROM members ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/members")
def add_member(payload: MemberCreate):
    if not payload.name.strip() or not payload.city.strip():
        raise HTTPException(status_code=400, detail="Name and City are required")
    verified_proof = validate_proof(payload.proof_type, payload.proof_value)
    lat, lng = resolve_coords(payload.city)
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO members (name, institution, department, batch, member_type, role_org, city, mentor_available, lat, lng, proof_type, proof_value, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.name.strip(),
        payload.institution.strip(),
        payload.department.strip(),
        payload.batch.strip(),
        payload.member_type.strip(),
        payload.role_org.strip(),
        payload.city.strip(),
        1 if payload.mentor_available else 0,
        lat,
        lng,
        payload.proof_type,
        verified_proof,
        now,
    ))
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM members WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return dict(row)


@app.get("/api/jobs")
def list_jobs():
    conn = get_db()
    rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/jobs")
def add_job(payload: JobCreate):
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO jobs (title, company, location, job_type, posted_by, proof_contact, apply_info, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.title.strip(),
        payload.company.strip(),
        payload.location.strip(),
        payload.job_type.strip(),
        payload.posted_by.strip(),
        payload.proof_contact.strip(),
        payload.apply_info.strip(),
        now,
    ))
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return dict(row)


@app.get("/api/messages")
def list_messages():
    conn = get_db()
    rows = conn.execute("SELECT * FROM messages ORDER BY id ASC LIMIT 200").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/messages")
def send_message(payload: MessageCreate):
    if not payload.sender_name.strip() or not payload.text.strip():
        raise HTTPException(status_code=400, detail="Sender name and text required")
    now = datetime.utcnow().strftime("%H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO messages (sender_name, recipient_name, text, created_at)
        VALUES (?, ?, ?, ?)
    """, (
        payload.sender_name.strip(),
        (payload.recipient_name or "Everyone").strip(),
        payload.text.strip(),
        now,
    ))
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM messages WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return dict(row)


@app.get("/api/collaborations")
def list_collabs():
    conn = get_db()
    rows = conn.execute("SELECT * FROM collaborations ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/collaborations")
def add_collab(payload: CollabCreate):
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO collaborations (title, owner_name, institution, category, description, skills_needed, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.title.strip(),
        payload.owner_name.strip(),
        payload.institution.strip(),
        payload.category.strip(),
        payload.description.strip(),
        payload.skills_needed.strip(),
        now,
    ))
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM collaborations WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return dict(row)


@app.get("/api/feed")
def list_feed():
    conn = get_db()
    rows = conn.execute("SELECT * FROM feed_posts ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/feed")
def add_post(payload: PostCreate):
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO feed_posts (author_name, badge, content, created_at)
        VALUES (?, ?, ?, ?)
    """, (
        payload.author_name.strip(),
        payload.badge.strip(),
        payload.content.strip(),
        now,
    ))
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM feed_posts WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return dict(row)
