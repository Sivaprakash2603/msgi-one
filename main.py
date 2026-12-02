import os
import psycopg2
from psycopg2.extras import RealDictCursor
import urllib.request
import urllib.parse
import json
import re
import hashlib
import random
import time
from datetime import datetime
from typing import Optional, List
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="MSGI One Auth + Live Network Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATABASE_URL = os.environ.get("DATABASE_URL")
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "")
SENDER_NAME = os.environ.get("SENDER_NAME", "MSGI One")

# In-memory OTP stores: { email: {"otp": "123456", "expires_at": float} }
OTP_STORE = {}
RESET_OTP_STORE = {}
OTP_TTL_SECONDS = 60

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


def validate_six_char_password(pw: str) -> str:
    cleaned = pw.strip()
    if not re.match(r"^[A-Za-z0-9]{6}$", cleaned):
        raise HTTPException(
            status_code=400,
            detail="Password must be exactly 6 characters (a 6-digit number or a 6-letter word)."
        )
    return cleaned


def hash_password(pw: str) -> str:
    return hashlib.sha256(("msgi_salt_2026_" + pw.strip()).encode()).hexdigest()


def normalize_auth_id(auth_provider: str, auth_identifier: str) -> str:
    val = auth_identifier.strip()
    if auth_provider == "Gmail":
        if not re.match(r"^[a-zA-Z0-9._%+-]+@(gmail\.com|msec\.edu\.in)$", val, re.IGNORECASE):
            raise HTTPException(
                status_code=400,
                detail="Enter a valid @gmail.com or @msec.edu.in email address."
            )
        return val.lower()
    elif auth_provider == "GitHub":
        cleaned = val.replace("https://", "").replace("http://", "").replace("www.", "")
        if cleaned.lower().startswith("github.com/"):
            username = cleaned.split("/", 1)[1].strip("/")
        else:
            username = cleaned.lstrip("@").strip()
        if not re.match(r"^[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}$", username):
            raise HTTPException(
                status_code=400,
                detail="Enter a valid GitHub username or https://github.com/username link."
            )
        return f"https://github.com/{username}"
    elif auth_provider == "Apple ID":
        if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", val):
            raise HTTPException(
                status_code=400,
                detail="Enter a valid Apple ID email (e.g., name@icloud.com)."
            )
        return val.lower()
    else:
        raise HTTPException(status_code=400, detail="Choose Gmail, GitHub, or Apple ID.")


def send_gmail_otp_email(recipient_email: str, otp_code: str, purpose: str = "Verification") -> bool:
    if not BREVO_API_KEY or not SENDER_EMAIL:
        return False
    try:
        payload = json.dumps({
            "sender": {"name": SENDER_NAME, "email": SENDER_EMAIL},
            "to": [{"email": recipient_email}],
            "subject": f"MSGI One {purpose} OTP: {otp_code} (Valid for 60s)",
            "textContent": (
                f"Your MSGI One {purpose.lower()} code is: {otp_code}\n\n"
                f"Enter this 6-digit OTP in the app within 60 seconds."
            )
        }).encode("utf-8")

        req = urllib.request.Request(
            "https://api.brevo.com/v3/smtp/email",
            data=payload,
            headers={
                "accept": "application/json",
                "api-key": BREVO_API_KEY,
                "content-type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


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
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL environment variable is not set in Render.")
    url = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    return psycopg2.connect(url, cursor_factory=RealDictCursor)


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS members (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            institution TEXT NOT NULL,
            department TEXT NOT NULL,
            batch TEXT NOT NULL,
            member_type TEXT NOT NULL,
            role_org TEXT NOT NULL,
            city TEXT NOT NULL,
            mentor_available INTEGER DEFAULT 0,
            lat DOUBLE PRECISION NOT NULL,
            lng DOUBLE PRECISION NOT NULL,
            auth_provider TEXT NOT NULL,
            auth_identifier TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            photo_url TEXT DEFAULT '',
            bio TEXT DEFAULT '',
            skills TEXT DEFAULT '',
            social_link TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("ALTER TABLE members ADD COLUMN IF NOT EXISTS photo_url TEXT DEFAULT ''")
    cur.execute("ALTER TABLE members ADD COLUMN IF NOT EXISTS bio TEXT DEFAULT ''")
    cur.execute("ALTER TABLE members ADD COLUMN IF NOT EXISTS skills TEXT DEFAULT ''")
    cur.execute("ALTER TABLE members ADD COLUMN IF NOT EXISTS social_link TEXT DEFAULT ''")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS connections (
            id SERIAL PRIMARY KEY,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS private_messages (
            id SERIAL PRIMARY KEY,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            deleted_for INTEGER[] DEFAULT '{}',
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("ALTER TABLE private_messages ADD COLUMN IF NOT EXISTS deleted_for INTEGER[] DEFAULT '{}'")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS groups (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS group_members (
            id SERIAL PRIMARY KEY,
            group_id INTEGER NOT NULL,
            member_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'accepted',
            invited_by INTEGER,
            joined_at TEXT NOT NULL
        )
    """)
    cur.execute("ALTER TABLE group_members ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'accepted'")
    cur.execute("ALTER TABLE group_members ADD COLUMN IF NOT EXISTS invited_by INTEGER")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS group_messages (
            id SERIAL PRIMARY KEY,
            group_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            deleted_for INTEGER[] DEFAULT '{}',
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("ALTER TABLE group_messages ADD COLUMN IF NOT EXISTS deleted_for INTEGER[] DEFAULT '{}'")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id SERIAL PRIMARY KEY,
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
        CREATE TABLE IF NOT EXISTS collaborations (
            id SERIAL PRIMARY KEY,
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
            id SERIAL PRIMARY KEY,
            author_name TEXT NOT NULL,
            badge TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    cur.close()
    conn.close()


init_db()


class OtpRequestPayload(BaseModel):
    email: str


class ResetPasswordPayload(BaseModel):
    email: str
    otp: str
    new_password: str


class RegisterPayload(BaseModel):
    name: str
    institution: str
    department: str
    batch: str
    member_type: str
    role_org: str
    city: str
    mentor_available: bool = False
    auth_provider: str
    auth_identifier: str
    otp: Optional[str] = None
    password: str
    photo_url: Optional[str] = ""


class ProfileUpdatePayload(BaseModel):
    name: str
    institution: str
    department: str
    batch: str
    member_type: str
    role_org: str
    city: str
    mentor_available: bool = False
    photo_url: Optional[str] = ""
    bio: Optional[str] = ""
    skills: Optional[str] = ""
    social_link: Optional[str] = ""


class LoginPayload(BaseModel):
    auth_provider: str
    auth_identifier: str
    password: str


class ConnectRequestCreate(BaseModel):
    sender_id: int
    receiver_id: int


class ConnectAction(BaseModel):
    action: str


class PrivateMessageCreate(BaseModel):
    sender_id: int
    receiver_id: int
    text: str


class GroupCreate(BaseModel):
    name: str
    description: str
    created_by: int
    member_ids: List[int] = []


class GroupAddMember(BaseModel):
    member_id: int
    invited_by: Optional[int] = None


class GroupInviteAction(BaseModel):
    action: str


class GroupMessageCreate(BaseModel):
    group_id: int
    sender_id: int
    text: str


class JobCreate(BaseModel):
    title: str
    company: str
    location: str
    job_type: str
    posted_by: str
    proof_contact: str
    apply_info: str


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


def sanitize_member(row) -> dict:
    d = dict(row)
    d.pop("password_hash", None)
    d.pop("auth_identifier", None)
    d["photo_url"] = d.get("photo_url") or ""
    d["bio"] = d.get("bio") or ""
    d["skills"] = d.get("skills") or ""
    d["social_link"] = d.get("social_link") or ""
    return d


def are_connected(cur, user_a: int, user_b: int) -> bool:
    cur.execute("""
        SELECT id FROM connections
        WHERE status = 'accepted'
          AND ((sender_id = %s AND receiver_id = %s) OR (sender_id = %s AND receiver_id = %s))
    """, (user_a, user_b, user_b, user_a))
    return cur.fetchone() is not None


def is_group_member(cur, group_id: int, user_id: int) -> bool:
    cur.execute(
        "SELECT id FROM group_members WHERE group_id = %s AND member_id = %s AND status = 'accepted'",
        (group_id, user_id)
    )
    return cur.fetchone() is not None


HTML_APP = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>MSGI One — Sign In or Create Account</title>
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
    body { background: var(--bg); color: var(--text); }

    .auth-screen {
      min-height: 100vh;
      background: linear-gradient(160deg, #061021 0%, #0d2244 55%, #132f5e 100%);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 18px;
    }
    .auth-card {
      background: #fff;
      width: 100%;
      max-width: 440px;
      border-radius: 22px;
      padding: 24px 20px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.35);
    }
    .auth-header { text-align: center; margin-bottom: 18px; }
    .auth-logo {
      width: 68px; height: 68px; border-radius: 18px;
      background: linear-gradient(145deg, #0a1931 0%, #162e58 100%);
      border: 2.5px solid var(--gold);
      box-shadow: 0 10px 22px rgba(245, 166, 35, 0.28);
      display: inline-grid; place-items: center; margin-bottom: 10px;
      overflow: hidden;
    }
    .auth-header h1 { font-size: 22px; color: var(--navy); font-weight: 800; }
    .auth-header p { font-size: 13px; color: var(--muted); margin-top: 4px; }

    .auth-tabs {
      display: grid; grid-template-columns: 1fr 1fr;
      background: #eef2f8; border-radius: 12px; padding: 4px; margin-bottom: 16px;
    }
    .auth-tab {
      border: none; background: none; padding: 10px 6px;
      font-size: 12.5px; font-weight: 800; color: var(--muted);
      border-radius: 9px; cursor: pointer;
    }
    .auth-tab.active { background: #fff; color: var(--navy); box-shadow: 0 2px 8px rgba(0,0,0,0.08); }

    .provider-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 12px; }
    .provider-btn {
      border: 1.5px solid #cbd5e1; background: #fff; border-radius: 12px;
      padding: 10px 6px; font-size: 12px; font-weight: 800; color: var(--navy);
      cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 4px;
    }
    .provider-btn.selected { border-color: var(--navy); background: #fef3c7; }
    .provider-icon { font-size: 16px; }

    .form-grid { display: grid; gap: 10px; }
    input, select, textarea { width: 100%; padding: 11px 13px; border-radius: 11px; border: 1px solid #d8e0ec; font-size: 14px; background: #fff; color: var(--text); }
    input:focus, select:focus, textarea:focus { outline: none; border-color: var(--gold); }
    .btn-primary { width: 100%; padding: 13px; border-radius: 12px; border: none; background: var(--gold); color: var(--navy); font-weight: 800; font-size: 14px; cursor: pointer; margin-top: 4px; }
    .btn-otp-send { width: 100%; padding: 11px; border-radius: 11px; border: none; background: var(--navy); color: #fff; font-weight: 800; font-size: 13px; cursor: pointer; }
    .btn-otp-send:disabled { background: #94a3b8; cursor: not-allowed; }
    .error-msg { color: #dc2626; background: #fef2f2; border: 1px solid #fecaca; padding: 8px 10px; border-radius: 9px; font-size: 12px; font-weight: 700; display: none; }

    .forgot-link-row {
      display: flex;
      justify-content: flex-end;
      margin-top: -2px;
    }
    .forgot-link-btn {
      background: none;
      border: none;
      color: #1d4ed8;
      font-size: 12.5px;
      font-weight: 800;
      cursor: pointer;
      padding: 2px 4px;
      text-decoration: underline;
    }
    .back-link-btn {
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      color: var(--navy);
      font-size: 12.5px;
      font-weight: 800;
      padding: 9px;
      border-radius: 10px;
      cursor: pointer;
      text-align: center;
    }

    .otp-box {
      background: #fffbeb;
      border: 1.5px solid #fcd34d;
      border-radius: 12px;
      padding: 11px;
      display: grid;
      gap: 8px;
    }
    .otp-header-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 12px;
      font-weight: 800;
      color: var(--navy);
    }
    .otp-timer-pill {
      background: #dc2626;
      color: #fff;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 800;
    }
    .otp-timer-pill.expired { background: #64748b; }
    .otp-hint-banner {
      background: #ecfdf5;
      border: 1px solid #a7f3d0;
      color: #065f46;
      font-size: 12px;
      font-weight: 700;
      padding: 7px 9px;
      border-radius: 8px;
    }
    .pw-helper {
      font-size: 11px;
      color: var(--muted);
      margin-top: -5px;
      padding-left: 2px;
    }

    .app-shell { padding-bottom: 84px; }
    .hero { background: linear-gradient(165deg, #071326 0%, #0f254a 100%); color: #fff; padding: 16px 16px 22px; }
    .topbar { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 14px; }
    .brand { display: flex; align-items: center; gap: 10px; }
    .logo {
      width: 44px; height: 44px; border-radius: 12px;
      background: #0a1931; border: 2px solid var(--gold);
      display: grid; place-items: center; overflow: hidden;
    }
    .brand-title { font-weight: 800; font-size: 16px; line-height: 1.1; }
    .topbar-actions { display: flex; align-items: center; gap: 7px; }
    .btn-profile-top {
      display: inline-flex; align-items: center; gap: 6px;
      background: rgba(245, 166, 35, 0.18);
      color: #ffd166;
      border: 1px solid rgba(245, 166, 35, 0.45);
      border-radius: 10px;
      padding: 5px 10px 5px 6px;
      font-size: 11.5px;
      font-weight: 800;
      cursor: pointer;
    }
    .top-mini-avatar {
      width: 24px; height: 24px; border-radius: 50%;
      background: var(--gold); color: var(--navy);
      display: grid; place-items: center;
      font-size: 10px; font-weight: 900; overflow: hidden; flex-shrink: 0;
    }
    .top-mini-avatar img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .btn-logout { background: rgba(255,255,255,0.12); color: #fff; border: 1px solid rgba(255,255,255,0.22); border-radius: 10px; padding: 7px 11px; font-size: 11.5px; font-weight: 700; cursor: pointer; }
    .btn-gold { background: var(--gold); color: var(--navy); border: none; border-radius: 11px; padding: 9px 13px; font-weight: 700; font-size: 12px; cursor: pointer; }
    .btn-danger-sm { background: #dc2626; color: #fff; border: none; border-radius: 8px; padding: 5px 8px; font-size: 10.5px; font-weight: 700; cursor: pointer; }
    .btn-leave-sm { background: rgba(255,255,255,0.14); color: #fecaca; border: 1px solid rgba(254,202,202,0.4); border-radius: 8px; padding: 5px 8px; font-size: 10.5px; font-weight: 700; cursor: pointer; }

    .user-banner {
      background: rgba(255,255,255,0.08);
      border: 1px solid rgba(255,255,255,0.16);
      border-radius: 12px;
      padding: 10px 12px;
      margin-bottom: 14px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      font-size: 12px;
      cursor: pointer;
    }
    .banner-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .banner-avatar {
      width: 38px; height: 38px; border-radius: 10px;
      background: var(--gold); color: var(--navy);
      font-weight: 900; font-size: 13px;
      display: grid; place-items: center; overflow: hidden; flex-shrink: 0;
    }
    .banner-avatar img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .eyebrow { display: inline-block; background: rgba(245, 166, 35, 0.16); color: #ffd166; border: 1px solid rgba(245, 166, 35, 0.35); font-size: 10px; font-weight: 700; letter-spacing: 0.6px; padding: 4px 9px; border-radius: 999px; margin-bottom: 9px; }
    .hero h1 { font-size: 20px; line-height: 1.25; margin-bottom: 8px; }

    .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 12px; }
    .stat-box { background: rgba(255, 255, 255, 0.06); border: 1px solid rgba(255, 255, 255, 0.12); border-radius: 12px; padding: 11px 6px; text-align: center; }
    .stat-num { font-size: 20px; font-weight: 800; color: var(--gold); }
    .stat-num.green { color: #4ade80; }
    .stat-num.blue { color: #38bdf8; }
    .stat-label { font-size: 11px; color: #cbd5e1; margin-top: 3px; }

    .container { max-width: 960px; margin: 0 auto; padding: 14px; }
    .filter-card { background: #fff; border-radius: 14px; padding: 12px; box-shadow: 0 4px 14px rgba(10, 25, 49, 0.06); display: grid; gap: 9px; margin-bottom: 14px; }
    .filter-row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }
    .grid { display: grid; gap: 11px; }
    .card { background: #fff; border-radius: 14px; padding: 15px; box-shadow: 0 4px 12px rgba(10, 25, 49, 0.05); border: 1px solid #e6ecf5; }
    .card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
    .avatar {
      width: 48px; height: 48px; border-radius: 12px;
      background: var(--navy); color: #fff; font-weight: 800;
      display: grid; place-items: center; font-size: 15px;
      flex-shrink: 0; overflow: hidden; cursor: pointer;
      border: 1.5px solid #dbe4f0;
    }
    .avatar img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .member-info { flex: 1; min-width: 0; }
    .member-name { font-size: 15px; font-weight: 800; color: var(--navy); cursor: pointer; }
    .member-name:hover { text-decoration: underline; }
    .member-sub { font-size: 12px; font-weight: 700; color: var(--gold-dark); margin-top: 2px; }
    .role-pill { font-size: 11px; font-weight: 700; padding: 4px 9px; border-radius: 999px; background: #fef3c7; color: #92400e; }
    .role-pill.alumni { background: #e0f2fe; color: #075985; }
    .role-pill.job { background: #dcfce7; color: #166534; }
    .proof-badge { display: inline-flex; align-items: center; gap: 5px; background: #ecfdf5; color: #065f46; border: 1px solid #a7f3d0; font-size: 11px; font-weight: 700; padding: 4px 9px; border-radius: 8px; margin-top: 6px; }
    .proof-badge.github { background: #f1f5f9; color: #0f172a; border-color: #cbd5e1; }
    .proof-badge.apple { background: #1e293b; color: #fff; border-color: #0f172a; }
    .meta { margin-top: 10px; font-size: 13px; color: var(--muted); display: grid; gap: 4px; }
    .meta strong { color: var(--text); }
    .card-footer { margin-top: 11px; padding-top: 9px; border-top: 1px solid #eef2f8; display: flex; justify-content: space-between; align-items: center; font-size: 12px; gap: 8px; }
    .mentor-tag { color: var(--green); font-weight: 700; }

    .connect-btn { background: var(--navy); color: #fff; border: none; border-radius: 9px; padding: 7px 12px; font-size: 12px; font-weight: 700; cursor: pointer; }
    .connect-btn.pending { background: #e2e8f0; color: #475569; cursor: default; }
    .connect-btn.accepted { background: var(--green); color: #fff; }
    .btn-accept { background: var(--green); color: #fff; border: none; border-radius: 9px; padding: 7px 12px; font-size: 12px; font-weight: 700; cursor: pointer; }
    .btn-decline { background: #fee2e2; color: #b91c1c; border: none; border-radius: 9px; padding: 7px 11px; font-size: 12px; font-weight: 700; cursor: pointer; }

    .photo-picker-box {
      display: flex; align-items: center; gap: 12px;
      background: #f8fafc; border: 1.5px dashed #cbd5e1;
      border-radius: 13px; padding: 10px 12px;
    }
    .photo-preview-circle {
      width: 62px; height: 62px; border-radius: 50%;
      background: var(--navy); color: #fff;
      font-weight: 800; font-size: 18px;
      display: grid; place-items: center;
      overflow: hidden; flex-shrink: 0;
      border: 2.5px solid var(--gold);
    }
    .photo-preview-circle img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .photo-upload-controls { display: grid; gap: 5px; flex: 1; }
    .btn-upload-photo {
      display: inline-block; background: var(--navy); color: #fff;
      padding: 7px 11px; border-radius: 9px; font-size: 12px;
      font-weight: 700; cursor: pointer; text-align: center;
    }
    .btn-remove-photo {
      background: none; border: none; color: #dc2626;
      font-size: 11.5px; font-weight: 700; cursor: pointer; text-align: left;
    }
    .profile-hero-card {
      text-align: center; padding: 12px 6px 14px;
      border-bottom: 1px solid #eef2f8; margin-bottom: 12px;
    }
    .profile-big-avatar {
      width: 88px; height: 88px; border-radius: 50%;
      background: var(--navy); color: #fff;
      font-size: 28px; font-weight: 900;
      display: inline-grid; place-items: center;
      overflow: hidden; border: 3px solid var(--gold);
      box-shadow: 0 8px 20px rgba(10, 25, 49, 0.16);
      margin-bottom: 8px;
    }
    .profile-big-avatar img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .profile-detail-list { display: grid; gap: 8px; font-size: 13px; }
    .profile-detail-row {
      background: #f8fafc; border: 1px solid #e6ecf5;
      border-radius: 10px; padding: 9px 11px;
    }
    .profile-detail-label { font-size: 11px; font-weight: 800; color: var(--muted); text-transform: uppercase; letter-spacing: 0.4px; }
    .profile-detail-val { font-size: 13.5px; font-weight: 700; color: var(--navy); margin-top: 2px; word-break: break-word; }

    #worldMap { width: 100%; height: 430px; border-radius: 14px; border: 2px solid #dbe4f0; z-index: 1; }
    .banner { background: #fff; padding: 11px 13px; border-radius: 13px; margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; box-shadow: 0 2px 10px rgba(0,0,0,0.04); }

    .chat-mode-switch {
      display: grid; grid-template-columns: 1fr 1fr;
      background: #e2e8f0; border-radius: 12px; padding: 4px;
    }
    .chat-mode-btn {
      border: none; background: none; padding: 9px;
      font-size: 12.5px; font-weight: 800; color: var(--muted);
      border-radius: 9px; cursor: pointer;
    }
    .chat-mode-btn.active { background: #fff; color: var(--navy); box-shadow: 0 2px 6px rgba(0,0,0,0.08); }

    .chat-layout { display: grid; gap: 11px; }
    .chat-contacts { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 4px; align-items: center; }
    .contact-chip { background: #fff; border: 1px solid #cbd5e1; border-radius: 999px; padding: 7px 13px; font-size: 12px; font-weight: 700; color: var(--navy); cursor: pointer; white-space: nowrap; }
    .contact-chip.active { background: var(--navy); color: #fff; border-color: var(--navy); }
    .chat-box { background: #fff; border-radius: 14px; border: 1px solid #dbe4f0; overflow: hidden; display: flex; flex-direction: column; height: 410px; }
    .chat-header { background: var(--navy); color: #fff; padding: 11px 14px; font-size: 13px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .chat-messages { flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 9px; background: #f8fafc; }
    .msg-bubble { max-width: 82%; padding: 9px 12px; border-radius: 13px; font-size: 13px; line-height: 1.4; background: #fff; border: 1px solid #e2e8f0; align-self: flex-start; }
    .msg-bubble.mine { background: #fef3c7; border-color: #fcd34d; align-self: flex-end; }
    .msg-meta { font-size: 11px; font-weight: 700; color: var(--navy); margin-bottom: 3px; display: flex; justify-content: space-between; align-items: center; gap: 10px; }
    .msg-del-btn { background: none; border: none; color: #b91c1c; font-size: 12px; cursor: pointer; padding: 0 2px; }
    .chat-compose { padding: 10px; background: #fff; border-top: 1px solid #e2e8f0; display: flex; gap: 7px; }

    .member-pick-list { max-height: 180px; overflow-y: auto; border: 1px solid #d8e0ec; border-radius: 11px; padding: 8px; display: grid; gap: 7px; background: #f8fafc; }
    .member-pick-item { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; }
    .member-pick-item input { width: auto; }

    .bottom-nav { position: fixed; bottom: 0; left: 0; right: 0; background: #fff; border-top: 1px solid #e2e8f0; display: grid; grid-template-columns: repeat(6, 1fr); padding: 7px 2px; z-index: 999; }
    .nav-btn { position: relative; background: none; border: none; padding: 8px 2px; font-size: 10.5px; font-weight: 700; color: var(--muted); cursor: pointer; border-radius: 9px; }
    .nav-btn.active { color: var(--navy); background: #fef3c7; }
    .badge-dot { background: #dc2626; color: #fff; font-size: 9px; padding: 1px 5px; border-radius: 999px; margin-left: 2px; }

    .modal-backdrop { position: fixed; inset: 0; background: rgba(7, 19, 38, 0.72); display: none; place-items: center; padding: 16px; z-index: 2000; }
    .modal-backdrop.open { display: grid; }
    .modal { background: #fff; width: 100%; max-width: 440px; border-radius: 16px; padding: 18px; max-height: 90vh; overflow-y: auto; }
    .modal h2 { font-size: 17px; margin-bottom: 8px; color: var(--navy); }
    .checkbox-row { display: flex; align-items: center; gap: 8px; font-size: 13px; }
    .checkbox-row input { width: auto; }
    .modal-actions { display: flex; gap: 9px; margin-top: 13px; }
    .btn-cancel { flex: 1; padding: 10px; border-radius: 11px; border: 1px solid #cbd5e1; background: #fff; font-weight: 700; cursor: pointer; }
    .btn-save { flex: 2; padding: 10px; border-radius: 11px; border: none; background: var(--gold); color: var(--navy); font-weight: 800; cursor: pointer; }
    .del-choice-btn { width: 100%; padding: 12px; border-radius: 11px; border: 1px solid #e2e8f0; background: #f8fafc; color: var(--navy); font-weight: 800; font-size: 13.5px; cursor: pointer; text-align: center; }
    .del-choice-btn.everyone { background: #fef2f2; border-color: #fecaca; color: #dc2626; }

    .hidden { display: none !important; }
  </style>
</head>
<body>

  <div class="auth-screen" id="authScreen">
    <div class="auth-card">
      <div class="auth-header">
        <div class="auth-logo">
          <svg width="56" height="56" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M32 5L54 14V31C54 44.5 44.6 55.8 32 59C19.4 55.8 10 44.5 10 31V14L32 5Z" fill="#0F254A" stroke="#F5A623" stroke-width="2.5"/>
            <circle cx="32" cy="14" r="2.5" fill="#F5A623"/>
            <circle cx="17" cy="21" r="2" fill="#38BDF8"/>
            <circle cx="47" cy="21" r="2" fill="#38BDF8"/>
            <path d="M17 21L32 14L47 21" stroke="#38BDF8" stroke-width="1.2" stroke-opacity="0.7"/>
            <text x="32" y="40" text-anchor="middle" fill="#F5A623" font-family="Arial, sans-serif" font-weight="900" font-size="19" letter-spacing="-0.5">M1</text>
            <text x="32" y="50" text-anchor="middle" fill="#FFFFFF" font-family="Arial, sans-serif" font-weight="700" font-size="6.5" letter-spacing="1.4">MSGI ONE</text>
          </svg>
        </div>
        <h1>Welcome to MSGI One</h1>
        <p id="authSubtitle">Sign in or create your verified MSEC • MSSM • MCW • IIET account</p>
      </div>

      <div class="auth-tabs" id="authTabsBar">
        <button class="auth-tab active" id="tabBtnSignIn" onclick="switchAuthMode('signin')">I Already Have an Account</button>
        <button class="auth-tab" id="tabBtnRegister" onclick="switchAuthMode('register')">Create New Account</button>
      </div>

      <div class="provider-grid" id="providerGridBar">
        <button type="button" class="provider-btn selected" id="provGmail" onclick="selectProvider('Gmail')">
          <span class="provider-icon">✉️</span>
          <span>Gmail</span>
        </button>
        <button type="button" class="provider-btn" id="provGitHub" onclick="selectProvider('GitHub')">
          <span class="provider-icon">💻</span>
          <span>GitHub</span>
        </button>
        <button type="button" class="provider-btn" id="provApple" onclick="selectProvider('Apple ID')">
          <span class="provider-icon"></span>
          <span>Apple ID</span>
        </button>
      </div>

      <!-- SIGN IN VIEW -->
      <form class="form-grid" id="signInForm" onsubmit="handleLogin(event)">
        <input id="loginId" placeholder="Enter your Gmail (e.g., arjun.kumar@gmail.com)" required />
        <input id="loginPassword" type="password" maxlength="6" pattern="[A-Za-z0-9]{6}" placeholder="6-digit number or 6-letter word password" required />
        <div class="pw-helper">Password: 6-digit number (e.g., 482910) or 6-letter word (e.g., arjun1)</div>
        <div class="forgot-link-row" id="forgotLinkRow">
          <button type="button" class="forgot-link-btn" onclick="openForgotPasswordPage()">Forgot Password?</button>
        </div>
        <div class="error-msg" id="loginError"></div>
        <button type="submit" class="btn-primary">Sign In to MSGI One →</button>
      </form>

      <!-- FORGOT PASSWORD PAGE VIEW -->
      <form class="form-grid hidden" id="forgotPasswordForm" onsubmit="handleForgotPasswordReset(event)">
        <div style="background:#eff6ff;border:1px solid #bfdbfe;color:#1e3a8a;padding:10px 12px;border-radius:11px;font-size:12.5px;font-weight:700;">
          Reset Password via Gmail OTP
        </div>
        <input id="forgotEmailInput" type="email" placeholder="Enter your registered Gmail (e.g., arjun.kumar@gmail.com)" required oninput="resetForgotOtpState()" />
        <button type="button" id="sendForgotOtpBtn" class="btn-otp-send" onclick="requestForgotGmailOtp()">Send 6-Digit Reset OTP to Gmail →</button>

        <div id="forgotOtpVerifyBox" class="otp-box hidden">
          <div class="otp-header-row">
            <span>Enter 6-Digit Reset OTP</span>
            <span id="forgotOtpCountdownPill" class="otp-timer-pill">60s left</span>
          </div>
          <div id="forgotOtpDeliveryMsg" class="otp-hint-banner"></div>
          <input id="forgotOtpInput" maxlength="6" inputmode="numeric" pattern="[0-9]{6}" placeholder="Enter 6-digit OTP from Gmail within 60s" required />
          <input id="forgotNewPassword" type="password" maxlength="6" pattern="[A-Za-z0-9]{6}" placeholder="Create New Password (6 digits or 6-letter word)" required />
          <div class="pw-helper">New Password: any 6-digit number or 6-letter word</div>
        </div>

        <div class="error-msg" id="forgotError"></div>
        <button type="submit" id="resetSubmitBtn" class="btn-primary hidden">Verify OTP & Update Password →</button>
        <button type="button" class="back-link-btn" onclick="closeForgotPasswordPage()">← Back to Sign In</button>
      </form>

      <!-- REGISTER VIEW -->
      <form class="form-grid hidden" id="registerForm" onsubmit="handleRegister(event)">
        <div class="photo-picker-box">
          <div class="photo-preview-circle" id="regPhotoPreview">📷</div>
          <div class="photo-upload-controls">
            <label class="btn-upload-photo">
              + Upload Profile Photo (Optional)
              <input type="file" id="regPhotoFile" accept="image/*" class="hidden" onchange="handlePhotoFileSelect(event, 'reg')" />
            </label>
            <button type="button" id="regRemovePhotoBtn" class="btn-remove-photo hidden" onclick="clearSelectedPhoto('reg')">Remove photo</button>
          </div>
        </div>

        <input id="regId" placeholder="Enter your Gmail (e.g., arjun.kumar@gmail.com)" required oninput="resetOtpState()" />

        <div id="gmailOtpSection" class="form-grid" style="gap:8px;">
          <button type="button" id="sendOtpBtn" class="btn-otp-send" onclick="requestGmailOtp()">Send 6-Digit OTP to Gmail →</button>

          <div id="otpVerifyBox" class="otp-box hidden">
            <div class="otp-header-row">
              <span>Enter 6-Digit Gmail OTP</span>
              <span id="otpCountdownPill" class="otp-timer-pill">60s left</span>
            </div>
            <div id="otpDeliveryMsg" class="otp-hint-banner"></div>
            <input id="regOtpInput" maxlength="6" inputmode="numeric" pattern="[0-9]{6}" placeholder="Enter 6-digit OTP from Gmail within 60s" />
          </div>
        </div>

        <input id="regPassword" type="password" maxlength="6" pattern="[A-Za-z0-9]{6}" placeholder="Create Password (6 digits or 6-letter word)" required />
        <div class="pw-helper">Choose any 6-digit number (e.g., 920415) or 6-letter word (e.g., msec30)</div>

        <input id="regName" placeholder="Full Name (e.g., Arjun Kumar)" required />
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <select id="regInst" onchange="updateRegDepartments()">
            <option value="MSEC">MSEC</option>
            <option value="MSSM">MSSM</option>
            <option value="MCW">MCW</option>
            <option value="IIET">IIET</option>
          </select>
          <select id="regDept"></select>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <input id="regBatch" placeholder="Batch / Graduation Year (e.g., '30 or 2024)" required />
          <select id="regType">
            <option value="Student">Student</option>
            <option value="Alumni">Alumni</option>
          </select>
        </div>
        <input id="regRole" placeholder="Current Job / Role & Company (e.g., B.Tech IT or Software Engineer at Zoho)" required />
        <input id="regCity" list="citySuggestions" placeholder="Select or type City (105 Global Hubs)" required />
        <datalist id="citySuggestions"></datalist>
        <label class="checkbox-row">
          <input type="checkbox" id="regMentor" /> Available for Mentorship / Referrals
        </label>
        <div class="error-msg" id="registerError"></div>
        <button type="submit" class="btn-primary">Verify & Create Account →</button>
      </form>
    </div>
  </div>

  <div class="app-shell hidden" id="appShell">
    <header class="hero">
      <div class="topbar">
        <div class="brand">
          <div class="logo">
            <svg width="36" height="36" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M32 5L54 14V31C54 44.5 44.6 55.8 32 59C19.4 55.8 10 44.5 10 31V14L32 5Z" fill="#0F254A" stroke="#F5A623" stroke-width="3"/>
              <circle cx="32" cy="14" r="3" fill="#38BDF8"/>
              <text x="32" y="42" text-anchor="middle" fill="#F5A623" font-family="Arial, sans-serif" font-weight="900" font-size="22">M1</text>
            </svg>
          </div>
          <div>
            <div class="brand-title">MSGI One</div>
            <div style="font-size:10px;color:#86efac;">● Cloud Synced Session</div>
          </div>
        </div>
        <div class="topbar-actions">
          <button class="btn-profile-top" onclick="openMyProfileModal()" title="View & Edit Your Profile">
            <span class="top-mini-avatar" id="topProfileAvatar">👤</span>
            <span>Profile</span>
          </button>
          <button class="btn-logout" onclick="logoutUser()">Logout ↪</button>
        </div>
      </div>

      <div class="user-banner" onclick="openMyProfileModal()">
        <div class="banner-left">
          <div class="banner-avatar" id="bannerUserAvatar">M1</div>
          <div style="min-width:0;">
            <strong id="loggedUserName">Member</strong>
            <div id="loggedUserSub" style="font-size:11px;color:#cbd5e1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">Verified Account</div>
          </div>
        </div>
        <span style="background:rgba(245,166,35,0.2);color:#ffd166;padding:4px 9px;border-radius:8px;font-weight:700;flex-shrink:0;" id="loggedUserBadge">✓ Verified</span>
      </div>

      <div class="eyebrow">MSEC • MSSM • MCW • IIET UNIFIED NETWORK</div>
      <h1>Connect, Accept & Chat 1-to-1 or in Groups.</h1>

      <div class="stats">
        <div class="stat-box">
          <div class="stat-num" id="statMembers">0</div>
          <div class="stat-label">Verified MSGIans</div>
        </div>
        <div class="stat-box">
          <div class="stat-num green" id="statConnected">0</div>
          <div class="stat-label">My Connections</div>
        </div>
        <div class="stat-box">
          <div class="stat-num blue" id="statCities">0</div>
          <div class="stat-label">Global Hubs</div>
        </div>
      </div>
    </header>

    <main class="container">
      <section id="tab-directory">
        <div class="filter-card">
          <input type="text" id="searchInput" placeholder="Search name, role, company, year, or city..." oninput="renderDirectory()" />
          <select id="instFilter" onchange="onInstFilterChange()">
            <option value="">All Institutions (MSEC, MSSM, MCW, IIET)</option>
            <option value="MSEC">MSEC (Engineering)</option>
            <option value="MSSM">MSSM (Management)</option>
            <option value="MCW">MCW (Arts & Science)</option>
            <option value="IIET">IIET (Engineering & Technology)</option>
          </select>
          <div class="filter-row-2">
            <select id="deptFilter" onchange="renderDirectory()"></select>
            <select id="batchFilter" onchange="renderDirectory()">
              <option value="">All Batch / Years</option>
            </select>
          </div>
          <select id="cityFilter" onchange="renderDirectory()">
            <option value="">All Global Cities (105 Hubs)</option>
          </select>
        </div>
        <div class="grid" id="directoryList"></div>
      </section>

      <section id="tab-requests" class="hidden">
        <div class="banner">
          <span><strong>Connection & Group Requests</strong></span>
          <button class="btn-gold" onclick="refreshAll()">↻ Refresh</button>
        </div>
        <div class="grid" id="requestsList"></div>
      </section>

      <section id="tab-chat" class="hidden">
        <div class="chat-layout">
          <div class="chat-mode-switch">
            <button class="chat-mode-btn active" id="mode1to1Btn" onclick="switchChatMode('1to1')">1-to-1 Chat</button>
            <button class="chat-mode-btn" id="modeGroupBtn" onclick="switchChatMode('group')">Groups</button>
          </div>

          <div id="panel-1to1" class="chat-layout">
            <div class="banner" style="margin-bottom:0;">
              <span><strong>1-to-1 Chat</strong> (Unlocked after Accept)</span>
            </div>
            <div class="chat-contacts" id="chatContacts"></div>
            <div class="chat-box">
              <div class="chat-header">
                <span id="privateChatTitle">Select an accepted connection above</span>
                <button type="button" id="clearPrivateChatBtn" class="btn-danger-sm hidden" onclick="openClearDialog('private')">🗑️ Clear Chat</button>
              </div>
              <div class="chat-messages" id="chatMessages"></div>
              <form class="chat-compose" onsubmit="sendPrivateMessage(event)">
                <input id="chatInput" placeholder="Write a 1-to-1 message..." required disabled />
                <button type="submit" id="chatSendBtn" class="btn-gold" style="padding:0 16px;" disabled>Send</button>
              </form>
            </div>
          </div>

          <div id="panel-group" class="chat-layout hidden">
            <div class="banner" style="margin-bottom:0;">
              <span><strong>MSGI Groups</strong></span>
              <button class="btn-gold" onclick="openCreateGroupModal()">+ New Group</button>
            </div>
            <div class="chat-contacts" id="groupChips"></div>
            <div class="chat-box">
              <div class="chat-header">
                <div style="min-width:0;flex:1;">
                  <div id="groupChatTitle" style="font-weight:800;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">Select or create a group</div>
                  <div id="groupChatSubtitle" style="font-size:11px;color:#cbd5e1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"></div>
                </div>
                <div style="display:flex;gap:5px;align-items:center;flex-shrink:0;">
                  <button type="button" id="addGroupMemberBtn" class="btn-gold hidden" style="padding:5px 8px;font-size:10.5px;" onclick="openAddMemberModal()">+ Add</button>
                  <button type="button" id="clearGroupChatBtn" class="btn-danger-sm hidden" onclick="openClearDialog('group')">🗑️ Clear</button>
                  <button type="button" id="leaveGroupBtn" class="btn-leave-sm hidden" onclick="leaveActiveGroup()">Leave</button>
                </div>
              </div>
              <div class="chat-messages" id="groupMessages"></div>
              <form class="chat-compose" onsubmit="sendGroupMessage(event)">
                <input id="groupInput" placeholder="Write a group message..." required disabled />
                <button type="submit" id="groupSendBtn" class="btn-gold" style="padding:0 16px;" disabled>Send</button>
              </form>
            </div>
          </div>
        </div>
      </section>

      <section id="tab-map" class="hidden">
        <div class="banner">
          <span><strong>Real-Time World Map</strong> — Verified member pins</span>
          <button class="btn-gold" onclick="refreshAll()">↻ Sync Map</button>
        </div>
        <div id="worldMap"></div>
      </section>

      <section id="tab-jobs" class="hidden">
        <div class="banner">
          <span><strong>Live Jobs & Referrals</strong></span>
          <button class="btn-gold" onclick="openModal('jobModal')">+ Post Job</button>
        </div>
        <div class="grid" id="jobsList"></div>
      </section>

      <section id="tab-build" class="hidden">
        <div class="banner">
          <span><strong>Build Projects & Campus Feed</strong></span>
          <div style="display:flex;gap:6px;">
            <button class="btn-gold" onclick="openModal('collabModal')">+ Project</button>
            <button class="btn-gold" onclick="openModal('postModal')">+ Update</button>
          </div>
        </div>
        <div class="grid" id="buildFeedList"></div>
      </section>
    </main>

    <nav class="bottom-nav">
      <button class="nav-btn active" id="nav-directory" onclick="switchTab('directory')">Directory</button>
      <button class="nav-btn" id="nav-requests" onclick="switchTab('requests')">Requests<span class="badge-dot hidden" id="reqBadge">0</span></button>
      <button class="nav-btn" id="nav-chat" onclick="switchTab('chat')">Chats</button>
      <button class="nav-btn" id="nav-map" onclick="switchTab('map')">Map</button>
      <button class="nav-btn" id="nav-jobs" onclick="switchTab('jobs')">Jobs</button>
      <button class="nav-btn" id="nav-build" onclick="switchTab('build')">Build</button>
    </nav>
  </div>

  <!-- MY PROFILE VIEW & EDIT MODAL -->
  <div class="modal-backdrop" id="myProfileModal">
    <div class="modal">
      <h2>My MSGI One Profile</h2>
      <form class="form-grid" onsubmit="saveMyProfile(event)">
        <div class="photo-picker-box">
          <div class="photo-preview-circle" id="editPhotoPreview">M1</div>
          <div class="photo-upload-controls">
            <label class="btn-upload-photo">
              📷 Change / Add Profile Photo
              <input type="file" id="editPhotoFile" accept="image/*" class="hidden" onchange="handlePhotoFileSelect(event, 'edit')" />
            </label>
            <button type="button" id="editRemovePhotoBtn" class="btn-remove-photo hidden" onclick="clearSelectedPhoto('edit')">Remove photo</button>
          </div>
        </div>

        <input id="profName" placeholder="Full Name" required />

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <select id="profInst" onchange="updateProfileDepartments()">
            <option value="MSEC">MSEC</option>
            <option value="MSSM">MSSM</option>
            <option value="MCW">MCW</option>
            <option value="IIET">IIET</option>
          </select>
          <select id="profDept"></select>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <input id="profBatch" placeholder="Batch / Graduation Year (e.g., '30 or 2024)" required />
          <select id="profType">
            <option value="Student">Student</option>
            <option value="Alumni">Alumni</option>
          </select>
        </div>

        <input id="profRole" placeholder="Current Job / Role & Company (e.g., Software Engineer at Zoho)" required />
        <input id="profCity" list="citySuggestions" placeholder="Current City (e.g., Chennai, India)" required />
        <input id="profSkills" placeholder="Skills & Expertise (e.g., Python, C, Embedded Systems, React)" />
        <textarea id="profBio" rows="2" placeholder="About me (what you studied at MSGI, achievements, projects, or career journey)"></textarea>
        <input id="profSocial" placeholder="LinkedIn / GitHub / Portfolio URL (optional)" />

        <label class="checkbox-row">
          <input type="checkbox" id="profMentor" /> Available for Mentorship / Referrals
        </label>

        <div class="error-msg" id="profError"></div>
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('myProfileModal')">Close</button>
          <button type="submit" class="btn-save">Save Profile ✓</button>
        </div>
      </form>
    </div>
  </div>

  <!-- MEMBER FULL PROFILE MODAL -->
  <div class="modal-backdrop" id="memberDetailModal">
    <div class="modal">
      <div id="memberDetailContent"></div>
      <div class="modal-actions" id="memberDetailActions"></div>
    </div>
  </div>

  <!-- Delete Message / Clear Chat Dialog -->
  <div class="modal-backdrop" id="deleteDialogModal">
    <div class="modal" style="max-width:360px;">
      <h2 id="deleteDialogTitle">Delete Message?</h2>
      <p id="deleteDialogDesc" style="font-size:12.5px;color:var(--muted);margin-bottom:13px;">Choose how you want to delete this message:</p>
      <div class="form-grid">
        <button type="button" class="del-choice-btn" onclick="executeDeleteChoice('me')">Delete for Me</button>
        <button type="button" id="delEveryoneBtn" class="del-choice-btn everyone" onclick="executeDeleteChoice('everyone')">Delete for Everyone</button>
        <button type="button" class="btn-cancel" style="width:100%;" onclick="closeModal('deleteDialogModal')">Cancel</button>
      </div>
    </div>
  </div>

  <div class="modal-backdrop" id="createGroupModal">
    <div class="modal">
      <h2>Create New Group</h2>
      <form class="form-grid" onsubmit="createGroup(event)">
        <input id="gName" placeholder="Group Name (e.g., MSEC IT '30 or Project Team)" required />
        <input id="gDesc" placeholder="Group Topic / Purpose (optional)" />
        <div style="font-size:12px;font-weight:700;color:var(--navy);">Invite Members (They will receive Accept / Reject):</div>
        <div class="member-pick-list" id="groupMemberChecklist"></div>
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('createGroupModal')">Cancel</button>
          <button type="submit" class="btn-save">Create & Send Invites</button>
        </div>
      </form>
    </div>
  </div>

  <div class="modal-backdrop" id="addMemberModal">
    <div class="modal">
      <h2>Invite Member to Group</h2>
      <form class="form-grid" onsubmit="addMemberToActiveGroup(event)">
        <select id="addMemberSelect" required></select>
        <div style="font-size:11.5px;color:var(--muted);">The selected member will receive a group invitation with Accept / Reject options in their Requests tab.</div>
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('addMemberModal')">Cancel</button>
          <button type="submit" class="btn-save">Send Group Invite</button>
        </div>
      </form>
    </div>
  </div>

  <div class="modal-backdrop" id="jobModal">
    <div class="modal">
      <h2>Post Live Job / Internship</h2>
      <form class="form-grid" onsubmit="saveJob(event)">
        <input id="jTitle" placeholder="Job Role (e.g., Python Backend Intern)" required />
        <input id="jCompany" placeholder="Company Name" required />
        <input id="jLocation" list="citySuggestions" placeholder="Location (e.g., Chennai, India)" required />
        <select id="jType">
          <option value="Full-Time">Full-Time</option>
          <option value="Internship">Internship</option>
          <option value="Alumni Referral">Alumni Referral</option>
        </select>
        <input id="jApply" placeholder="Apply Link or Instructions" required />
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('jobModal')">Cancel</button>
          <button type="submit" class="btn-save">Publish Job</button>
        </div>
      </form>
    </div>
  </div>

  <div class="modal-backdrop" id="collabModal">
    <div class="modal">
      <h2>Post Collaboration Project</h2>
      <form class="form-grid" onsubmit="saveCollab(event)">
        <input id="cTitle" placeholder="Project Title" required />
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

  <div class="modal-backdrop" id="postModal">
    <div class="modal">
      <h2>Share Community Update</h2>
      <form class="form-grid" onsubmit="savePost(event)">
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
    const INST_DEPARTMENTS = {
      MSEC: [
        { value: 'IT', label: 'Information Technology (IT)' },
        { value: 'CSE', label: 'Computer Science (CSE)' },
        { value: 'ECE', label: 'Electronics (ECE)' },
        { value: 'EEE', label: 'Electrical (EEE)' },
        { value: 'MECH', label: 'Mechanical (MECH)' },
        { value: 'CIVIL', label: 'Civil Engineering (CIVIL)' },
        { value: 'AIDS', label: 'AI & Data Science (AI&DS)' }
      ],
      IIET: [
        { value: 'IT', label: 'Information Technology (IT)' },
        { value: 'CSE', label: 'Computer Science (CSE)' },
        { value: 'ECE', label: 'Electronics (ECE)' },
        { value: 'EEE', label: 'Electrical (EEE)' },
        { value: 'MECH', label: 'Mechanical (MECH)' },
        { value: 'CIVIL', label: 'Civil Engineering (CIVIL)' },
        { value: 'AIDS', label: 'AI & Data Science (AI&DS)' }
      ],
      MCW: [
        { value: 'CS', label: 'B.Sc. Computer Science (CS)' },
        { value: 'BCA', label: 'Computer Applications (BCA)' },
        { value: 'BCOM', label: 'Commerce (B.Com)' },
        { value: 'BBA', label: 'Business Administration (BBA)' },
        { value: 'ENGLISH', label: 'B.A. English Literature' },
        { value: 'MATHS', label: 'B.Sc. Mathematics' },
        { value: 'PHYSICS', label: 'B.Sc. Physics' },
        { value: 'CHEMISTRY', label: 'B.Sc. Chemistry' },
        { value: 'BIO', label: 'B.Sc. Biochemistry / Microbiology' },
        { value: 'VISCOM', label: 'B.Sc. Visual Communication' }
      ],
      MSSM: [
        { value: 'MBA', label: 'MBA (General Management)' },
        { value: 'MBA-FIN', label: 'MBA (Finance)' },
        { value: 'MBA-MKT', label: 'MBA (Marketing)' },
        { value: 'MBA-HR', label: 'MBA (Human Resources)' },
        { value: 'MBA-BA', label: 'MBA (Business Analytics)' }
      ]
    };

    function getAllUniqueDepartments() {
      const seen = new Set();
      const all = [];
      Object.values(INST_DEPARTMENTS).forEach(list => {
        list.forEach(d => {
          if (!seen.has(d.value)) {
            seen.add(d.value);
            all.push(d);
          }
        });
      });
      return all;
    }

    function getDepartmentLabel(inst, deptCode) {
      const list = INST_DEPARTMENTS[inst] || getAllUniqueDepartments();
      const found = list.find(d => d.value === deptCode);
      return found ? found.label : deptCode;
    }

    function updateRegDepartments() {
      const inst = document.getElementById('regInst').value;
      const depts = INST_DEPARTMENTS[inst] || getAllUniqueDepartments();
      const sel = document.getElementById('regDept');
      sel.innerHTML = depts.map(d => `<option value="${d.value}">${d.label}</option>`).join('');
    }

    function updateProfileDepartments(selectedDept = '') {
      const inst = document.getElementById('profInst').value;
      const depts = INST_DEPARTMENTS[inst] || getAllUniqueDepartments();
      const sel = document.getElementById('profDept');
      sel.innerHTML = depts.map(d => `<option value="${d.value}">${d.label}</option>`).join('');
      if (selectedDept && depts.some(d => d.value === selectedDept)) {
        sel.value = selectedDept;
      }
    }

    function updateFilterDepartments() {
      const inst = document.getElementById('instFilter').value;
      const sel = document.getElementById('deptFilter');
      const prev = sel.value;
      const depts = inst ? (INST_DEPARTMENTS[inst] || []) : getAllUniqueDepartments();
      const topLabel = inst ? `All ${inst} Departments` : 'All Departments';
      sel.innerHTML = `<option value="">${topLabel}</option>` +
        depts.map(d => `<option value="${d.value}">${d.label}</option>`).join('');
      if (depts.some(d => d.value === prev)) {
        sel.value = prev;
      } else {
        sel.value = '';
      }
    }

    function normalizeBatchCode(raw) {
      const cleaned = (raw || '').replace(/[^0-9]/g, '');
      if (!cleaned) return (raw || '').trim().toUpperCase();
      return cleaned.length >= 2 ? cleaned.slice(-2) : cleaned;
    }

    function formatYearDisplay(raw) {
      const code = normalizeBatchCode(raw);
      if (/^\d{2}$/.test(code)) return `20${code} (Batch '${code})`;
      return raw || '';
    }

    function updateFilterBatches() {
      const sel = document.getElementById('batchFilter');
      const currentVal = sel.value;
      const mapByCode = new Map();

      members.forEach(m => {
        const code = normalizeBatchCode(m.batch);
        if (code && !mapByCode.has(code)) {
          const label = /^\d{2}$/.test(code) ? `Batch '${code} (20${code})` : `Batch ${m.batch}`;
          mapByCode.set(code, label);
        }
      });

      const entries = Array.from(mapByCode.entries()).sort((a, b) => b[0].localeCompare(a[0]));
      const newKey = JSON.stringify(entries);
      if (newKey === lastBatchesKey) return;
      lastBatchesKey = newKey;

      sel.innerHTML = `<option value="">All Batch / Years</option>` +
        entries.map(([code, label]) => `<option value="${code}">${label}</option>`).join('');
      if (mapByCode.has(currentVal)) {
        sel.value = currentVal;
      } else {
        sel.value = '';
      }
    }

    function onInstFilterChange() {
      updateFilterDepartments();
      renderDirectory();
    }

    let selectedProvider = 'Gmail';
    let currentUser = null;
    let members = [];
    let connections = [];
    let privateMessages = [];
    let myGroups = [];
    let groupInvites = [];
    let groupMessages = [];
    let jobs = [];
    let collabs = [];
    let posts = [];
    let activePeerId = 0;
    let activeGroupId = 0;
    let chatMode = '1to1';
    let map = null;
    let markersLayer = null;
    let deleteTarget = null;
    let lastCitiesKey = '';
    let lastBatchesKey = '';
    let regPhotoDataUrl = '';
    let editPhotoDataUrl = '';

    // 60-Second OTP Countdown state
    let otpTimerInterval = null;
    let otpSecondsLeft = 0;
    let forgotOtpTimerInterval = null;
    let forgotOtpSecondsLeft = 0;

    function compressImageToDataUrl(file, maxSize = 260) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = ev => {
          const img = new Image();
          img.onload = () => {
            const canvas = document.createElement('canvas');
            let w = img.width;
            let h = img.height;
            if (w > h) {
              if (w > maxSize) { h = Math.round(h * maxSize / w); w = maxSize; }
            } else {
              if (h > maxSize) { w = Math.round(w * maxSize / h); h = maxSize; }
            }
            canvas.width = w;
            canvas.height = h;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0, w, h);
            resolve(canvas.toDataURL('image/jpeg', 0.82));
          };
          img.onerror = reject;
          img.src = ev.target.result;
        };
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
    }

    async function handlePhotoFileSelect(event, target) {
      const file = event.target.files[0];
      if (!file) return;
      try {
        const compressed = await compressImageToDataUrl(file, 260);
        if (target === 'reg') {
          regPhotoDataUrl = compressed;
          document.getElementById('regPhotoPreview').innerHTML = `<img src="${compressed}" alt="Preview" />`;
          document.getElementById('regRemovePhotoBtn').classList.remove('hidden');
        } else {
          editPhotoDataUrl = compressed;
          document.getElementById('editPhotoPreview').innerHTML = `<img src="${compressed}" alt="Preview" />`;
          document.getElementById('editRemovePhotoBtn').classList.remove('hidden');
        }
      } catch (e) {
        alert('Could not load selected image. Please try another photo.');
      }
    }

    function clearSelectedPhoto(target) {
      if (target === 'reg') {
        regPhotoDataUrl = '';
        document.getElementById('regPhotoFile').value = '';
        document.getElementById('regPhotoPreview').innerHTML = '📷';
        document.getElementById('regRemovePhotoBtn').classList.add('hidden');
      } else {
        editPhotoDataUrl = '';
        document.getElementById('editPhotoFile').value = '';
        document.getElementById('editPhotoPreview').textContent = currentUser ? initials(currentUser.name) : 'M1';
        document.getElementById('editRemovePhotoBtn').classList.add('hidden');
      }
    }

    function renderAvatarInner(member) {
      if (member && member.photo_url) {
        return `<img src="${member.photo_url}" alt="${member.name}" />`;
      }
      return member ? initials(member.name) : 'M1';
    }

    function openMyProfileModal() {
      if (!currentUser) return;
      document.getElementById('profError').style.display = 'none';
      document.getElementById('profName').value = currentUser.name || '';
      document.getElementById('profInst').value = currentUser.institution || 'MSEC';
      updateProfileDepartments(currentUser.department || '');
      document.getElementById('profBatch').value = currentUser.batch || '';
      document.getElementById('profType').value = currentUser.member_type || 'Student';
      document.getElementById('profRole').value = currentUser.role_org || '';
      document.getElementById('profCity').value = currentUser.city || '';
      document.getElementById('profSkills').value = currentUser.skills || '';
      document.getElementById('profBio').value = currentUser.bio || '';
      document.getElementById('profSocial').value = currentUser.social_link || '';
      document.getElementById('profMentor').checked = Boolean(currentUser.mentor_available);

      editPhotoDataUrl = currentUser.photo_url || '';
      const preview = document.getElementById('editPhotoPreview');
      if (editPhotoDataUrl) {
        preview.innerHTML = `<img src="${editPhotoDataUrl}" alt="${currentUser.name}" />`;
        document.getElementById('editRemovePhotoBtn').classList.remove('hidden');
      } else {
        preview.textContent = initials(currentUser.name);
        document.getElementById('editRemovePhotoBtn').classList.add('hidden');
      }
      openModal('myProfileModal');
    }

    async function saveMyProfile(e) {
      e.preventDefault();
      if (!currentUser) return;
      const err = document.getElementById('profError');
      err.style.display = 'none';

      const res = await fetch(`/api/members/${currentUser.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: document.getElementById('profName').value,
          institution: document.getElementById('profInst').value,
          department: document.getElementById('profDept').value,
          batch: document.getElementById('profBatch').value,
          member_type: document.getElementById('profType').value,
          role_org: document.getElementById('profRole').value,
          city: document.getElementById('profCity').value,
          mentor_available: document.getElementById('profMentor').checked,
          photo_url: editPhotoDataUrl,
          bio: document.getElementById('profBio').value,
          skills: document.getElementById('profSkills').value,
          social_link: document.getElementById('profSocial').value
        })
      });

      const data = await res.json();
      if (!res.ok) {
        err.textContent = data.detail || 'Could not update profile.';
        err.style.display = 'block';
        return;
      }

      currentUser = data;
      localStorage.setItem('msgi_logged_user', JSON.stringify(currentUser));
      updateLoggedUserHeader();
      closeModal('myProfileModal');
      await refreshAll();
    }

    function openMemberProfile(memberId) {
      const m = members.find(item => item.id === memberId);
      if (!m) return;
      if (currentUser && m.id === currentUser.id) {
        openMyProfileModal();
        return;
      }

      const deptFull = getDepartmentLabel(m.institution, m.department);
      const yearText = formatYearDisplay(m.batch);
      const yearLabel = m.member_type.toLowerCase() === 'alumni' ? 'Graduated / Finished Year' : 'Batch / Expected Graduation Year';

      document.getElementById('memberDetailContent').innerHTML = `
        <div class="profile-hero-card">
          <div class="profile-big-avatar">${renderAvatarInner(m)}</div>
          <div style="font-size:18px;font-weight:800;color:var(--navy);">${m.name}</div>
          <div style="font-size:12.5px;font-weight:700;color:var(--gold-dark);margin-top:2px;">${m.institution} • ${m.member_type}</div>
          <div style="margin-top:6px;">${renderProofBadge(m)}</div>
        </div>
        <div class="profile-detail-list">
          <div class="profile-detail-row">
            <div class="profile-detail-label">Current Job / Role & Company</div>
            <div class="profile-detail-val">${m.role_org}</div>
          </div>
          <div class="profile-detail-row">
            <div class="profile-detail-label">Studied at MSGI (${m.institution})</div>
            <div class="profile-detail-val">${deptFull}</div>
          </div>
          <div class="profile-detail-row">
            <div class="profile-detail-label">${yearLabel}</div>
            <div class="profile-detail-val">${yearText}</div>
          </div>
          <div class="profile-detail-row">
            <div class="profile-detail-label">Current Location</div>
            <div class="profile-detail-val">${m.city}</div>
          </div>
          ${m.skills ? `
          <div class="profile-detail-row">
            <div class="profile-detail-label">Skills & Expertise</div>
            <div class="profile-detail-val">${m.skills}</div>
          </div>` : ''}
          ${m.bio ? `
          <div class="profile-detail-row">
            <div class="profile-detail-label">About / Journey</div>
            <div class="profile-detail-val" style="font-weight:500;">${m.bio}</div>
          </div>` : ''}
          ${m.social_link ? `
          <div class="profile-detail-row">
            <div class="profile-detail-label">Profile Link</div>
            <div class="profile-detail-val"><a href="${m.social_link.startsWith('http') ? m.social_link : 'https://' + m.social_link}" target="_blank" style="color:#1d4ed8;">${m.social_link}</a></div>
          </div>` : ''}
          <div class="profile-detail-row">
            <div class="profile-detail-label">Mentorship & Referrals</div>
            <div class="profile-detail-val" style="color:${m.mentor_available ? 'var(--green)' : 'var(--muted)'};">
              ${m.mentor_available ? '✓ Open for Mentorship & Referrals' : 'Verified Network Member'}
            </div>
          </div>
        </div>
      `;

      document.getElementById('memberDetailActions').innerHTML = `
        <button type="button" class="btn-cancel" onclick="closeModal('memberDetailModal')">Close</button>
        <div onclick="closeModal('memberDetailModal')">${renderActionButton(m)}</div>
      `;
      openModal('memberDetailModal');
    }

    function switchAuthMode(mode) {
      closeForgotPasswordPage(false);
      const isSignIn = mode === 'signin';
      document.getElementById('tabBtnSignIn').classList.toggle('active', isSignIn);
      document.getElementById('tabBtnRegister').classList.toggle('active', !isSignIn);
      document.getElementById('signInForm').classList.toggle('hidden', !isSignIn);
      document.getElementById('registerForm').classList.toggle('hidden', isSignIn);
      document.getElementById('loginError').style.display = 'none';
      document.getElementById('registerError').style.display = 'none';
    }

    function openForgotPasswordPage() {
      document.getElementById('authTabsBar').classList.add('hidden');
      document.getElementById('providerGridBar').classList.add('hidden');
      document.getElementById('signInForm').classList.add('hidden');
      document.getElementById('registerForm').classList.add('hidden');
      document.getElementById('forgotPasswordForm').classList.remove('hidden');
      document.getElementById('authSubtitle').textContent = 'Check your Gmail inbox and enter the OTP within 60 seconds';
      const typedLogin = document.getElementById('loginId').value.trim();
      if (typedLogin.includes('@')) {
        document.getElementById('forgotEmailInput').value = typedLogin;
      }
      resetForgotOtpState();
      document.getElementById('forgotError').style.display = 'none';
    }

    function closeForgotPasswordPage(restoreSignIn = true) {
      resetForgotOtpState();
      document.getElementById('forgotPasswordForm').classList.add('hidden');
      document.getElementById('authTabsBar').classList.remove('hidden');
      document.getElementById('providerGridBar').classList.remove('hidden');
      document.getElementById('authSubtitle').textContent = 'Sign in or create your verified MSEC • MSSM • MCW • IIET account';
      if (restoreSignIn) {
        document.getElementById('tabBtnSignIn').classList.add('active');
        document.getElementById('tabBtnRegister').classList.remove('active');
        document.getElementById('signInForm').classList.remove('hidden');
        document.getElementById('registerForm').classList.add('hidden');
      }
    }

    function selectProvider(provider) {
      selectedProvider = provider;
      document.getElementById('provGmail').classList.toggle('selected', provider === 'Gmail');
      document.getElementById('provGitHub').classList.toggle('selected', provider === 'GitHub');
      document.getElementById('provApple').classList.toggle('selected', provider === 'Apple ID');

      let placeholder = 'Enter your Gmail (e.g., arjun.kumar@gmail.com)';
      if (provider === 'GitHub') placeholder = 'Enter GitHub username or link (e.g., arjunkumar-dev)';
      if (provider === 'Apple ID') placeholder = 'Enter your Apple ID email (e.g., arjun@icloud.com)';

      document.getElementById('loginId').placeholder = placeholder;
      document.getElementById('regId').placeholder = placeholder;

      document.getElementById('forgotLinkRow').classList.toggle('hidden', provider !== 'Gmail');

      const otpSection = document.getElementById('gmailOtpSection');
      const otpInput = document.getElementById('regOtpInput');
      if (provider === 'Gmail') {
        otpSection.classList.remove('hidden');
        otpInput.required = true;
      } else {
        otpSection.classList.add('hidden');
        otpInput.required = false;
        resetOtpState();
      }
    }

    function resetOtpState() {
      if (otpTimerInterval) {
        clearInterval(otpTimerInterval);
        otpTimerInterval = null;
      }
      otpSecondsLeft = 0;
      document.getElementById('otpVerifyBox').classList.add('hidden');
      const btn = document.getElementById('sendOtpBtn');
      btn.disabled = false;
      btn.textContent = 'Send 6-Digit OTP to Gmail →';
    }

    function startOtpCountdown(seconds) {
      if (otpTimerInterval) clearInterval(otpTimerInterval);
      otpSecondsLeft = seconds;
      const pill = document.getElementById('otpCountdownPill');
      const btn = document.getElementById('sendOtpBtn');
      pill.classList.remove('expired');
      pill.textContent = `${otpSecondsLeft}s left`;
      btn.disabled = true;
      btn.textContent = `OTP Sent (${otpSecondsLeft}s)...`;

      otpTimerInterval = setInterval(() => {
        otpSecondsLeft -= 1;
        if (otpSecondsLeft > 0) {
          pill.textContent = `${otpSecondsLeft}s left`;
          btn.textContent = `OTP Sent (${otpSecondsLeft}s)...`;
        } else {
          clearInterval(otpTimerInterval);
          otpTimerInterval = null;
          pill.textContent = 'Expired (0s)';
          pill.classList.add('expired');
          btn.disabled = false;
          btn.textContent = 'Resend 6-Digit OTP →';
        }
      }, 1000);
    }

    function resetForgotOtpState() {
      if (forgotOtpTimerInterval) {
        clearInterval(forgotOtpTimerInterval);
        forgotOtpTimerInterval = null;
      }
      forgotOtpSecondsLeft = 0;
      document.getElementById('forgotOtpVerifyBox').classList.add('hidden');
      document.getElementById('resetSubmitBtn').classList.add('hidden');
      const btn = document.getElementById('sendForgotOtpBtn');
      btn.disabled = false;
      btn.textContent = 'Send 6-Digit Reset OTP to Gmail →';
    }

    function startForgotOtpCountdown(seconds) {
      if (forgotOtpTimerInterval) clearInterval(forgotOtpTimerInterval);
      forgotOtpSecondsLeft = seconds;
      const pill = document.getElementById('forgotOtpCountdownPill');
      const btn = document.getElementById('sendForgotOtpBtn');
      pill.classList.remove('expired');
      pill.textContent = `${forgotOtpSecondsLeft}s left`;
      btn.disabled = true;
      btn.textContent = `Reset OTP Sent (${forgotOtpSecondsLeft}s)...`;

      forgotOtpTimerInterval = setInterval(() => {
        forgotOtpSecondsLeft -= 1;
        if (forgotOtpSecondsLeft > 0) {
          pill.textContent = `${forgotOtpSecondsLeft}s left`;
          btn.textContent = `Reset OTP Sent (${forgotOtpSecondsLeft}s)...`;
        } else {
          clearInterval(forgotOtpTimerInterval);
          forgotOtpTimerInterval = null;
          pill.textContent = 'Expired (0s)';
          pill.classList.add('expired');
          btn.disabled = false;
          btn.textContent = 'Resend 6-Digit Reset OTP →';
        }
      }, 1000);
    }

    async function requestForgotGmailOtp() {
      const err = document.getElementById('forgotError');
      err.style.display = 'none';
      const email = document.getElementById('forgotEmailInput').value.trim();
      if (!email) {
        err.textContent = 'Please enter your registered Gmail address first.';
        err.style.display = 'block';
        return;
      }

      const btn = document.getElementById('sendForgotOtpBtn');
      btn.disabled = true;
      btn.textContent = 'Sending Reset OTP to Gmail...';

      const res = await fetch('/api/auth/forgot-password/send-otp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email })
      });

      const data = await res.json();
      if (!res.ok) {
        err.textContent = data.detail || 'Could not send reset OTP.';
        err.style.display = 'block';
        btn.disabled = false;
        btn.textContent = 'Send 6-Digit Reset OTP to Gmail →';
        return;
      }

      document.getElementById('forgotOtpVerifyBox').classList.remove('hidden');
      document.getElementById('resetSubmitBtn').classList.remove('hidden');
      const msgBox = document.getElementById('forgotOtpDeliveryMsg');
      msgBox.textContent = `✓ 6-digit OTP sent to ${data.email}. Check your Gmail inbox and type it below within 60 seconds!`;
      document.getElementById('forgotOtpInput').value = '';
      document.getElementById('forgotOtpInput').focus();
      startForgotOtpCountdown(data.expires_in || 60);
    }

    async function handleForgotPasswordReset(e) {
      e.preventDefault();
      const err = document.getElementById('forgotError');
      err.style.display = 'none';

      const email = document.getElementById('forgotEmailInput').value.trim();
      const otp = document.getElementById('forgotOtpInput').value.trim();
      const new_password = document.getElementById('forgotNewPassword').value;

      if (!otp || otp.length !== 6) {
        err.textContent = 'Enter the 6-digit OTP sent to your Gmail within 60 seconds.';
        err.style.display = 'block';
        return;
      }

      const res = await fetch('/api/auth/forgot-password/reset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, otp, new_password })
      });

      const data = await res.json();
      if (!res.ok) {
        err.textContent = data.detail || 'Could not reset password.';
        err.style.display = 'block';
        return;
      }

      resetForgotOtpState();
      closeForgotPasswordPage(true);
      currentUser = data;
      localStorage.setItem('msgi_logged_user', JSON.stringify(currentUser));
      enterApp();
    }

    async function requestGmailOtp() {
      const err = document.getElementById('registerError');
      err.style.display = 'none';
      const email = document.getElementById('regId').value.trim();
      if (!email) {
        err.textContent = 'Please enter your Gmail address first.';
        err.style.display = 'block';
        return;
      }

      const btn = document.getElementById('sendOtpBtn');
      btn.disabled = true;
      btn.textContent = 'Sending OTP to Gmail...';

      const res = await fetch('/api/auth/send-otp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email })
      });

      const data = await res.json();
      if (!res.ok) {
        err.textContent = data.detail || 'Could not send OTP.';
        err.style.display = 'block';
        btn.disabled = false;
        btn.textContent = 'Send 6-Digit OTP to Gmail →';
        return;
      }

      document.getElementById('otpVerifyBox').classList.remove('hidden');
      const msgBox = document.getElementById('otpDeliveryMsg');
      msgBox.textContent = `✓ 6-digit OTP sent to ${data.email}. Check your Gmail inbox and type it below within 60 seconds!`;
      document.getElementById('regOtpInput').value = '';
      document.getElementById('regOtpInput').focus();
      startOtpCountdown(data.expires_in || 60);
    }

    async function handleLogin(e) {
      e.preventDefault();
      const err = document.getElementById('loginError');
      err.style.display = 'none';

      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          auth_provider: selectedProvider,
          auth_identifier: document.getElementById('loginId').value,
          password: document.getElementById('loginPassword').value
        })
      });

      if (!res.ok) {
        const data = await res.json();
        err.textContent = data.detail || 'Account not found or wrong password.';
        err.style.display = 'block';
        return;
      }

      currentUser = await res.json();
      localStorage.setItem('msgi_logged_user', JSON.stringify(currentUser));
      enterApp();
    }

    async function handleRegister(e) {
      e.preventDefault();
      const err = document.getElementById('registerError');
      err.style.display = 'none';

      const otpVal = selectedProvider === 'Gmail' ? document.getElementById('regOtpInput').value.trim() : null;
      if (selectedProvider === 'Gmail' && (!otpVal || otpVal.length !== 6)) {
        err.textContent = 'Click "Send 6-Digit OTP to Gmail" and enter the 6-digit code from your Gmail within 60 seconds.';
        err.style.display = 'block';
        return;
      }

      const res = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          auth_provider: selectedProvider,
          auth_identifier: document.getElementById('regId').value,
          otp: otpVal,
          password: document.getElementById('regPassword').value,
          name: document.getElementById('regName').value,
          institution: document.getElementById('regInst').value,
          department: document.getElementById('regDept').value,
          batch: document.getElementById('regBatch').value,
          member_type: document.getElementById('regType').value,
          role_org: document.getElementById('regRole').value,
          city: document.getElementById('regCity').value,
          mentor_available: document.getElementById('regMentor').checked,
          photo_url: regPhotoDataUrl
        })
      });

      if (!res.ok) {
        const data = await res.json();
        err.textContent = data.detail || 'Registration failed.';
        err.style.display = 'block';
        return;
      }

      resetOtpState();
      clearSelectedPhoto('reg');
      currentUser = await res.json();
      localStorage.setItem('msgi_logged_user', JSON.stringify(currentUser));
      enterApp();
    }

    function updateLoggedUserHeader() {
      if (!currentUser) return;
      document.getElementById('loggedUserName').textContent = `${currentUser.name} (${currentUser.institution} ${currentUser.batch})`;
      document.getElementById('loggedUserSub').textContent = `${currentUser.role_org} • ${currentUser.city}`;
      document.getElementById('loggedUserBadge').textContent = `✓ ${currentUser.auth_provider} Verified`;
      document.getElementById('topProfileAvatar').innerHTML = renderAvatarInner(currentUser);
      document.getElementById('bannerUserAvatar').innerHTML = renderAvatarInner(currentUser);
    }

    function enterApp() {
      document.getElementById('authScreen').classList.add('hidden');
      document.getElementById('appShell').classList.remove('hidden');
      updateLoggedUserHeader();
      refreshAll();
    }

    function logoutUser() {
      localStorage.removeItem('msgi_logged_user');
      currentUser = null;
      activePeerId = 0;
      activeGroupId = 0;
      document.getElementById('appShell').classList.add('hidden');
      document.getElementById('authScreen').classList.remove('hidden');
    }

    function openModal(id) { document.getElementById(id).classList.add('open'); }
    function closeModal(id) { document.getElementById(id).classList.remove('open'); }

    function switchTab(tab) {
      ['directory', 'requests', 'chat', 'map', 'jobs', 'build'].forEach(t => {
        document.getElementById('tab-' + t).classList.toggle('hidden', t !== tab);
        document.getElementById('nav-' + t).classList.toggle('active', t === tab);
      });
      if (tab === 'map') initOrUpdateMap();
      if (tab === 'chat') {
        if (chatMode === '1to1') loadPrivateMessages();
        else loadGroupMessages();
      }
    }

    function switchChatMode(mode) {
      chatMode = mode;
      document.getElementById('mode1to1Btn').classList.toggle('active', mode === '1to1');
      document.getElementById('modeGroupBtn').classList.toggle('active', mode === 'group');
      document.getElementById('panel-1to1').classList.toggle('hidden', mode !== '1to1');
      document.getElementById('panel-group').classList.toggle('hidden', mode !== 'group');
      if (mode === '1to1') loadPrivateMessages();
      else loadGroupMessages();
    }

    function initials(name) {
      return name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase();
    }

    function getConnectedPeers() {
      if (!currentUser) return [];
      const accepted = connections.filter(c =>
        (c.sender_id === currentUser.id || c.receiver_id === currentUser.id) && c.status === 'accepted'
      );
      return accepted
        .map(c => c.sender_id === currentUser.id ? c.receiver_id : c.sender_id)
        .map(pid => members.find(m => m.id === pid))
        .filter(Boolean);
    }

    function getConnectionStatus(otherId) {
      if (!currentUser || currentUser.id === otherId) return { status: 'self' };
      const found = connections.find(c =>
        (c.sender_id === currentUser.id && c.receiver_id === otherId) ||
        (c.sender_id === otherId && c.receiver_id === currentUser.id)
      );
      if (!found) return { status: 'none' };
      return { status: found.status, id: found.id, incoming: found.receiver_id === currentUser.id };
    }

    async function sendConnectRequest(receiverId) {
      if (!currentUser) return;
      await fetch('/api/connect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sender_id: currentUser.id, receiver_id: receiverId })
      });
      await refreshAll();
    }

    async function respondConnection(connId, action) {
      await fetch(`/api/connect/${connId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action })
      });
      await refreshAll();
    }

    async function respondGroupInvite(inviteId, action) {
      await fetch(`/api/group-invites/${inviteId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action })
      });
      await refreshAll();
    }

    function openPrivateChatWith(peerId) {
      activePeerId = peerId;
      switchTab('chat');
      switchChatMode('1to1');
    }

    function renderProofBadge(m) {
      if (m.auth_provider === 'GitHub') {
        return `<span class="proof-badge github">✓ GitHub Verified</span>`;
      }
      if (m.auth_provider === 'Apple ID') {
        return `<span class="proof-badge apple"> Apple ID Verified</span>`;
      }
      return `<span class="proof-badge">✓ Gmail Verified</span>`;
    }

    function renderActionButton(m) {
      if (!currentUser) return '';
      if (m.id === currentUser.id) {
        return `<button class="connect-btn" style="background:var(--gold);color:var(--navy);" onclick="openMyProfileModal()">Edit Profile ✎</button>`;
      }
      const conn = getConnectionStatus(m.id);
      if (conn.status === 'none' || conn.status === 'declined') {
        return `<button class="connect-btn" onclick="sendConnectRequest(${m.id})">Connect →</button>`;
      }
      if (conn.status === 'pending' && !conn.incoming) {
        return `<button class="connect-btn pending" disabled>Request Sent ⏳</button>`;
      }
      if (conn.status === 'pending' && conn.incoming) {
        return `<button class="btn-accept" onclick="respondConnection(${conn.id}, 'accept')">Accept ✓</button>`;
      }
      if (conn.status === 'accepted') {
        return `<button class="connect-btn accepted" onclick="openPrivateChatWith(${m.id})">1-to-1 Chat 💬</button>`;
      }
      return '';
    }

    function renderDirectory() {
      const q = document.getElementById('searchInput').value.toLowerCase();
      const inst = document.getElementById('instFilter').value;
      const dept = document.getElementById('deptFilter').value;
      const batchVal = document.getElementById('batchFilter').value;
      const cityVal = document.getElementById('cityFilter').value.toLowerCase();

      const filtered = members.filter(m => {
        const matchQ = !q ||
          m.name.toLowerCase().includes(q) ||
          m.role_org.toLowerCase().includes(q) ||
          m.city.toLowerCase().includes(q) ||
          m.batch.toLowerCase().includes(q) ||
          (m.skills || '').toLowerCase().includes(q);
        const matchInst = !inst || m.institution === inst;
        const matchDept = !dept || m.department === dept;
        const matchBatch = !batchVal || normalizeBatchCode(m.batch) === batchVal;
        const matchCity = !cityVal || m.city.toLowerCase().includes(cityVal);
        return matchQ && matchInst && matchDept && matchBatch && matchCity;
      });

      const list = document.getElementById('directoryList');
      list.innerHTML = filtered.length ? filtered.map(m => `
        <div class="card">
          <div class="card-top">
            <div class="avatar" onclick="openMemberProfile(${m.id})" title="View ${m.name}'s Profile">${renderAvatarInner(m)}</div>
            <div class="member-info">
              <div class="member-name" onclick="openMemberProfile(${m.id})">${m.name}</div>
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
            <span class="${m.mentor_available ? 'mentor-tag' : ''}" style="cursor:pointer;" onclick="openMemberProfile(${m.id})">
              ${m.mentor_available ? '✓ Mentor Available' : 'View Full Profile →'}
            </span>
            ${renderActionButton(m)}
          </div>
        </div>
      `).join('') : `<div class="card" style="text-align:center;padding:22px;color:var(--muted);">No members match the selected Institution, Department, Batch/Year, or City filter.</div>`;
    }

    function renderRequests() {
      const list = document.getElementById('requestsList');
      if (!currentUser) return;

      const incoming = connections.filter(c => c.receiver_id === currentUser.id && c.status === 'pending');
      const outgoing = connections.filter(c => c.sender_id === currentUser.id && c.status === 'pending');
      const accepted = connections.filter(c =>
        (c.sender_id === currentUser.id || c.receiver_id === currentUser.id) && c.status === 'accepted'
      );

      const totalIncomingCount = incoming.length + groupInvites.length;
      const badge = document.getElementById('reqBadge');
      if (totalIncomingCount > 0) {
        badge.textContent = totalIncomingCount;
        badge.classList.remove('hidden');
      } else {
        badge.classList.add('hidden');
      }

      let html = '';

      if (groupInvites.length > 0) {
        html += `<div style="font-weight:800;font-size:13px;color:var(--navy);">Group Invitations (${groupInvites.length})</div>`;
        html += groupInvites.map(inv => {
          const inviter = members.find(m => m.id === (inv.invited_by || inv.created_by));
          const inviterName = inviter ? inviter.name : 'An MSGI member';
          return `
            <div class="card">
              <div class="card-top">
                <div class="avatar" style="background:var(--gold);color:var(--navy);">👥</div>
                <div class="member-info">
                  <div class="member-name">${inv.group_name}</div>
                  <div class="member-sub">Invited by ${inviterName}</div>
                </div>
                <span class="role-pill">Group Invite</span>
              </div>
              <div class="meta">
                <div>${inv.description || 'MSGI One Group'}</div>
              </div>
              <div class="card-footer">
                <span>Accept to join group chat</span>
                <div style="display:flex;gap:6px;">
                  <button class="btn-accept" onclick="respondGroupInvite(${inv.invite_id}, 'accept')">✓ Accept</button>
                  <button class="btn-decline" onclick="respondGroupInvite(${inv.invite_id}, 'decline')">✕ Reject</button>
                </div>
              </div>
            </div>`;
        }).join('');
      }

      if (incoming.length > 0) {
        html += `<div style="font-weight:800;font-size:13px;color:var(--navy);margin-top:4px;">Incoming Connection Requests (${incoming.length})</div>`;
        html += incoming.map(c => {
          const sender = members.find(m => m.id === c.sender_id);
          if (!sender) return '';
          return `
            <div class="card">
              <div class="card-top">
                <div class="avatar" onclick="openMemberProfile(${sender.id})">${renderAvatarInner(sender)}</div>
                <div class="member-info">
                  <div class="member-name" onclick="openMemberProfile(${sender.id})">${sender.name}</div>
                  <div class="member-sub">${sender.institution} • ${sender.department} ${sender.batch} • ${sender.city}</div>
                  ${renderProofBadge(sender)}
                </div>
              </div>
              <div class="card-footer">
                <span>Wants to connect with you</span>
                <div style="display:flex;gap:6px;">
                  <button class="btn-accept" onclick="respondConnection(${c.id}, 'accept')">✓ Accept</button>
                  <button class="btn-decline" onclick="respondConnection(${c.id}, 'decline')">✕ Reject</button>
                </div>
              </div>
            </div>`;
        }).join('');
      }

      if (accepted.length > 0) {
        html += `<div style="font-weight:800;font-size:13px;color:var(--green);margin-top:6px;">Accepted Connections (${accepted.length})</div>`;
        html += accepted.map(c => {
          const peerId = c.sender_id === currentUser.id ? c.receiver_id : c.sender_id;
          const peer = members.find(m => m.id === peerId);
          if (!peer) return '';
          return `
            <div class="card">
              <div class="card-top">
                <div class="avatar" onclick="openMemberProfile(${peer.id})">${renderAvatarInner(peer)}</div>
                <div class="member-info">
                  <div class="member-name" onclick="openMemberProfile(${peer.id})">${peer.name}</div>
                  <div class="member-sub">${peer.institution} • ${peer.role_org}</div>
                </div>
                <button class="connect-btn accepted" onclick="openPrivateChatWith(${peer.id})">1-to-1 Chat 💬</button>
              </div>
            </div>`;
        }).join('');
      }

      if (outgoing.length > 0) {
        html += `<div style="font-weight:800;font-size:13px;color:var(--muted);margin-top:6px;">Sent Requests Waiting Approval (${outgoing.length})</div>`;
        html += outgoing.map(c => {
          const rec = members.find(m => m.id === c.receiver_id);
          if (!rec) return '';
          return `
            <div class="card">
              <div class="card-top">
                <div class="avatar" onclick="openMemberProfile(${rec.id})">${renderAvatarInner(rec)}</div>
                <div class="member-info">
                  <div class="member-name" onclick="openMemberProfile(${rec.id})">${rec.name}</div>
                  <div class="member-sub">${rec.institution} • ${rec.city}</div>
                </div>
                <span class="role-pill">Pending Approval ⏳</span>
              </div>
            </div>`;
        }).join('');
      }

      list.innerHTML = html || `<div class="card" style="text-align:center;padding:24px;">No pending requests or group invites yet. Go to <strong>Directory</strong> and click <strong>Connect →</strong> on any member!</div>`;
    }

    function openMsgDeleteDialog(kind, msgId, isSenderOrAdmin) {
      deleteTarget = { kind, id: msgId, canEveryone: isSenderOrAdmin };
      document.getElementById('deleteDialogTitle').textContent = 'Delete Message?';
      document.getElementById('deleteDialogDesc').textContent = isSenderOrAdmin
        ? 'Delete only from your screen or permanently for everyone:'
        : 'Remove this message from your view:';
      document.getElementById('delEveryoneBtn').classList.toggle('hidden', !isSenderOrAdmin);
      openModal('deleteDialogModal');
    }

    function openClearDialog(scope) {
      const grp = scope === 'group' ? myGroups.find(g => g.id === activeGroupId) : null;
      const canEveryone = scope === 'private' ? true : (grp && grp.created_by === currentUser.id);
      deleteTarget = { kind: scope === 'private' ? 'private_clear' : 'group_clear', id: null, canEveryone };
      document.getElementById('deleteDialogTitle').textContent = scope === 'private' ? 'Clear 1-to-1 Chat?' : 'Clear Group Chat?';
      document.getElementById('deleteDialogDesc').textContent = canEveryone
        ? 'Clear chat history only for you, or delete all messages for everyone:'
        : 'Clear group messages from your view:';
      document.getElementById('delEveryoneBtn').classList.toggle('hidden', !canEveryone);
      openModal('deleteDialogModal');
    }

    async function executeDeleteChoice(mode) {
      if (!deleteTarget || !currentUser) return;
      const target = deleteTarget;
      closeModal('deleteDialogModal');

      if (target.kind === 'private_msg') {
        await fetch(`/api/private-messages/${target.id}?user_id=${currentUser.id}&mode=${mode}`, { method: 'DELETE' });
        await loadPrivateMessages();
      } else if (target.kind === 'group_msg') {
        await fetch(`/api/groups/${activeGroupId}/messages/${target.id}?user_id=${currentUser.id}&mode=${mode}`, { method: 'DELETE' });
        await loadGroupMessages();
      } else if (target.kind === 'private_clear') {
        await fetch(`/api/private-messages?user_id=${currentUser.id}&peer_id=${activePeerId}&mode=${mode}`, { method: 'DELETE' });
        await loadPrivateMessages();
      } else if (target.kind === 'group_clear') {
        await fetch(`/api/groups/${activeGroupId}/messages?user_id=${currentUser.id}&mode=${mode}`, { method: 'DELETE' });
        await loadGroupMessages();
      }
    }

    function renderChatContacts() {
      const bar = document.getElementById('chatContacts');
      if (!currentUser) return;
      const peers = getConnectedPeers();
      if (peers.length === 0) {
        bar.innerHTML = `<div style="font-size:12px;color:var(--muted);">No accepted connections yet. Once someone accepts your Connect request, they appear here for 1-to-1 chat.</div>`;
        document.getElementById('privateChatTitle').textContent = 'Locked until connection is accepted';
        document.getElementById('clearPrivateChatBtn').classList.add('hidden');
        document.getElementById('chatInput').disabled = true;
        document.getElementById('chatSendBtn').disabled = true;
        return;
      }

      const peerIds = peers.map(p => p.id);
      if (!activePeerId || !peerIds.includes(activePeerId)) activePeerId = peerIds[0];

      bar.innerHTML = peers.map(peer =>
        `<button class="contact-chip ${peer.id === activePeerId ? 'active' : ''}" onclick="openPrivateChatWith(${peer.id})">${peer.name}</button>`
      ).join('');

      const activePeer = peers.find(p => p.id === activePeerId);
      if (activePeer) {
        document.getElementById('privateChatTitle').innerHTML = `<span style="cursor:pointer;text-decoration:underline;" onclick="openMemberProfile(${activePeer.id})">1-to-1 Chat with ${activePeer.name}</span>`;
        document.getElementById('clearPrivateChatBtn').classList.remove('hidden');
        document.getElementById('chatInput').disabled = false;
        document.getElementById('chatSendBtn').disabled = false;
      }
    }

    async function loadPrivateMessages() {
      renderChatContacts();
      const box = document.getElementById('chatMessages');
      if (!currentUser || !activePeerId) {
        box.innerHTML = `<div style="text-align:center;color:var(--muted);font-size:13px;margin-top:40px;">Accept a connection request or wait for approval to start 1-to-1 messaging.</div>`;
        return;
      }
      const res = await fetch(`/api/private-messages?user_id=${currentUser.id}&peer_id=${activePeerId}`);
      if (!res.ok) return;
      privateMessages = await res.json();

      if (privateMessages.length === 0) {
        box.innerHTML = `<div style="text-align:center;color:var(--muted);font-size:13px;margin-top:40px;">You are connected! Say hello 1-to-1 below.</div>`;
        return;
      }
      const wasAtBottom = box.scrollHeight - box.scrollTop <= box.clientHeight + 60;
      box.innerHTML = privateMessages.map(msg => {
        const isMine = msg.sender_id === currentUser.id;
        const senderObj = members.find(m => m.id === msg.sender_id);
        const senderLabel = isMine ? 'You' : (senderObj ? senderObj.name : 'Member');
        const delBtn = `<button type="button" class="msg-del-btn" title="Delete message" onclick="openMsgDeleteDialog('private_msg', ${msg.id}, ${isMine})">🗑️</button>`;
        return `
          <div class="msg-bubble ${isMine ? 'mine' : ''}">
            <div class="msg-meta"><span>${senderLabel} • ${msg.created_at}</span>${delBtn}</div>
            <div>${msg.text}</div>
          </div>`;
      }).join('');
      if (wasAtBottom) box.scrollTop = box.scrollHeight;
    }

    async function sendPrivateMessage(e) {
      e.preventDefault();
      if (!currentUser || !activePeerId) return;
      const text = document.getElementById('chatInput').value;
      await fetch('/api/private-messages', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sender_id: currentUser.id, receiver_id: activePeerId, text })
      });
      document.getElementById('chatInput').value = '';
      await loadPrivateMessages();
    }

    function openCreateGroupModal() {
      const peers = getConnectedPeers();
      const list = document.getElementById('groupMemberChecklist');
      if (peers.length === 0) {
        list.innerHTML = `<div style="font-size:12px;color:var(--muted);">You can create the group now and invite members after connecting with them in Directory.</div>`;
      } else {
        list.innerHTML = peers.map(p => `
          <label class="member-pick-item">
            <input type="checkbox" value="${p.id}" />
            <span>${p.name} (${p.institution} ${p.batch})</span>
          </label>
        `).join('');
      }
      openModal('createGroupModal');
    }

    async function createGroup(e) {
      e.preventDefault();
      const checked = Array.from(document.querySelectorAll('#groupMemberChecklist input:checked')).map(cb => parseInt(cb.value));
      const res = await fetch('/api/groups', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: document.getElementById('gName').value,
          description: document.getElementById('gDesc').value || 'MSGI One Group',
          created_by: currentUser.id,
          member_ids: checked
        })
      });
      if (res.ok) {
        const created = await res.json();
        activeGroupId = created.id;
      }
      e.target.reset();
      closeModal('createGroupModal');
      await refreshAll();
      switchChatMode('group');
    }

    function openAddMemberModal() {
      const grp = myGroups.find(g => g.id === activeGroupId);
      if (!grp) return;
      const existingIds = [...(grp.member_ids || []), ...(grp.pending_member_ids || [])];
      const available = getConnectedPeers().filter(p => !existingIds.includes(p.id));
      const sel = document.getElementById('addMemberSelect');
      if (available.length === 0) {
        sel.innerHTML = `<option value="">All your accepted connections are already invited or in this group</option>`;
      } else {
        sel.innerHTML = available.map(p => `<option value="${p.id}">${p.name} (${p.institution} ${p.batch})</option>`).join('');
      }
      openModal('addMemberModal');
    }

    async function addMemberToActiveGroup(e) {
      e.preventDefault();
      const memberId = parseInt(document.getElementById('addMemberSelect').value);
      if (!memberId || !activeGroupId) return;
      await fetch(`/api/groups/${activeGroupId}/members`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ member_id: memberId, invited_by: currentUser.id })
      });
      closeModal('addMemberModal');
      await refreshAll();
      await loadGroupMessages();
    }

    async function leaveActiveGroup() {
      if (!currentUser || !activeGroupId) return;
      const grp = myGroups.find(g => g.id === activeGroupId);
      if (!confirm(`Are you sure you want to leave "${grp ? grp.name : 'this group'}"?`)) return;
      await fetch(`/api/groups/${activeGroupId}/members/${currentUser.id}`, {
        method: 'DELETE'
      });
      activeGroupId = 0;
      await refreshAll();
      await loadGroupMessages();
    }

    function selectGroup(gid) {
      activeGroupId = gid;
      renderGroupChips();
      loadGroupMessages();
    }

    function renderGroupChips() {
      const bar = document.getElementById('groupChips');
      if (myGroups.length === 0) {
        bar.innerHTML = `<div style="font-size:12px;color:var(--muted);">No active groups yet. Create one using <strong>+ New Group</strong> or accept a group invite in <strong>Requests</strong>!</div>`;
        document.getElementById('groupChatTitle').textContent = 'No Group Selected';
        document.getElementById('groupChatSubtitle').textContent = '';
        document.getElementById('addGroupMemberBtn').classList.add('hidden');
        document.getElementById('clearGroupChatBtn').classList.add('hidden');
        document.getElementById('leaveGroupBtn').classList.add('hidden');
        document.getElementById('groupInput').disabled = true;
        document.getElementById('groupSendBtn').disabled = true;
        return;
      }

      if (!activeGroupId || !myGroups.some(g => g.id === activeGroupId)) {
        activeGroupId = myGroups[0].id;
      }

      bar.innerHTML = myGroups.map(g =>
        `<button class="contact-chip ${g.id === activeGroupId ? 'active' : ''}" onclick="selectGroup(${g.id})">👥 ${g.name}</button>`
      ).join('');

      const activeGrp = myGroups.find(g => g.id === activeGroupId);
      if (activeGrp) {
        const names = (activeGrp.member_ids || [])
          .map(mid => members.find(m => m.id === mid))
          .filter(Boolean)
          .map(m => m.name.split(' ')[0]);
        const pendingCount = (activeGrp.pending_member_ids || []).length;
        const pendingNote = pendingCount > 0 ? ` • ${pendingCount} pending` : '';
        document.getElementById('groupChatTitle').textContent = activeGrp.name;
        document.getElementById('groupChatSubtitle').textContent = `${names.length} joined: ${names.join(', ')}${pendingNote}`;
        document.getElementById('addGroupMemberBtn').classList.remove('hidden');
        document.getElementById('clearGroupChatBtn').classList.remove('hidden');
        document.getElementById('leaveGroupBtn').classList.remove('hidden');
        document.getElementById('groupInput').disabled = false;
        document.getElementById('groupSendBtn').disabled = false;
      }
    }

    async function loadGroupMessages() {
      renderGroupChips();
      const box = document.getElementById('groupMessages');
      if (!currentUser || !activeGroupId) {
        box.innerHTML = `<div style="text-align:center;color:var(--muted);font-size:13px;margin-top:40px;">Create a group using <strong>+ New Group</strong> above or accept an invitation in <strong>Requests</strong>.</div>`;
        return;
      }
      const res = await fetch(`/api/groups/${activeGroupId}/messages?user_id=${currentUser.id}`);
      if (!res.ok) return;
      groupMessages = await res.json();

      if (groupMessages.length === 0) {
        box.innerHTML = `<div style="text-align:center;color:var(--muted);font-size:13px;margin-top:40px;">Group ready! Send the first message below.</div>`;
        return;
      }
      const activeGrp = myGroups.find(g => g.id === activeGroupId);
      const isCreator = activeGrp && activeGrp.created_by === currentUser.id;
      const wasAtBottom = box.scrollHeight - box.scrollTop <= box.clientHeight + 60;
      box.innerHTML = groupMessages.map(msg => {
        const isMine = msg.sender_id === currentUser.id;
        const canEveryone = isMine || isCreator;
        const senderObj = members.find(m => m.id === msg.sender_id);
        const senderLabel = isMine ? 'You' : (senderObj ? senderObj.name : 'Member');
        const delBtn = `<button type="button" class="msg-del-btn" title="Delete message" onclick="openMsgDeleteDialog('group_msg', ${msg.id}, ${canEveryone})">🗑️</button>`;
        return `
          <div class="msg-bubble ${isMine ? 'mine' : ''}">
            <div class="msg-meta"><span>${senderLabel} • ${msg.created_at}</span>${delBtn}</div>
            <div>${msg.text}</div>
          </div>`;
      }).join('');
      if (wasAtBottom) box.scrollTop = box.scrollHeight;
    }

    async function sendGroupMessage(e) {
      e.preventDefault();
      if (!currentUser || !activeGroupId) return;
      const text = document.getElementById('groupInput').value;
      await fetch(`/api/groups/${activeGroupId}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ group_id: activeGroupId, sender_id: currentUser.id, text })
      });
      document.getElementById('groupInput').value = '';
      await loadGroupMessages();
    }

    function renderJobs() {
      const list = document.getElementById('jobsList');
      list.innerHTML = jobs.length ? jobs.map(j => `
        <div class="card">
          <div class="card-top">
            <div class="member-info">
              <div class="member-name">${j.title}</div>
              <div class="member-sub">${j.company} • ${j.location}</div>
            </div>
            <span class="role-pill job">${j.job_type}</span>
          </div>
          <div class="meta">
            <div><strong>Posted by:</strong> ${j.posted_by} (${j.proof_contact})</div>
            <div><strong>Apply:</strong> ${j.apply_info}</div>
          </div>
        </div>`).join('') : `<div class="card" style="text-align:center;padding:24px;">No live jobs posted yet.</div>`;
    }

    function renderBuildAndFeed() {
      const list = document.getElementById('buildFeedList');
      const combined = [
        ...collabs.map(c => `
          <div class="card">
            <span class="role-pill">Project • ${c.institution}</span>
            <div class="member-name" style="margin-top:6px;">${c.title}</div>
            <div class="member-sub">Led by ${c.owner_name} • ${c.category}</div>
            <div class="meta"><div>${c.description}</div><div><strong>Skills:</strong> ${c.skills_needed}</div></div>
          </div>`),
        ...posts.map(p => `
          <div class="card">
            <span class="role-pill alumni">${p.badge}</span>
            <div class="member-name" style="margin-top:6px;">${p.author_name}</div>
            <div class="meta" style="color:var(--text);font-size:14px;">${p.content}</div>
          </div>`)
      ];
      list.innerHTML = combined.length ? combined.join('') : `<div class="card" style="text-align:center;padding:24px;">No projects or updates yet.</div>`;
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
          .bindPopup(`<strong>${m.name}</strong> (✓ ${m.auth_provider} Verified)<br>${m.institution} • ${m.department} ${m.batch}<br>${m.role_org}<br><em>${m.city}</em><br><button style="margin-top:5px;padding:4px 8px;background:#0a1931;color:#fff;border:none;border-radius:6px;cursor:pointer;" onclick="openMemberProfile(${m.id})">View Profile</button>`)
          .addTo(markersLayer);
      });
    }

    function updateStats() {
      document.getElementById('statMembers').textContent = members.length;
      const myConnCount = currentUser
        ? connections.filter(c => (c.sender_id === currentUser.id || c.receiver_id === currentUser.id) && c.status === 'accepted').length
        : 0;
      document.getElementById('statConnected').textContent = myConnCount;
      const uniqueCities = new Set(members.map(m => m.city.split(',')[0].trim().toLowerCase()));
      document.getElementById('statCities').textContent = uniqueCities.size;
    }

    async function loadCityOptions() {
      const cityRes = await fetch('/api/cities');
      const allCities = await cityRes.json();
      const newKey = JSON.stringify(allCities);
      if (newKey === lastCitiesKey) return;
      lastCitiesKey = newKey;

      const citySelect = document.getElementById('cityFilter');
      const currentCity = citySelect.value;
      citySelect.innerHTML = `<option value="">All Global Cities (${allCities.length} Hubs)</option>` +
        allCities.map(c => `<option value="${c}">${c}</option>`).join('');
      citySelect.value = currentCity;
      document.getElementById('citySuggestions').innerHTML =
        allCities.map(c => `<option value="${c}">`).join('');
    }

    async function refreshAll() {
      if (!currentUser) return;
      const [mRes, connRes, grpRes, invRes, jRes, cRes, pRes] = await Promise.all([
        fetch('/api/members'),
        fetch('/api/connections'),
        fetch(`/api/groups?user_id=${currentUser.id}`),
        fetch(`/api/group-invites?user_id=${currentUser.id}`),
        fetch('/api/jobs'),
        fetch('/api/collaborations'),
        fetch('/api/feed')
      ]);
      members = await mRes.json();
      connections = await connRes.json();
      myGroups = await grpRes.json();
      groupInvites = await invRes.json();
      jobs = await jRes.json();
      collabs = await cRes.json();
      posts = await pRes.json();

      const freshMe = members.find(m => m.id === currentUser.id);
      if (!freshMe) {
        logoutUser();
        return;
      }
      currentUser = freshMe;
      localStorage.setItem('msgi_logged_user', JSON.stringify(currentUser));
      updateLoggedUserHeader();

      await loadCityOptions();
      updateFilterBatches();
      updateStats();
      renderDirectory();
      renderRequests();
      renderJobs();
      renderBuildAndFeed();
      if (map) initOrUpdateMap();
      if (!document.getElementById('tab-chat').classList.contains('hidden')) {
        if (chatMode === '1to1') await loadPrivateMessages();
        else await loadGroupMessages();
      }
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
          posted_by: `${currentUser.name} (${currentUser.institution} ${currentUser.batch})`,
          proof_contact: `✓ ${currentUser.auth_provider} Verified`,
          apply_info: document.getElementById('jApply').value
        })
      });
      e.target.reset();
      closeModal('jobModal');
      await refreshAll();
    }

    async function saveCollab(e) {
      e.preventDefault();
      await fetch('/api/collaborations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: document.getElementById('cTitle').value,
          owner_name: currentUser.name,
          institution: currentUser.institution,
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
          author_name: `${currentUser.name} • ${currentUser.institution} ${currentUser.batch}`,
          badge: document.getElementById('pBadge').value,
          content: document.getElementById('pContent').value
        })
      });
      e.target.reset();
      closeModal('postModal');
      await refreshAll();
    }

    updateRegDepartments();
    updateFilterDepartments();
    loadCityOptions();
    const savedSession = localStorage.getItem('msgi_logged_user');
    if (savedSession) {
      try {
        currentUser = JSON.parse(savedSession);
        enterApp();
      } catch (e) {
        localStorage.removeItem('msgi_logged_user');
      }
    }

    setInterval(refreshAll, 3000);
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
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT city FROM members")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    by_base = {}
    for city in preset + [r["city"].strip() for r in rows if r["city"]]:
        base = city.split(",")[0].strip().lower()
        if base not in by_base or ("," in city and "," not in by_base[base]):
            by_base[base] = city
    return sorted(by_base.values())


@app.post("/api/auth/send-otp")
def send_gmail_otp(payload: OtpRequestPayload):
    verified_email = normalize_auth_id("Gmail", payload.email)

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM members WHERE auth_identifier = %s", (verified_email,))
    existing = cur.fetchone()
    cur.close()
    conn.close()
    if existing:
        raise HTTPException(
            status_code=400,
            detail="Account already exists! Switch to 'I Already Have an Account' to Sign In."
        )

    otp_code = f"{random.randint(100000, 999999)}"
    OTP_STORE[verified_email] = {
        "otp": otp_code,
        "expires_at": time.time() + OTP_TTL_SECONDS
    }

    email_sent = send_gmail_otp_email(verified_email, otp_code, "Verification")
    if not email_sent:
        OTP_STORE.pop(verified_email, None)
        raise HTTPException(
            status_code=500,
            detail="Could not send OTP to Gmail. Verify BREVO_API_KEY and SENDER_EMAIL in Render."
        )
    return {
        "email": verified_email,
        "expires_in": OTP_TTL_SECONDS,
        "email_sent": True
    }


@app.post("/api/auth/forgot-password/send-otp")
def send_forgot_password_otp(payload: OtpRequestPayload):
    verified_email = normalize_auth_id("Gmail", payload.email)

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM members WHERE auth_provider = 'Gmail' AND auth_identifier = %s",
        (verified_email,)
    )
    existing = cur.fetchone()
    cur.close()
    conn.close()
    if not existing:
        raise HTTPException(
            status_code=404,
            detail="No Gmail account found with this address. Create a new account first."
        )

    otp_code = f"{random.randint(100000, 999999)}"
    RESET_OTP_STORE[verified_email] = {
        "otp": otp_code,
        "expires_at": time.time() + OTP_TTL_SECONDS
    }

    email_sent = send_gmail_otp_email(verified_email, otp_code, "Password Reset")
    if not email_sent:
        RESET_OTP_STORE.pop(verified_email, None)
        raise HTTPException(
            status_code=500,
            detail="Could not send reset OTP to Gmail. Verify BREVO_API_KEY and SENDER_EMAIL in Render."
        )
    return {
        "email": verified_email,
        "expires_in": OTP_TTL_SECONDS,
        "email_sent": True
    }


@app.post("/api/auth/forgot-password/reset")
def reset_password_with_otp(payload: ResetPasswordPayload):
    verified_email = normalize_auth_id("Gmail", payload.email)
    clean_pw = validate_six_char_password(payload.new_password)

    record = RESET_OTP_STORE.get(verified_email)
    if not record:
        raise HTTPException(
            status_code=400,
            detail="Please click 'Send 6-Digit Reset OTP to Gmail' first."
        )
    if time.time() > record["expires_at"]:
        RESET_OTP_STORE.pop(verified_email, None)
        raise HTTPException(
            status_code=400,
            detail="Reset OTP expired (60s limit). Click 'Resend 6-Digit Reset OTP' to get a new code."
        )
    if not payload.otp or payload.otp.strip() != record["otp"]:
        raise HTTPException(
            status_code=400,
            detail="Incorrect 6-digit OTP. Check your Gmail and try again."
        )
    RESET_OTP_STORE.pop(verified_email, None)

    new_hash = hash_password(clean_pw)
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE members SET password_hash = %s WHERE auth_provider = 'Gmail' AND auth_identifier = %s RETURNING *",
        (new_hash, verified_email)
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Account not found.")
    return sanitize_member(row)


@app.post("/api/auth/register")
def register_user(payload: RegisterPayload):
    if not payload.name.strip() or not payload.city.strip():
        raise HTTPException(status_code=400, detail="Full Name and City are required.")

    clean_pw = validate_six_char_password(payload.password)
    verified_id = normalize_auth_id(payload.auth_provider, payload.auth_identifier)

    if payload.auth_provider == "Gmail":
        record = OTP_STORE.get(verified_id)
        if not record:
            raise HTTPException(
                status_code=400,
                detail="Please click 'Send 6-Digit OTP to Gmail' first."
            )
        if time.time() > record["expires_at"]:
            OTP_STORE.pop(verified_id, None)
            raise HTTPException(
                status_code=400,
                detail="OTP expired (60s limit). Click 'Resend 6-Digit OTP' to get a new code."
            )
        if not payload.otp or payload.otp.strip() != record["otp"]:
            raise HTTPException(
                status_code=400,
                detail="Incorrect 6-digit OTP. Check your Gmail and try again."
            )
        OTP_STORE.pop(verified_id, None)

    pw_hash = hash_password(clean_pw)
    lat, lng = resolve_coords(payload.city)
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM members WHERE auth_identifier = %s", (verified_id,))
    existing = cur.fetchone()
    if existing:
        cur.close()
        conn.close()
        raise HTTPException(status_code=400, detail="Account already exists! Switch to 'I Already Have an Account' to Sign In.")

    cur.execute("""
        INSERT INTO members (name, institution, department, batch, member_type, role_org, city, mentor_available, lat, lng, auth_provider, auth_identifier, password_hash, photo_url, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *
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
        payload.auth_provider.strip(),
        verified_id,
        pw_hash,
        (payload.photo_url or "").strip(),
        now,
    ))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return sanitize_member(row)


@app.post("/api/auth/login")
def login_user(payload: LoginPayload):
    clean_pw = validate_six_char_password(payload.password)
    verified_id = normalize_auth_id(payload.auth_provider, payload.auth_identifier)
    pw_hash = hash_password(clean_pw)

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM members WHERE auth_provider = %s AND auth_identifier = %s",
        (payload.auth_provider.strip(), verified_id)
    )
    row = cur.fetchone()
    cur.close()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="No account found with this ID. Click 'Create New Account' first.")
    if row["password_hash"] != pw_hash:
        raise HTTPException(status_code=401, detail="Incorrect 6-character password. Please try again.")

    return sanitize_member(row)


@app.put("/api/members/{member_id}")
def update_member_profile(member_id: int, payload: ProfileUpdatePayload):
    if not payload.name.strip() or not payload.city.strip():
        raise HTTPException(status_code=400, detail="Full Name and City are required.")

    lat, lng = resolve_coords(payload.city)
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        UPDATE members
        SET name = %s,
            institution = %s,
            department = %s,
            batch = %s,
            member_type = %s,
            role_org = %s,
            city = %s,
            mentor_available = %s,
            lat = %s,
            lng = %s,
            photo_url = %s,
            bio = %s,
            skills = %s,
            social_link = %s
        WHERE id = %s
        RETURNING *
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
        (payload.photo_url or "").strip(),
        (payload.bio or "").strip(),
        (payload.skills or "").strip(),
        (payload.social_link or "").strip(),
        member_id,
    ))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Member not found.")
    return sanitize_member(row)


@app.get("/api/members")
def list_members():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM members ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [sanitize_member(r) for r in rows]


@app.get("/api/connections")
def list_connections():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM connections ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/connect")
def create_connection_request(payload: ConnectRequestCreate):
    if payload.sender_id == payload.receiver_id:
        raise HTTPException(status_code=400, detail="Cannot connect with yourself")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM connections
        WHERE (sender_id = %s AND receiver_id = %s) OR (sender_id = %s AND receiver_id = %s)
    """, (payload.sender_id, payload.receiver_id, payload.receiver_id, payload.sender_id))
    existing = cur.fetchone()

    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    if existing:
        if existing["status"] == "declined":
            cur.execute(
                "UPDATE connections SET sender_id = %s, receiver_id = %s, status = 'pending', created_at = %s WHERE id = %s",
                (payload.sender_id, payload.receiver_id, now, existing["id"])
            )
            conn.commit()
        cur.close()
        conn.close()
        return {"status": "ok"}

    cur.execute("""
        INSERT INTO connections (sender_id, receiver_id, status, created_at)
        VALUES (%s, %s, 'pending', %s)
    """, (payload.sender_id, payload.receiver_id, now))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "pending"}


@app.post("/api/connect/{conn_id}")
def respond_connection_request(conn_id: int, payload: ConnectAction):
    new_status = "accepted" if payload.action == "accept" else "declined"
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE connections SET status = %s WHERE id = %s", (new_status, conn_id))
    conn.commit()
    cur.close()
    conn.close()
    return {"id": conn_id, "status": new_status}


@app.get("/api/private-messages")
def get_private_messages(user_id: int, peer_id: int):
    conn = get_db()
    cur = conn.cursor()
    if not are_connected(cur, user_id, peer_id):
        cur.close()
        conn.close()
        raise HTTPException(status_code=403, detail="Connection must be accepted before 1-to-1 chatting.")
    cur.execute("""
        SELECT * FROM private_messages
        WHERE ((sender_id = %s AND receiver_id = %s) OR (sender_id = %s AND receiver_id = %s))
          AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
        ORDER BY id ASC LIMIT 300
    """, (user_id, peer_id, peer_id, user_id, user_id))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/private-messages")
def send_private_message(payload: PrivateMessageCreate):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    conn = get_db()
    cur = conn.cursor()
    if not are_connected(cur, payload.sender_id, payload.receiver_id):
        cur.close()
        conn.close()
        raise HTTPException(status_code=403, detail="Connection must be accepted before 1-to-1 chatting.")
    now = datetime.utcnow().strftime("%H:%M")
    cur.execute("""
        INSERT INTO private_messages (sender_id, receiver_id, text, deleted_for, created_at)
        VALUES (%s, %s, %s, '{}', %s)
        RETURNING *
    """, (payload.sender_id, payload.receiver_id, payload.text.strip(), now))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return dict(row)


@app.delete("/api/private-messages/{msg_id}")
def delete_private_message(msg_id: int, user_id: int, mode: str = "everyone"):
    conn = get_db()
    cur = conn.cursor()
    if mode == "me":
        cur.execute("""
            UPDATE private_messages
            SET deleted_for = array_append(COALESCE(deleted_for, '{}'), %s)
            WHERE id = %s
              AND (sender_id = %s OR receiver_id = %s)
              AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
        """, (user_id, msg_id, user_id, user_id, user_id))
    else:
        cur.execute(
            "DELETE FROM private_messages WHERE id = %s AND sender_id = %s",
            (msg_id, user_id)
        )
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "deleted", "mode": mode}


@app.delete("/api/private-messages")
def clear_private_chat(user_id: int, peer_id: int, mode: str = "me"):
    conn = get_db()
    cur = conn.cursor()
    if mode == "everyone":
        cur.execute("""
            DELETE FROM private_messages
            WHERE (sender_id = %s AND receiver_id = %s) OR (sender_id = %s AND receiver_id = %s)
        """, (user_id, peer_id, peer_id, user_id))
    else:
        cur.execute("""
            UPDATE private_messages
            SET deleted_for = array_append(COALESCE(deleted_for, '{}'), %s)
            WHERE ((sender_id = %s AND receiver_id = %s) OR (sender_id = %s AND receiver_id = %s))
              AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
        """, (user_id, user_id, peer_id, peer_id, user_id, user_id))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "cleared", "mode": mode}


@app.get("/api/groups")
def list_user_groups(user_id: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT g.* FROM groups g
        JOIN group_members gm ON g.id = gm.group_id
        WHERE gm.member_id = %s AND gm.status = 'accepted'
        ORDER BY g.id DESC
    """, (user_id,))
    rows = cur.fetchall()
    result = []
    for r in rows:
        g_dict = dict(r)
        cur.execute("SELECT member_id FROM group_members WHERE group_id = %s AND status = 'accepted'", (r["id"],))
        m_rows = cur.fetchall()
        g_dict["member_ids"] = [m["member_id"] for m in m_rows]
        cur.execute("SELECT member_id FROM group_members WHERE group_id = %s AND status = 'pending'", (r["id"],))
        p_rows = cur.fetchall()
        g_dict["pending_member_ids"] = [p["member_id"] for p in p_rows]
        result.append(g_dict)
    cur.close()
    conn.close()
    return result


@app.get("/api/group-invites")
def list_group_invites(user_id: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT gm.id AS invite_id, gm.group_id, gm.invited_by, gm.joined_at,
               g.name AS group_name, g.description, g.created_by
        FROM group_members gm
        JOIN groups g ON g.id = gm.group_id
        WHERE gm.member_id = %s AND gm.status = 'pending'
        ORDER BY gm.id DESC
    """, (user_id,))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/group-invites/{invite_id}")
def respond_group_invite(invite_id: int, payload: GroupInviteAction):
    conn = get_db()
    cur = conn.cursor()
    if payload.action == "accept":
        now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
        cur.execute(
            "UPDATE group_members SET status = 'accepted', joined_at = %s WHERE id = %s",
            (now, invite_id)
        )
        conn.commit()
        cur.close()
        conn.close()
        return {"invite_id": invite_id, "status": "accepted"}
    else:
        cur.execute("DELETE FROM group_members WHERE id = %s", (invite_id,))
        conn.commit()
        cur.close()
        conn.close()
        return {"invite_id": invite_id, "status": "declined"}


@app.post("/api/groups")
def create_group(payload: GroupCreate):
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="Group name is required.")
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO groups (name, description, created_by, created_at)
        VALUES (%s, %s, %s, %s)
        RETURNING *
    """, (payload.name.strip(), payload.description.strip(), payload.created_by, now))
    row = cur.fetchone()
    group_id = row["id"]

    cur.execute("""
        INSERT INTO group_members (group_id, member_id, status, invited_by, joined_at)
        VALUES (%s, %s, 'accepted', %s, %s)
    """, (group_id, payload.created_by, payload.created_by, now))

    invited_ids = [mid for mid in set(payload.member_ids) if mid != payload.created_by]
    for mid in invited_ids:
        cur.execute("""
            INSERT INTO group_members (group_id, member_id, status, invited_by, joined_at)
            VALUES (%s, %s, 'pending', %s, %s)
        """, (group_id, mid, payload.created_by, now))

    conn.commit()
    g_dict = dict(row)
    g_dict["member_ids"] = [payload.created_by]
    g_dict["pending_member_ids"] = invited_ids
    cur.close()
    conn.close()
    return g_dict


@app.post("/api/groups/{group_id}/members")
def add_group_member(group_id: int, payload: GroupAddMember):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, status FROM group_members WHERE group_id = %s AND member_id = %s",
        (group_id, payload.member_id)
    )
    existing = cur.fetchone()
    if not existing:
        now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
        cur.execute(
            "INSERT INTO group_members (group_id, member_id, status, invited_by, joined_at) VALUES (%s, %s, 'pending', %s, %s)",
            (group_id, payload.member_id, payload.invited_by, now)
        )
        conn.commit()
    cur.close()
    conn.close()
    return {"status": "invited"}


@app.delete("/api/groups/{group_id}/members/{member_id}")
def leave_group(group_id: int, member_id: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM group_members WHERE group_id = %s AND member_id = %s",
        (group_id, member_id)
    )
    cur.execute(
        "SELECT member_id FROM group_members WHERE group_id = %s AND status = 'accepted' ORDER BY id ASC LIMIT 1",
        (group_id,)
    )
    remaining = cur.fetchone()
    if not remaining:
        cur.execute("DELETE FROM group_members WHERE group_id = %s", (group_id,))
        cur.execute("DELETE FROM group_messages WHERE group_id = %s", (group_id,))
        cur.execute("DELETE FROM groups WHERE id = %s", (group_id,))
    else:
        cur.execute("SELECT created_by FROM groups WHERE id = %s", (group_id,))
        grp = cur.fetchone()
        if grp and grp["created_by"] == member_id:
            cur.execute("UPDATE groups SET created_by = %s WHERE id = %s", (remaining["member_id"], group_id))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "left"}


@app.get("/api/groups/{group_id}/messages")
def get_group_messages(group_id: int, user_id: int):
    conn = get_db()
    cur = conn.cursor()
    if not is_group_member(cur, group_id, user_id):
        cur.close()
        conn.close()
        raise HTTPException(status_code=403, detail="You must accept the group invitation before viewing messages.")
    cur.execute("""
        SELECT * FROM group_messages
        WHERE group_id = %s
          AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
        ORDER BY id ASC LIMIT 300
    """, (group_id, user_id))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/groups/{group_id}/messages")
def send_group_message(group_id: int, payload: GroupMessageCreate):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    conn = get_db()
    cur = conn.cursor()
    if not is_group_member(cur, group_id, payload.sender_id):
        cur.close()
        conn.close()
        raise HTTPException(status_code=403, detail="You must accept the group invitation before sending messages.")
    now = datetime.utcnow().strftime("%H:%M")
    cur.execute("""
        INSERT INTO group_messages (group_id, sender_id, text, deleted_for, created_at)
        VALUES (%s, %s, %s, '{}', %s)
        RETURNING *
    """, (group_id, payload.sender_id, payload.text.strip(), now))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return dict(row)


@app.delete("/api/groups/{group_id}/messages/{msg_id}")
def delete_group_message(group_id: int, msg_id: int, user_id: int, mode: str = "me"):
    conn = get_db()
    cur = conn.cursor()
    if not is_group_member(cur, group_id, user_id):
        cur.close()
        conn.close()
        raise HTTPException(status_code=403, detail="Not a member of this group.")
    if mode == "me":
        cur.execute("""
            UPDATE group_messages
            SET deleted_for = array_append(COALESCE(deleted_for, '{}'), %s)
            WHERE id = %s AND group_id = %s
              AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
        """, (user_id, msg_id, group_id, user_id))
    else:
        cur.execute("SELECT created_by FROM groups WHERE id = %s", (group_id,))
        grp = cur.fetchone()
        is_creator = grp and grp["created_by"] == user_id
        if is_creator:
            cur.execute("DELETE FROM group_messages WHERE id = %s AND group_id = %s", (msg_id, group_id))
        else:
            cur.execute(
                "DELETE FROM group_messages WHERE id = %s AND group_id = %s AND sender_id = %s",
                (msg_id, group_id, user_id)
            )
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "deleted", "mode": mode}


@app.delete("/api/groups/{group_id}/messages")
def clear_group_messages(group_id: int, user_id: int, mode: str = "me"):
    conn = get_db()
    cur = conn.cursor()
    if not is_group_member(cur, group_id, user_id):
        cur.close()
        conn.close()
        raise HTTPException(status_code=403, detail="Not a member of this group.")
    if mode == "everyone":
        cur.execute("SELECT created_by FROM groups WHERE id = %s", (group_id,))
        grp = cur.fetchone()
        if not grp or grp["created_by"] != user_id:
            cur.close()
            conn.close()
            raise HTTPException(status_code=403, detail="Only the group creator can clear messages for everyone.")
        cur.execute("DELETE FROM group_messages WHERE group_id = %s", (group_id,))
    else:
        cur.execute("""
            UPDATE group_messages
            SET deleted_for = array_append(COALESCE(deleted_for, '{}'), %s)
            WHERE group_id = %s
              AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
        """, (user_id, group_id, user_id))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "cleared", "mode": mode}


@app.get("/api/jobs")
def list_jobs():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM jobs ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/jobs")
def add_job(payload: JobCreate):
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO jobs (title, company, location, job_type, posted_by, proof_contact, apply_info, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *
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
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return dict(row)


@app.get("/api/collaborations")
def list_collabs():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM collaborations ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/collaborations")
def add_collab(payload: CollabCreate):
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO collaborations (title, owner_name, institution, category, description, skills_needed, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING *
    """, (
        payload.title.strip(),
        payload.owner_name.strip(),
        payload.institution.strip(),
        payload.category.strip(),
        payload.description.strip(),
        payload.skills_needed.strip(),
        now,
    ))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return dict(row)


@app.get("/api/feed")
def list_feed():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM feed_posts ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/feed")
def add_post(payload: PostCreate):
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO feed_posts (author_name, badge, content, created_at)
        VALUES (%s, %s, %s, %s)
        RETURNING *
    """, (
        payload.author_name.strip(),
        payload.badge.strip(),
        payload.content.strip(),
        now,
    ))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return dict(row)
