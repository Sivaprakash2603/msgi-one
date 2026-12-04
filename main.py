import os
import psycopg2
from psycopg2.extras import RealDictCursor
import urllib.request
import urllib.parse
import json
import re
import hashlib
from datetime import datetime
from typing import Optional, List
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="MSGI One — Alumni & Student Intelligence Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATABASE_URL = os.environ.get("DATABASE_URL")

CITY_COORDS = {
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
    "mumbai, india": (19.0760, 72.8777),
    "pune, india": (18.5204, 73.8567),
    "ahmedabad, india": (23.0225, 72.5714),
    "new delhi, india": (28.6139, 77.2090),
    "gurugram, india": (28.4595, 77.0266),
    "noida, india": (28.5355, 77.3910),
    "kolkata, india": (22.5726, 88.3639),
    "seattle, usa": (47.6062, -122.3321),
    "san francisco, usa": (37.7749, -122.4194),
    "san jose, usa": (37.3382, -121.8863),
    "new york, usa": (40.7128, -74.0060),
    "austin, usa": (30.2672, -97.7431),
    "dallas, usa": (32.7767, -96.7970),
    "chicago, usa": (41.8781, -87.6298),
    "boston, usa": (42.3601, -71.0589),
    "toronto, canada": (43.6532, -79.3832),
    "vancouver, canada": (49.2827, -123.1207),
    "london, uk": (51.5072, -0.1276),
    "dublin, ireland": (53.3498, -6.2603),
    "munich, germany": (48.1351, 11.5820),
    "berlin, germany": (52.5200, 13.4050),
    "stuttgart, germany": (48.7758, 9.1829),
    "paris, france": (48.8566, 2.3522),
    "amsterdam, netherlands": (52.3676, 4.9041),
    "zurich, switzerland": (47.3769, 8.5417),
    "dubai, uae": (25.2048, 55.2708),
    "abu dhabi, uae": (24.4539, 54.3773),
    "doha, qatar": (25.2854, 51.5310),
    "riyadh, saudi arabia": (24.7136, 46.6753),
    "singapore, singapore": (1.3521, 103.8198),
    "kuala lumpur, malaysia": (3.1390, 101.6869),
    "tokyo, japan": (35.6762, 139.6503),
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
        raise RuntimeError("DATABASE_URL environment variable is not set.")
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
            company TEXT DEFAULT '',
            designation TEXT DEFAULT '',
            industry_domain TEXT DEFAULT 'Software & IT',
            higher_studies TEXT DEFAULT '',
            is_entrepreneur INTEGER DEFAULT 0,
            city TEXT NOT NULL,
            mentor_available INTEGER DEFAULT 0,
            contact_visibility TEXT DEFAULT 'connections',
            privacy_consent INTEGER DEFAULT 1,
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
    alter_cols = [
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS photo_url TEXT DEFAULT ''",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS bio TEXT DEFAULT ''",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS skills TEXT DEFAULT ''",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS social_link TEXT DEFAULT ''",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS company TEXT DEFAULT ''",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS designation TEXT DEFAULT ''",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS industry_domain TEXT DEFAULT 'Software & IT'",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS higher_studies TEXT DEFAULT ''",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS is_entrepreneur INTEGER DEFAULT 0",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS contact_visibility TEXT DEFAULT 'connections'",
        "ALTER TABLE members ADD COLUMN IF NOT EXISTS privacy_consent INTEGER DEFAULT 1",
    ]
    for stmt in alter_cols:
        cur.execute(stmt)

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
            poster_id INTEGER DEFAULT 0,
            proof_contact TEXT NOT NULL,
            apply_info TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS poster_id INTEGER DEFAULT 0")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS collaborations (
            id SERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            owner_name TEXT NOT NULL,
            owner_id INTEGER DEFAULT 0,
            institution TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            skills_needed TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("ALTER TABLE collaborations ADD COLUMN IF NOT EXISTS owner_id INTEGER DEFAULT 0")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS feed_posts (
            id SERIAL PRIMARY KEY,
            author_name TEXT NOT NULL,
            author_id INTEGER DEFAULT 0,
            badge TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("ALTER TABLE feed_posts ADD COLUMN IF NOT EXISTS author_id INTEGER DEFAULT 0")
    conn.commit()
    cur.close()
    conn.close()


init_db()


def parse_company_designation(role_org: str, company: str = "", designation: str = ""):
    c = (company or "").strip()
    d = (designation or "").strip()
    ro = (role_org or "").strip()
    if (not c or not d) and " at " in ro.lower():
        parts = re.split(r"\s+at\s+", ro, maxsplit=1, flags=re.IGNORECASE)
        if not d:
            d = parts[0].strip()
        if not c and len(parts) > 1:
            c = parts[1].strip()
    if not d:
        d = ro
    if not c:
        c = "MSGI Campus" if "student" in ro.lower() or "b.tech" in ro.lower() else ro
    combined = ro if ro else (f"{d} at {c}" if c and d else d or c)
    return combined, c, d


class RegisterPayload(BaseModel):
    name: str
    institution: str
    department: str
    batch: str
    member_type: str
    role_org: str = ""
    company: Optional[str] = ""
    designation: Optional[str] = ""
    industry_domain: Optional[str] = "Software & IT"
    higher_studies: Optional[str] = ""
    is_entrepreneur: bool = False
    city: str
    mentor_available: bool = False
    contact_visibility: Optional[str] = "connections"
    privacy_consent: bool = True
    auth_provider: str
    auth_identifier: str
    password: str
    photo_url: Optional[str] = ""
    skills: Optional[str] = ""
    social_link: Optional[str] = ""


class ProfileUpdatePayload(BaseModel):
    name: str
    institution: str
    department: str
    batch: str
    member_type: str
    role_org: str = ""
    company: Optional[str] = ""
    designation: Optional[str] = ""
    industry_domain: Optional[str] = "Software & IT"
    higher_studies: Optional[str] = ""
    is_entrepreneur: bool = False
    city: str
    mentor_available: bool = False
    contact_visibility: Optional[str] = "connections"
    photo_url: Optional[str] = ""
    bio: Optional[str] = ""
    skills: Optional[str] = ""
    social_link: Optional[str] = ""


class LoginPayload(BaseModel):
    auth_provider: str
    auth_identifier: str
    password: str


class ForgotPasswordPayload(BaseModel):
    auth_provider: str
    auth_identifier: str
    name: str
    institution: str
    new_password: str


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
    poster_id: int = 0
    proof_contact: str
    apply_info: str


class CollabCreate(BaseModel):
    title: str
    owner_name: str
    owner_id: int = 0
    institution: str
    category: str
    description: str
    skills_needed: str


class PostCreate(BaseModel):
    author_name: str
    author_id: int = 0
    badge: str
    content: str


def sanitize_member(row) -> dict:
    d = dict(row)
    d.pop("password_hash", None)
    raw_id = d.pop("auth_identifier", "")
    vis = d.get("contact_visibility") or "connections"
    if vis == "public":
        d["public_contact"] = raw_id
    else:
        if "@" in raw_id:
            user_part, dom = raw_id.split("@", 1)
            masked = (user_part[:2] + "***@" + dom) if len(user_part) > 2 else ("***@" + dom)
            d["public_contact"] = masked
        else:
            d["public_contact"] = "Protected (Connect to view)"
    d["photo_url"] = d.get("photo_url") or ""
    d["bio"] = d.get("bio") or ""
    d["skills"] = d.get("skills") or ""
    d["social_link"] = (d.get("social_link") or "").strip()
    ro, comp, desig = parse_company_designation(
        d.get("role_org", ""), d.get("company", ""), d.get("designation", "")
    )
    d["role_org"] = ro
    d["company"] = comp
    d["designation"] = desig
    d["industry_domain"] = d.get("industry_domain") or "Software & IT"
    d["higher_studies"] = d.get("higher_studies") or ""
    d["is_entrepreneur"] = int(d.get("is_entrepreneur") or 0)
    d["contact_visibility"] = vis
    d["privacy_consent"] = int(d.get("privacy_consent") if d.get("privacy_consent") is not None else 1)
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
  <title>MSGI One — Alumni Network</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    :root {
      --navy: #0a1931;
      --gold: #f5a623;
      --gold-dark: #c98004;
      --bg: #f4f6fa;
      --text: #0f172a;
      --muted: #64748b;
      --green: #16a34a;
      --blue: #0284c7;
      --purple: #7c3aed;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background: var(--bg); color: var(--text); }

    /* AUTH SCREEN */
    .auth-screen {
      min-height: 100vh;
      background: linear-gradient(160deg, #061021 0%, #0d2244 55%, #132f5e 100%);
      display: flex; align-items: center; justify-content: center; padding: 16px;
    }
    .auth-card {
      background: #fff; width: 100%; max-width: 440px;
      border-radius: 22px; padding: 24px 20px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.35);
      max-height: 94vh; overflow-y: auto;
    }
    .auth-header { text-align: center; margin-bottom: 16px; }
    .auth-logo {
      width: 60px; height: 60px; border-radius: 16px;
      background: #0a1931; border: 2.5px solid var(--gold);
      display: inline-grid; place-items: center; margin-bottom: 8px;
      cursor: pointer; transition: transform 0.15s ease;
    }
    .auth-logo:hover { transform: scale(1.05); }
    .auth-header h1 { font-size: 21px; color: var(--navy); font-weight: 800; cursor: pointer; }
    .auth-header p { font-size: 12.5px; color: var(--muted); margin-top: 3px; }

    .auth-tabs {
      display: grid; grid-template-columns: 1fr 1fr;
      background: #eef2f8; border-radius: 12px; padding: 4px; margin-bottom: 14px;
    }
    .auth-tab {
      border: none; background: none; padding: 9px 6px;
      font-size: 12.5px; font-weight: 800; color: var(--muted);
      border-radius: 9px; cursor: pointer;
    }
    .auth-tab.active { background: #fff; color: var(--navy); box-shadow: 0 2px 8px rgba(0,0,0,0.08); }

    .provider-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 14px; }
    .provider-btn {
      border: 1.5px solid #cbd5e1; background: #fff; border-radius: 12px;
      padding: 9px 6px; font-size: 12px; font-weight: 800; color: var(--navy);
      cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 3px;
    }
    .provider-btn.selected { border-color: var(--navy); background: #fef3c7; }

    .form-grid { display: grid; gap: 10px; }
    .row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
    input, select, textarea {
      width: 100%; padding: 11px 12px; border-radius: 11px;
      border: 1px solid #cbd5e1; font-size: 13.5px; background: #fff; color: var(--text);
    }
    input:focus, select:focus, textarea:focus { outline: none; border-color: var(--gold); box-shadow: 0 0 0 3px rgba(245,166,35,0.16); }
    .btn-primary {
      width: 100%; padding: 12px; border-radius: 12px; border: none;
      background: var(--gold); color: var(--navy); font-weight: 800; font-size: 14px; cursor: pointer;
    }
    .error-msg { color: #dc2626; background: #fef2f2; border: 1px solid #fecaca; padding: 8px 10px; border-radius: 9px; font-size: 12px; font-weight: 700; display: none; }
    .forgot-link-row { display: flex; justify-content: flex-end; }
    .forgot-link-btn { background: none; border: none; color: #1d4ed8; font-size: 12px; font-weight: 800; cursor: pointer; text-decoration: underline; }
    .back-link-btn { background: #f1f5f9; border: 1px solid #cbd5e1; color: var(--navy); font-size: 12px; font-weight: 800; padding: 9px; border-radius: 10px; cursor: pointer; text-align: center; }

    /* CLEAN COMPACT HEADER */
    .app-shell { padding-bottom: 82px; }
    .hero { background: linear-gradient(165deg, #071326 0%, #0f254a 100%); color: #fff; padding: 14px 16px 16px; }
    .topbar { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .brand { display: flex; align-items: center; gap: 10px; cursor: pointer; }
    .logo {
      width: 40px; height: 40px; border-radius: 11px;
      background: #0a1931; border: 2px solid var(--gold);
      display: grid; place-items: center;
      transition: transform 0.15s ease;
    }
    .brand:hover .logo { transform: scale(1.05); }
    .brand-title { font-weight: 800; font-size: 16px; line-height: 1.1; }
    .topbar-actions { display: flex; align-items: center; gap: 6px; }
    .btn-profile-top {
      display: inline-flex; align-items: center; gap: 6px;
      background: rgba(245, 166, 35, 0.18); color: #ffd166;
      border: 1px solid rgba(245, 166, 35, 0.45);
      border-radius: 10px; padding: 5px 10px 5px 6px;
      font-size: 11.5px; font-weight: 800; cursor: pointer;
    }
    .top-mini-avatar {
      width: 22px; height: 22px; border-radius: 50%;
      background: var(--gold); color: var(--navy);
      display: grid; place-items: center; font-size: 10px; font-weight: 900; overflow: hidden;
    }
    .top-mini-avatar img { width: 100%; height: 100%; object-fit: cover; }
    .btn-logout { background: rgba(255,255,255,0.12); color: #fff; border: 1px solid rgba(255,255,255,0.22); border-radius: 10px; padding: 7px 10px; font-size: 11.5px; font-weight: 700; cursor: pointer; }
    .btn-gold { background: var(--gold); color: var(--navy); border: none; border-radius: 10px; padding: 8px 13px; font-weight: 800; font-size: 12px; cursor: pointer; }
    .btn-navy { background: var(--navy); color: #fff; border: none; border-radius: 10px; padding: 8px 13px; font-weight: 700; font-size: 12px; cursor: pointer; }
    .btn-outline { background: #fff; color: var(--navy); border: 1px solid #cbd5e1; border-radius: 10px; padding: 8px 11px; font-weight: 700; font-size: 12px; cursor: pointer; }
    .btn-danger-sm { background: #dc2626; color: #fff; border: none; border-radius: 8px; padding: 5px 8px; font-size: 10.5px; font-weight: 700; cursor: pointer; }
    .btn-leave-sm { background: rgba(255,255,255,0.14); color: #fecaca; border: 1px solid rgba(254,202,202,0.4); border-radius: 8px; padding: 5px 8px; font-size: 10.5px; font-weight: 700; cursor: pointer; }

    .container { max-width: 980px; margin: 0 auto; padding: 14px; }

    /* PROGRESSIVE SEARCH BAR + COLLAPSIBLE FILTER DRAWER */
    .search-shell {
      background: #fff;
      border-radius: 16px;
      padding: 10px;
      box-shadow: 0 4px 18px rgba(10, 25, 49, 0.07);
      border: 1.5px solid #e2e8f0;
      margin-bottom: 14px;
    }
    .search-main-row {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .search-input-wrap {
      position: relative;
      flex: 1;
      display: flex;
      align-items: center;
    }
    .search-icon {
      position: absolute;
      left: 13px;
      font-size: 15px;
      color: var(--muted);
      pointer-events: none;
    }
    .search-main-input {
      width: 100%;
      padding: 12px 36px 12px 38px;
      border-radius: 12px;
      border: 1.5px solid #cbd5e1;
      font-size: 14px;
      background: #f8fafc;
      transition: all 0.15s ease;
    }
    .search-main-input:focus {
      background: #fff;
      border-color: var(--navy);
      box-shadow: 0 0 0 3px rgba(10, 25, 49, 0.08);
    }
    .clear-search-x {
      position: absolute;
      right: 10px;
      background: #e2e8f0;
      border: none;
      color: var(--navy);
      width: 22px;
      height: 22px;
      border-radius: 50%;
      font-size: 11px;
      font-weight: 900;
      cursor: pointer;
      display: none;
    }
    .filter-toggle-btn {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 12px 14px;
      border-radius: 12px;
      border: 1.5px solid #cbd5e1;
      background: #fff;
      color: var(--navy);
      font-size: 13px;
      font-weight: 800;
      cursor: pointer;
      white-space: nowrap;
      flex-shrink: 0;
    }
    .filter-toggle-btn.open, .filter-toggle-btn.has-filters {
      background: var(--navy);
      color: #fff;
      border-color: var(--navy);
    }
    .filter-count-pill {
      background: var(--gold);
      color: var(--navy);
      font-size: 11px;
      font-weight: 900;
      padding: 1px 6px;
      border-radius: 999px;
    }

    /* HIDDEN BY DEFAULT — OPENS ONLY WHEN CLICKED */
    .filter-drawer {
      margin-top: 12px;
      padding-top: 12px;
      border-top: 1px solid #e2e8f0;
      display: grid;
      gap: 11px;
    }
    .drawer-header-bar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }
    .logic-switch {
      display: inline-flex;
      background: #eef2f8;
      border-radius: 10px;
      padding: 3px;
    }
    .logic-btn {
      border: none;
      background: none;
      padding: 6px 10px;
      border-radius: 8px;
      font-size: 11.5px;
      font-weight: 800;
      color: var(--muted);
      cursor: pointer;
    }
    .logic-btn.active { background: var(--navy); color: #fff; }

    .filter-grid-clean {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
      gap: 8px;
    }
    .toggle-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 7px;
      align-items: center;
    }
    .toggle-chip {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      background: #f8fafc;
      border: 1.5px solid #cbd5e1;
      border-radius: 999px;
      padding: 6px 12px;
      font-size: 12px;
      font-weight: 700;
      color: var(--navy);
      cursor: pointer;
    }
    .toggle-chip.active {
      background: #fef3c7;
      border-color: var(--gold-dark);
      color: #78350f;
    }
    .drawer-footer-bar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding-top: 8px;
      border-top: 1px dashed #e2e8f0;
    }

    .active-chips-row {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
      margin-top: 9px;
    }
    .active-filter-chip {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      background: #e0f2fe;
      color: #075985;
      border: 1px solid #bae6fd;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 11px;
      font-weight: 700;
    }
    .active-filter-chip button {
      background: none;
      border: none;
      color: #0369a1;
      font-weight: 900;
      cursor: pointer;
      font-size: 12px;
    }

    .clean-count-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 10px;
      padding: 0 4px;
      font-size: 12.5px;
      color: var(--muted);
    }

    /* CLEAN ALUMNI CARDS */
    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(305px, 1fr)); gap: 12px; }
    .grid-single { display: grid; gap: 11px; }
    .card { background: #fff; border-radius: 15px; padding: 15px; box-shadow: 0 2px 10px rgba(10, 25, 49, 0.04); border: 1px solid #e2e8f0; display: flex; flex-direction: column; justify-content: space-between; }
    .card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
    .avatar {
      width: 46px; height: 46px; border-radius: 12px;
      background: var(--navy); color: #fff; font-weight: 800;
      display: grid; place-items: center; font-size: 14px;
      flex-shrink: 0; overflow: hidden; cursor: pointer;
    }
    .avatar img { width: 100%; height: 100%; object-fit: cover; }
    .member-info { flex: 1; min-width: 0; }
    .member-name { font-size: 15.5px; font-weight: 800; color: var(--navy); cursor: pointer; }
    .member-name:hover { text-decoration: underline; }
    .member-sub { font-size: 12px; font-weight: 700; color: var(--gold-dark); margin-top: 2px; }
    .role-pill { font-size: 10.5px; font-weight: 800; padding: 4px 9px; border-radius: 999px; background: #fef3c7; color: #92400e; white-space: nowrap; }
    .role-pill.alumni { background: #e0f2fe; color: #075985; }
    .role-pill.job { background: #dcfce7; color: #166534; }

    .meta { margin-top: 10px; font-size: 13px; color: var(--muted); display: grid; gap: 4px; }
    .meta strong { color: var(--text); }
    .social-badge-link {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      color: #0284c7;
      font-weight: 700;
      font-size: 12px;
      text-decoration: none;
      margin-top: 2px;
    }
    .social-badge-link:hover { text-decoration: underline; }

    .card-footer { margin-top: 12px; padding-top: 10px; border-top: 1px solid #f1f5f9; display: flex; justify-content: space-between; align-items: center; font-size: 12px; gap: 8px; }
    .mentor-tag { color: var(--green); font-weight: 700; }

    .connect-btn { background: var(--navy); color: #fff; border: none; border-radius: 10px; padding: 7px 13px; font-size: 12px; font-weight: 700; cursor: pointer; }
    .connect-btn.pending { background: #e2e8f0; color: #475569; cursor: default; }
    .connect-btn.accepted { background: var(--green); color: #fff; }
    .btn-accept { background: var(--green); color: #fff; border: none; border-radius: 10px; padding: 7px 11px; font-size: 12px; font-weight: 700; cursor: pointer; }
    .btn-decline { background: #fee2e2; color: #b91c1c; border: none; border-radius: 10px; padding: 7px 10px; font-size: 12px; font-weight: 700; cursor: pointer; }

    /* ANALYTICS BARS */
    .bar-row { margin-bottom: 9px; }
    .bar-label { display: flex; justify-content: space-between; font-size: 12px; font-weight: 700; margin-bottom: 4px; color: var(--navy); }
    .bar-track { height: 9px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }
    .bar-fill { height: 100%; background: linear-gradient(90deg, var(--navy) 0%, var(--gold) 100%); border-radius: 999px; }

    /* PROFILE PICKER & DETAILS */
    .photo-picker-box { display: flex; align-items: center; gap: 12px; background: #f8fafc; border: 1.5px dashed #cbd5e1; border-radius: 13px; padding: 10px 12px; }
    .photo-preview-circle { width: 58px; height: 58px; border-radius: 50%; background: var(--navy); color: #fff; font-weight: 800; font-size: 17px; display: grid; place-items: center; overflow: hidden; flex-shrink: 0; border: 2.5px solid var(--gold); }
    .photo-preview-circle img { width: 100%; height: 100%; object-fit: cover; }
    .photo-upload-controls { display: grid; gap: 5px; flex: 1; }
    .btn-upload-photo { display: inline-block; background: var(--navy); color: #fff; padding: 7px 11px; border-radius: 9px; font-size: 12px; font-weight: 700; cursor: pointer; text-align: center; }
    .btn-remove-photo { background: none; border: none; color: #dc2626; font-size: 11.5px; font-weight: 700; cursor: pointer; text-align: left; }
    .profile-hero-card { text-align: center; padding: 10px 6px 12px; border-bottom: 1px solid #eef2f8; margin-bottom: 12px; }
    .profile-big-avatar { width: 82px; height: 82px; border-radius: 50%; background: var(--navy); color: #fff; font-size: 26px; font-weight: 900; display: inline-grid; place-items: center; overflow: hidden; border: 3px solid var(--gold); margin-bottom: 8px; }
    .profile-big-avatar img { width: 100%; height: 100%; object-fit: cover; }
    .profile-detail-list { display: grid; gap: 7px; font-size: 13px; }
    .profile-detail-row { background: #f8fafc; border: 1px solid #e6ecf5; border-radius: 10px; padding: 8px 11px; }
    .profile-detail-label { font-size: 10.5px; font-weight: 800; color: var(--muted); text-transform: uppercase; }
    .profile-detail-val { font-size: 13px; font-weight: 700; color: var(--navy); margin-top: 2px; word-break: break-word; }

    #worldMap { width: 100%; height: 380px; border-radius: 14px; border: 1px solid #dbe4f0; z-index: 1; margin-bottom: 14px; }
    .banner { background: #fff; padding: 11px 13px; border-radius: 13px; margin-bottom: 12px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; border: 1px solid #e2e8f0; }

    /* SUB-SWITCHERS */
    .sub-switch { display: grid; grid-template-columns: 1fr 1fr; background: #e2e8f0; border-radius: 12px; padding: 4px; margin-bottom: 12px; }
    .sub-switch-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; background: #e2e8f0; border-radius: 12px; padding: 4px; margin-bottom: 12px; }
    .sub-btn { border: none; background: none; padding: 9px 6px; font-size: 12px; font-weight: 800; color: var(--muted); border-radius: 9px; cursor: pointer; }
    .sub-btn.active { background: #fff; color: var(--navy); box-shadow: 0 2px 6px rgba(0,0,0,0.08); }

    /* CHAT */
    .chat-layout { display: grid; gap: 11px; }
    .chat-contacts { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 4px; align-items: center; }
    .contact-chip { background: #fff; border: 1px solid #cbd5e1; border-radius: 999px; padding: 7px 13px; font-size: 12px; font-weight: 700; color: var(--navy); cursor: pointer; white-space: nowrap; }
    .contact-chip.active { background: var(--navy); color: #fff; border-color: var(--navy); }
    .chat-box { background: #fff; border-radius: 14px; border: 1px solid #dbe4f0; overflow: hidden; display: flex; flex-direction: column; height: 390px; }
    .chat-header { background: var(--navy); color: #fff; padding: 11px 14px; font-size: 13px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .chat-messages { flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 9px; background: #f8fafc; }
    .msg-bubble { max-width: 82%; padding: 9px 12px; border-radius: 13px; font-size: 13px; line-height: 1.4; background: #fff; border: 1px solid #e2e8f0; align-self: flex-start; }
    .msg-bubble.mine { background: #fef3c7; border-color: #fcd34d; align-self: flex-end; }
    .msg-meta { font-size: 11px; font-weight: 700; color: var(--navy); margin-bottom: 3px; display: flex; justify-content: space-between; align-items: center; gap: 10px; }
    .msg-del-btn { background: none; border: none; color: #b91c1c; font-size: 12px; cursor: pointer; }
    .chat-compose { padding: 10px; background: #fff; border-top: 1px solid #e2e8f0; display: flex; gap: 7px; }

    .member-pick-list { max-height: 170px; overflow-y: auto; border: 1px solid #d8e0ec; border-radius: 11px; padding: 8px; display: grid; gap: 7px; background: #f8fafc; }
    .member-pick-item { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; }
    .member-pick-item input { width: auto; }

    /* CLEAN 4-TAB BOTTOM NAVIGATION */
    .bottom-nav { position: fixed; bottom: 0; left: 0; right: 0; background: #fff; border-top: 1px solid #e2e8f0; display: grid; grid-template-columns: repeat(4, 1fr); padding: 7px 6px; z-index: 999; }
    .nav-btn { position: relative; background: none; border: none; padding: 9px 4px; font-size: 11.5px; font-weight: 800; color: var(--muted); cursor: pointer; border-radius: 10px; }
    .nav-btn.active { color: var(--navy); background: #fef3c7; }
    .badge-dot { background: #dc2626; color: #fff; font-size: 9px; padding: 1px 5px; border-radius: 999px; margin-left: 3px; }

    /* MODALS */
    .modal-backdrop { position: fixed; inset: 0; background: rgba(7, 19, 38, 0.72); display: none; place-items: center; padding: 16px; z-index: 2000; }
    .modal-backdrop.open { display: grid; }
    .modal { background: #fff; width: 100%; max-width: 470px; border-radius: 16px; padding: 18px; max-height: 90vh; overflow-y: auto; }
    .modal h2 { font-size: 17px; margin-bottom: 10px; color: var(--navy); }
    .checkbox-row { display: flex; align-items: center; gap: 8px; font-size: 12.5px; font-weight: 600; }
    .checkbox-row input { width: auto; }
    .modal-actions { display: flex; gap: 9px; margin-top: 13px; }
    .btn-cancel { flex: 1; padding: 10px; border-radius: 11px; border: 1px solid #cbd5e1; background: #fff; font-weight: 700; cursor: pointer; }
    .btn-save { flex: 2; padding: 10px; border-radius: 11px; border: none; background: var(--gold); color: var(--navy); font-weight: 800; cursor: pointer; }
    .del-choice-btn { width: 100%; padding: 12px; border-radius: 11px; border: 1px solid #e2e8f0; background: #f8fafc; color: var(--navy); font-weight: 800; font-size: 13.5px; cursor: pointer; text-align: center; }
    .del-choice-btn.everyone { background: #fef2f2; border-color: #fecaca; color: #dc2626; }

    /* BRAND SPLASH MODAL (MSGI ONE — CONNECT • LEARN • GROW) */
    .brand-splash-card {
      background: linear-gradient(160deg, #061021 0%, #0d2244 60%, #132f5e 100%);
      border: 2.5px solid var(--gold);
      border-radius: 26px;
      padding: 36px 26px;
      text-align: center;
      color: #fff;
      width: 100%;
      max-width: 380px;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
      animation: popIn 0.22s ease-out;
    }
    @keyframes popIn {
      from { transform: scale(0.9); opacity: 0; }
      to { transform: scale(1); opacity: 1; }
    }
    .brand-splash-logo {
      width: 106px;
      height: 106px;
      border-radius: 26px;
      background: #0a1931;
      border: 3px solid var(--gold);
      display: inline-grid;
      place-items: center;
      margin-bottom: 16px;
      box-shadow: 0 10px 28px rgba(245, 166, 35, 0.28);
    }
    .brand-splash-title {
      font-size: 28px;
      font-weight: 900;
      color: #fff;
      letter-spacing: 0.5px;
    }
    .brand-splash-tagline {
      margin-top: 10px;
      font-size: 16px;
      font-weight: 800;
      color: var(--gold);
      letter-spacing: 1.8px;
      text-transform: uppercase;
    }
    .brand-splash-sub {
      margin-top: 8px;
      font-size: 12px;
      color: #cbd5e1;
    }

    .hidden { display: none !important; }
  </style>
</head>
<body>

  <!-- AUTHENTICATION SCREEN -->
  <div class="auth-screen" id="authScreen">
    <div class="auth-card">
      <div class="auth-header">
        <div class="auth-logo" onclick="openBrandSplash()" title="Click to view MSGI One">
          <svg width="46" height="46" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M32 5L54 14V31C54 44.5 44.6 55.8 32 59C19.4 55.8 10 44.5 10 31V14L32 5Z" fill="#0F254A" stroke="#F5A623" stroke-width="2.5"/>
            <text x="32" y="40" text-anchor="middle" fill="#F5A623" font-family="Arial, sans-serif" font-weight="900" font-size="19">M1</text>
            <text x="32" y="50" text-anchor="middle" fill="#FFFFFF" font-family="Arial, sans-serif" font-weight="700" font-size="6.5" letter-spacing="1.4">MSGI ONE</text>
          </svg>
        </div>
        <h1 onclick="openBrandSplash()">MSGI One</h1>
        <p>MSEC • MSSM • MCW • IIET Alumni Network</p>
      </div>

      <div class="auth-tabs" id="authTabsBar">
        <button class="auth-tab active" id="tabBtnSignIn" onclick="switchAuthMode('signin')">Sign In</button>
        <button class="auth-tab" id="tabBtnRegister" onclick="switchAuthMode('register')">Create Account</button>
      </div>

      <div class="provider-grid" id="providerGridBar">
        <button type="button" class="provider-btn selected" id="provGmail" onclick="selectProvider('Gmail')">
          <span>✉️</span><span>Gmail</span>
        </button>
        <button type="button" class="provider-btn" id="provGitHub" onclick="selectProvider('GitHub')">
          <span>💻</span><span>GitHub</span>
        </button>
        <button type="button" class="provider-btn" id="provApple" onclick="selectProvider('Apple ID')">
          <span></span><span>Apple ID</span>
        </button>
      </div>

      <form class="form-grid" id="signInForm" onsubmit="handleLogin(event)">
        <input id="loginId" placeholder="Enter your Gmail (e.g., arjun.kumar@gmail.com)" required />
        <input id="loginPassword" type="password" maxlength="6" pattern="[A-Za-z0-9]{6}" placeholder="6-character password" required />
        <div class="forgot-link-row">
          <button type="button" class="forgot-link-btn" onclick="openForgotPasswordPage()">Forgot Password?</button>
        </div>
        <div class="error-msg" id="loginError"></div>
        <button type="submit" class="btn-primary">Sign In →</button>
      </form>

      <form class="form-grid hidden" id="forgotPasswordForm" onsubmit="handleForgotPasswordReset(event)">
        <input id="forgotIdInput" placeholder="Enter your registered ID" required />
        <input id="forgotNameInput" placeholder="Registered Full Name" required />
        <select id="forgotInstInput">
          <option value="MSEC">MSEC</option>
          <option value="MSSM">MSSM</option>
          <option value="MCW">MCW</option>
          <option value="IIET">IIET</option>
        </select>
        <input id="forgotNewPassword" type="password" maxlength="6" pattern="[A-Za-z0-9]{6}" placeholder="New 6-character password" required />
        <div class="error-msg" id="forgotError"></div>
        <button type="submit" class="btn-primary">Update Password & Sign In →</button>
        <button type="button" class="back-link-btn" onclick="closeForgotPasswordPage()">← Back to Sign In</button>
      </form>

      <form class="form-grid hidden" id="registerForm" onsubmit="handleRegister(event)">
        <div class="photo-picker-box">
          <div class="photo-preview-circle" id="regPhotoPreview">📷</div>
          <div class="photo-upload-controls">
            <label class="btn-upload-photo">
              + Upload Photo (Optional)
              <input type="file" id="regPhotoFile" accept="image/*" class="hidden" onchange="handlePhotoFileSelect(event, 'reg')" />
            </label>
            <button type="button" id="regRemovePhotoBtn" class="btn-remove-photo hidden" onclick="clearSelectedPhoto('reg')">Remove photo</button>
          </div>
        </div>

        <input id="regId" placeholder="Enter your Gmail (e.g., arjun.kumar@gmail.com)" required />
        <input id="regPassword" type="password" maxlength="6" pattern="[A-Za-z0-9]{6}" placeholder="Create 6-character password" required />
        <input id="regName" placeholder="Full Name" required />

        <div class="row-2">
          <select id="regInst" onchange="updateRegDepartments()">
            <option value="MSEC">MSEC</option>
            <option value="MSSM">MSSM</option>
            <option value="MCW">MCW</option>
            <option value="IIET">IIET</option>
          </select>
          <select id="regDept"></select>
        </div>

        <div class="row-2">
          <input id="regBatch" placeholder="Batch Year (e.g., 2024)" required />
          <select id="regType">
            <option value="Alumni">Alumni</option>
            <option value="Student">Student</option>
          </select>
        </div>

        <div class="row-2">
          <input id="regDesignation" placeholder="Role / Designation" required />
          <input id="regCompany" placeholder="Company / Campus" required />
        </div>

        <div class="row-2">
          <select id="regDomain">
            <option value="Software & IT">Software & IT</option>
            <option value="AI & Data Science">AI & Data Science</option>
            <option value="Core Electronics & Embedded">Core Electronics & Embedded</option>
            <option value="Core Mechanical & Manufacturing">Core Mechanical & Manufacturing</option>
            <option value="Civil & Infrastructure">Civil & Infrastructure</option>
            <option value="Finance & FinTech">Finance & FinTech</option>
            <option value="Management & Consulting">Management & Consulting</option>
            <option value="Healthcare & Biotech">Healthcare & Biotech</option>
            <option value="Higher Education & Research">Higher Education & Research</option>
          </select>
          <input id="regCity" list="citySuggestions" placeholder="City (e.g., Chennai, India)" required />
        </div>

        <input id="regSkills" placeholder="Skills (e.g., Python, C, React)" />
        <input id="regSocial" placeholder="LinkedIn / GitHub URL (Publicly Visible)" />
        <input id="regHigherStudies" placeholder="Higher Studies (Optional: e.g., MS / MBA)" />

        <div class="row-2">
          <label class="checkbox-row"><input type="checkbox" id="regEntrepreneur" /> Founder</label>
          <label class="checkbox-row"><input type="checkbox" id="regMentor" /> Mentor</label>
        </div>

        <select id="regVisibility">
          <option value="connections">Privacy: Email/Login ID visible to Connections</option>
          <option value="public">Privacy: Email/Login ID visible to MSGI Members</option>
        </select>

        <datalist id="citySuggestions"></datalist>
        <div class="error-msg" id="registerError"></div>
        <button type="submit" class="btn-primary">Create Account →</button>
      </form>
    </div>
  </div>

  <!-- MAIN APPLICATION SHELL -->
  <div class="app-shell hidden" id="appShell">
    <header class="hero">
      <div class="topbar">
        <div class="brand" onclick="openBrandSplash()" title="Click to view MSGI One">
          <div class="logo">
            <svg width="32" height="32" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M32 5L54 14V31C54 44.5 44.6 55.8 32 59C19.4 55.8 10 44.5 10 31V14L32 5Z" fill="#0F254A" stroke="#F5A623" stroke-width="3"/>
              <text x="32" y="42" text-anchor="middle" fill="#F5A623" font-family="Arial, sans-serif" font-weight="900" font-size="22">M1</text>
            </svg>
          </div>
          <div>
            <div class="brand-title">MSGI One</div>
            <div id="headerUserSubtitle" style="font-size:11px;color:#cbd5e1;">MSEC • MSSM • MCW • IIET</div>
          </div>
        </div>
        <div class="topbar-actions">
          <button class="btn-profile-top" onclick="openMyProfileModal()">
            <span class="top-mini-avatar" id="topProfileAvatar">👤</span>
            <span>My Profile</span>
          </button>
          <button class="btn-logout" onclick="logoutUser()">Logout</button>
        </div>
      </div>
    </header>

    <main class="container">
      <!-- TAB 1: CLEAN DIRECTORY WITH PROGRESSIVE SEARCH & COLLAPSIBLE FILTER DRAWER -->
      <section id="tab-directory">
        <div class="search-shell">
          <div class="search-main-row">
            <div class="search-input-wrap">
              <span class="search-icon">🔍</span>
              <input
                type="text"
                id="searchInput"
                class="search-main-input"
                placeholder="Search alumni by name, company, skill, batch, or city..."
                onfocus="expandFilterDrawer()"
                oninput="onSearchInput()"
              />
              <button type="button" id="clearSearchBtn" class="clear-search-x" onclick="clearSearchText()">✕</button>
            </div>
            <button type="button" id="filterToggleBtn" class="filter-toggle-btn" onclick="toggleFilterDrawer()">
              <span>Filters</span>
              <span id="activeFilterBadge" class="filter-count-pill hidden">0</span>
              <span id="filterArrow">▾</span>
            </button>
          </div>

          <div class="active-chips-row hidden" id="activeFilterChips"></div>

          <div class="filter-drawer hidden" id="filterDrawer">
            <div class="drawer-header-bar">
              <div style="display:flex;align-items:center;gap:6px;">
                <span style="font-size:11.5px;font-weight:700;color:var(--muted);">Filter Mode:</span>
                <div class="logic-switch">
                  <button type="button" class="logic-btn active" id="logicAndBtn" onclick="setFilterLogic('AND')">Match ALL (AND)</button>
                  <button type="button" class="logic-btn" id="logicOrBtn" onclick="setFilterLogic('OR')">Match ANY (OR)</button>
                </div>
              </div>
              <div style="display:flex;align-items:center;gap:6px;">
                <button type="button" class="btn-outline" style="padding:6px 10px;font-size:11.5px;" onclick="resetAllFilters()">↺ Reset</button>
                <button type="button" class="btn-navy" style="padding:6px 10px;font-size:11.5px;" onclick="collapseFilterDrawer()">Hide ▲</button>
              </div>
            </div>

            <div class="filter-grid-clean">
              <select id="instFilter" onchange="onInstFilterChange()">
                <option value="">All Institutions</option>
                <option value="MSEC">MSEC</option>
                <option value="MSSM">MSSM</option>
                <option value="MCW">MCW</option>
                <option value="IIET">IIET</option>
              </select>
              <select id="deptFilter" onchange="renderDirectory()"></select>
              <select id="batchFilter" onchange="renderDirectory()">
                <option value="">All Batch / Years</option>
              </select>
              <select id="cityFilter" onchange="renderDirectory()">
                <option value="">All Locations</option>
              </select>
              <input type="text" id="companyFilter" list="companySuggestions" placeholder="Company (e.g., Zoho, Google)" oninput="renderDirectory()" />
              <input type="text" id="designationFilter" list="designationSuggestions" placeholder="Designation (e.g., Engineer)" oninput="renderDirectory()" />
              <select id="domainFilter" onchange="renderDirectory()">
                <option value="">All Industry Domains</option>
                <option value="Software & IT">Software & IT</option>
                <option value="AI & Data Science">AI & Data Science</option>
                <option value="Core Electronics & Embedded">Core Electronics & Embedded</option>
                <option value="Core Mechanical & Manufacturing">Core Mechanical & Manufacturing</option>
                <option value="Civil & Infrastructure">Civil & Infrastructure</option>
                <option value="Finance & FinTech">Finance & FinTech</option>
                <option value="Management & Consulting">Management & Consulting</option>
                <option value="Healthcare & Biotech">Healthcare & Biotech</option>
                <option value="Higher Education & Research">Higher Education & Research</option>
              </select>
              <input type="text" id="skillFilter" placeholder="Skills (e.g., Python, VLSI)" oninput="renderDirectory()" />
            </div>

            <datalist id="companySuggestions"></datalist>
            <datalist id="designationSuggestions"></datalist>

            <div class="toggle-pills">
              <button type="button" class="toggle-chip" id="chipAlumniOnly" onclick="toggleBooleanFilter('alumniOnly')">🎓 Alumni Only</button>
              <button type="button" class="toggle-chip" id="chipMentor" onclick="toggleBooleanFilter('mentor')">🤝 Mentors</button>
              <button type="button" class="toggle-chip" id="chipHigherStudies" onclick="toggleBooleanFilter('higherStudies')">📚 Higher Studies</button>
              <button type="button" class="toggle-chip" id="chipEntrepreneur" onclick="toggleBooleanFilter('entrepreneur')">🚀 Entrepreneurs</button>
            </div>

            <div class="drawer-footer-bar">
              <div style="display:flex;align-items:center;gap:6px;">
                <span style="font-size:11.5px;font-weight:700;color:var(--muted);">Sort:</span>
                <select id="sortSelect" style="width:auto;padding:6px 10px;font-size:12px;font-weight:700;" onchange="renderDirectory()">
                  <option value="newest">Recently Added</option>
                  <option value="name_asc">Name (A → Z)</option>
                  <option value="batch_desc">Batch (Newest)</option>
                  <option value="batch_asc">Batch (Oldest)</option>
                  <option value="company_asc">Company (A → Z)</option>
                </select>
              </div>
              <span id="querySpeedLabel" style="font-size:11px;color:var(--green);font-weight:700;"></span>
            </div>
          </div>
        </div>

        <div class="clean-count-bar">
          <span id="resultCountLabel">Showing 0 members</span>
          <button type="button" id="seedDemoBtn" class="btn-outline" style="padding:5px 10px;font-size:11px;" onclick="seedDemoRecords()">+ Load Sample Alumni</button>
        </div>

        <div class="grid" id="directoryList"></div>
      </section>

      <!-- TAB 2: INSIGHTS & ANALYTICS -->
      <section id="tab-analytics" class="hidden">
        <div class="banner">
          <span><strong>MSGI Alumni Insights & Outcomes</strong></span>
          <button class="btn-gold" onclick="refreshAll()">↻ Refresh</button>
        </div>
        <div class="grid" id="analyticsGrid"></div>
      </section>

      <!-- TAB 3: NETWORK (REQUESTS + 1-TO-1 CHAT + GROUPS) -->
      <section id="tab-network" class="hidden">
        <div class="sub-switch-3">
          <button class="sub-btn active" id="netBtnRequests" onclick="switchNetworkSub('requests')">Requests<span class="badge-dot hidden" id="reqSubBadge">0</span></button>
          <button class="sub-btn" id="netBtn1to1" onclick="switchNetworkSub('1to1')">1-to-1 Chat</button>
          <button class="sub-btn" id="netBtnGroup" onclick="switchNetworkSub('group')">Groups</button>
        </div>

        <div id="subpanel-requests" class="grid-single"></div>

        <div id="subpanel-1to1" class="chat-layout hidden">
          <div class="chat-contacts" id="chatContacts"></div>
          <div class="chat-box">
            <div class="chat-header">
              <span id="privateChatTitle">Select a connected member above</span>
              <button type="button" id="clearPrivateChatBtn" class="btn-danger-sm hidden" onclick="openClearDialog('private')">🗑️ Clear</button>
            </div>
            <div class="chat-messages" id="chatMessages"></div>
            <form class="chat-compose" onsubmit="sendPrivateMessage(event)">
              <input id="chatInput" placeholder="Write a message..." required disabled />
              <button type="submit" id="chatSendBtn" class="btn-gold" style="padding:0 16px;" disabled>Send</button>
            </form>
          </div>
        </div>

        <div id="subpanel-group" class="chat-layout hidden">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:12.5px;font-weight:700;color:var(--muted);">Your MSGI Groups</span>
            <button class="btn-gold" onclick="openCreateGroupModal()">+ New Group</button>
          </div>
          <div class="chat-contacts" id="groupChips"></div>
          <div class="chat-box">
            <div class="chat-header">
              <div style="min-width:0;flex:1;">
                <div id="groupChatTitle" style="font-weight:800;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">Select or create a group</div>
                <div id="groupChatSubtitle" style="font-size:11px;color:#cbd5e1;"></div>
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
      </section>

      <!-- TAB 4: EXPLORE (GLOBAL MAP + JOBS & PROJECTS) -->
      <section id="tab-explore" class="hidden">
        <div class="sub-switch">
          <button class="sub-btn active" id="expBtnJobs" onclick="switchExploreSub('jobs')">Jobs & Referrals</button>
          <button class="sub-btn" id="expBtnMap" onclick="switchExploreSub('map')">Global Alumni Map</button>
        </div>

        <div id="exppanel-jobs">
          <div class="banner">
            <span><strong>Referrals, Projects & Updates</strong></span>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn-gold" onclick="openModal('jobModal')">+ Post Job</button>
              <button class="btn-navy" onclick="openModal('collabModal')">+ Project</button>
              <button class="btn-outline" onclick="openModal('postModal')">+ Update</button>
            </div>
          </div>
          <div class="grid" id="jobsAndBuildList"></div>
        </div>

        <div id="exppanel-map" class="hidden">
          <div id="worldMap"></div>
        </div>
      </section>
    </main>

    <!-- CLEAN 4-TAB BOTTOM BAR -->
    <nav class="bottom-nav">
      <button class="nav-btn active" id="nav-directory" onclick="switchTab('directory')">Directory</button>
      <button class="nav-btn" id="nav-analytics" onclick="switchTab('analytics')">Insights</button>
      <button class="nav-btn" id="nav-network" onclick="switchTab('network')">Network<span class="badge-dot hidden" id="reqBadge">0</span></button>
      <button class="nav-btn" id="nav-explore" onclick="switchTab('explore')">Jobs & Map</button>
    </nav>
  </div>

  <!-- MY PROFILE EDIT MODAL -->
  <div class="modal-backdrop" id="myProfileModal">
    <div class="modal">
      <h2>Edit My Profile</h2>
      <form class="form-grid" onsubmit="saveMyProfile(event)">
        <div class="photo-picker-box">
          <div class="photo-preview-circle" id="editPhotoPreview">M1</div>
          <div class="photo-upload-controls">
            <label class="btn-upload-photo">
              📷 Change Profile Photo
              <input type="file" id="editPhotoFile" accept="image/*" class="hidden" onchange="handlePhotoFileSelect(event, 'edit')" />
            </label>
            <button type="button" id="editRemovePhotoBtn" class="btn-remove-photo hidden" onclick="clearSelectedPhoto('edit')">Remove photo</button>
          </div>
        </div>

        <input id="profName" placeholder="Full Name" required />
        <div class="row-2">
          <select id="profInst" onchange="updateProfileDepartments()">
            <option value="MSEC">MSEC</option>
            <option value="MSSM">MSSM</option>
            <option value="MCW">MCW</option>
            <option value="IIET">IIET</option>
          </select>
          <select id="profDept"></select>
        </div>

        <div class="row-2">
          <input id="profBatch" placeholder="Batch Year (e.g., 2024)" required />
          <select id="profType">
            <option value="Alumni">Alumni</option>
            <option value="Student">Student</option>
          </select>
        </div>

        <div class="row-2">
          <input id="profDesignation" placeholder="Role / Designation" required />
          <input id="profCompany" placeholder="Company / Organization" required />
        </div>

        <div class="row-2">
          <select id="profDomain">
            <option value="Software & IT">Software & IT</option>
            <option value="AI & Data Science">AI & Data Science</option>
            <option value="Core Electronics & Embedded">Core Electronics & Embedded</option>
            <option value="Core Mechanical & Manufacturing">Core Mechanical & Manufacturing</option>
            <option value="Civil & Infrastructure">Civil & Infrastructure</option>
            <option value="Finance & FinTech">Finance & FinTech</option>
            <option value="Management & Consulting">Management & Consulting</option>
            <option value="Healthcare & Biotech">Healthcare & Biotech</option>
            <option value="Higher Education & Research">Higher Education & Research</option>
          </select>
          <input id="profCity" list="citySuggestions" placeholder="City" required />
        </div>

        <input id="profSkills" placeholder="Skills (e.g., Python, Embedded, Cloud)" />
        <input id="profHigherStudies" placeholder="Higher Studies (Optional)" />
        <textarea id="profBio" rows="2" placeholder="About me"></textarea>
        <input id="profSocial" placeholder="LinkedIn / GitHub URL (Publicly Visible)" />

        <div class="row-2">
          <label class="checkbox-row"><input type="checkbox" id="profEntrepreneur" /> Founder</label>
          <label class="checkbox-row"><input type="checkbox" id="profMentor" /> Open to Mentorship</label>
        </div>

        <select id="profVisibility">
          <option value="connections">Privacy: Email/Login ID visible to Connections</option>
          <option value="public">Privacy: Email/Login ID visible to MSGI Members</option>
        </select>

        <div class="error-msg" id="profError"></div>
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('myProfileModal')">Close</button>
          <button type="submit" class="btn-save">Save ✓</button>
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

  <!-- DELETE / CLEAR CHAT MODAL -->
  <div class="modal-backdrop" id="deleteDialogModal">
    <div class="modal" style="max-width:360px;">
      <h2 id="deleteDialogTitle">Delete Message?</h2>
      <div class="form-grid">
        <button type="button" class="del-choice-btn" onclick="executeDeleteChoice('me')">Delete for Me</button>
        <button type="button" id="delEveryoneBtn" class="del-choice-btn everyone" onclick="executeDeleteChoice('everyone')">Delete for Everyone</button>
        <button type="button" class="btn-cancel" style="width:100%;" onclick="closeModal('deleteDialogModal')">Cancel</button>
      </div>
    </div>
  </div>

  <!-- CREATE GROUP MODAL -->
  <div class="modal-backdrop" id="createGroupModal">
    <div class="modal">
      <h2>Create New Group</h2>
      <form class="form-grid" onsubmit="createGroup(event)">
        <input id="gName" placeholder="Group Name" required />
        <input id="gDesc" placeholder="Topic / Purpose" />
        <div style="font-size:12px;font-weight:700;color:var(--navy);">Invite Connected Members:</div>
        <div class="member-pick-list" id="groupMemberChecklist"></div>
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('createGroupModal')">Cancel</button>
          <button type="submit" class="btn-save">Create Group</button>
        </div>
      </form>
    </div>
  </div>

  <!-- ADD GROUP MEMBER MODAL -->
  <div class="modal-backdrop" id="addMemberModal">
    <div class="modal">
      <h2>Invite Member to Group</h2>
      <form class="form-grid" onsubmit="addMemberToActiveGroup(event)">
        <select id="addMemberSelect" required></select>
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('addMemberModal')">Cancel</button>
          <button type="submit" class="btn-save">Send Invite</button>
        </div>
      </form>
    </div>
  </div>

  <!-- JOB MODAL -->
  <div class="modal-backdrop" id="jobModal">
    <div class="modal">
      <h2>Post Job / Alumni Referral</h2>
      <form class="form-grid" onsubmit="saveJob(event)">
        <input id="jTitle" placeholder="Job Role" required />
        <input id="jCompany" placeholder="Company Name" required />
        <input id="jLocation" list="citySuggestions" placeholder="Location" required />
        <select id="jType">
          <option value="Alumni Referral">Alumni Referral</option>
          <option value="Full-Time">Full-Time</option>
          <option value="Internship">Internship</option>
        </select>
        <input id="jApply" placeholder="Apply Link or Instructions" required />
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('jobModal')">Cancel</button>
          <button type="submit" class="btn-save">Publish Job</button>
        </div>
      </form>
    </div>
  </div>

  <!-- COLLABORATION MODAL -->
  <div class="modal-backdrop" id="collabModal">
    <div class="modal">
      <h2>Post Project</h2>
      <form class="form-grid" onsubmit="saveCollab(event)">
        <input id="cTitle" placeholder="Project Title" required />
        <input id="cCat" placeholder="Domain (e.g., IoT / AI / Web)" required />
        <textarea id="cDesc" rows="3" placeholder="Project details..." required></textarea>
        <input id="cSkills" placeholder="Skills needed" required />
        <div class="modal-actions">
          <button type="button" class="btn-cancel" onclick="closeModal('collabModal')">Cancel</button>
          <button type="submit" class="btn-save">Publish Project</button>
        </div>
      </form>
    </div>
  </div>

  <!-- POST MODAL -->
  <div class="modal-backdrop" id="postModal">
    <div class="modal">
      <h2>Share Update</h2>
      <form class="form-grid" onsubmit="savePost(event)">
        <select id="pBadge">
          <option value="Referral Alert">Referral Alert</option>
          <option value="Alumni Milestone">Alumni Milestone</option>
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

  <!-- MSGI ONE BRAND SPLASH MODAL -->
  <div class="modal-backdrop" id="brandSplashModal" onclick="closeModal('brandSplashModal')">
    <div class="brand-splash-card" onclick="event.stopPropagation()">
      <div class="brand-splash-logo">
        <svg width="78" height="78" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M32 5L54 14V31C54 44.5 44.6 55.8 32 59C19.4 55.8 10 44.5 10 31V14L32 5Z" fill="#0F254A" stroke="#F5A623" stroke-width="2.8"/>
          <text x="32" y="40" text-anchor="middle" fill="#F5A623" font-family="Arial, sans-serif" font-weight="900" font-size="20">M1</text>
          <text x="32" y="50" text-anchor="middle" fill="#FFFFFF" font-family="Arial, sans-serif" font-weight="700" font-size="6.5" letter-spacing="1.4">MSGI ONE</text>
        </svg>
      </div>
      <div class="brand-splash-title">MSGI One</div>
      <div class="brand-splash-tagline">Connect • Learn • Grow</div>
      <div class="brand-splash-sub">MSEC • MSSM • MCW • IIET Alumni Network</div>
      <button type="button" class="btn-primary" style="margin-top:22px;" onclick="closeModal('brandSplashModal')">Continue →</button>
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

    function formatSocialUrl(raw) {
      const val = (raw || '').trim();
      if (!val) return '';
      if (/^https?:\/\//i.test(val)) return val;
      if (val.toLowerCase().includes('linkedin.com') || val.toLowerCase().includes('github.com') || val.includes('.')) {
        return 'https://' + val.replace(/^\/+/, '');
      }
      return 'https://www.linkedin.com/in/' + val.replace(/^@+/, '');
    }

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
      document.getElementById('regDept').innerHTML = depts.map(d => `<option value="${d.value}">${d.label}</option>`).join('');
    }

    function updateProfileDepartments(selectedDept = '') {
      const inst = document.getElementById('profInst').value;
      const depts = INST_DEPARTMENTS[inst] || getAllUniqueDepartments();
      const sel = document.getElementById('profDept');
      sel.innerHTML = depts.map(d => `<option value="${d.value}">${d.label}</option>`).join('');
      if (selectedDept && depts.some(d => d.value === selectedDept)) sel.value = selectedDept;
    }

    function updateFilterDepartments() {
      const inst = document.getElementById('instFilter').value;
      const sel = document.getElementById('deptFilter');
      const prev = sel.value;
      const depts = inst ? (INST_DEPARTMENTS[inst] || []) : getAllUniqueDepartments();
      sel.innerHTML = `<option value="">${inst ? `All ${inst} Depts` : 'All Departments'}</option>` +
        depts.map(d => `<option value="${d.value}">${d.label}</option>`).join('');
      sel.value = depts.some(d => d.value === prev) ? prev : '';
    }

    function normalizeBatchCode(raw) {
      const cleaned = (raw || '').replace(/[^0-9]/g, '');
      if (!cleaned) return (raw || '').trim().toUpperCase();
      return cleaned.length >= 2 ? cleaned.slice(-2) : cleaned;
    }

    function normalizeBatchFullYear(raw) {
      const code = normalizeBatchCode(raw);
      if (/^\d{2}$/.test(code)) return parseInt('20' + code, 10);
      return 0;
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
          const label = /^\d{2}$/.test(code) ? `Batch 20${code}` : `Batch ${m.batch}`;
          mapByCode.set(code, label);
        }
      });
      const entries = Array.from(mapByCode.entries()).sort((a, b) => b[0].localeCompare(a[0]));
      const newKey = JSON.stringify(entries);
      if (newKey === lastBatchesKey) return;
      lastBatchesKey = newKey;
      sel.innerHTML = `<option value="">All Batches</option>` +
        entries.map(([code, label]) => `<option value="${code}">${label}</option>`).join('');
      sel.value = mapByCode.has(currentVal) ? currentVal : '';
    }

    function updateAutocompleteSuggestions() {
      const companies = Array.from(new Set(members.map(m => m.company).filter(Boolean))).sort();
      const designations = Array.from(new Set(members.map(m => m.designation).filter(Boolean))).sort();
      document.getElementById('companySuggestions').innerHTML = companies.map(c => `<option value="${c}">`).join('');
      document.getElementById('designationSuggestions').innerHTML = designations.map(d => `<option value="${d}">`).join('');
    }

    function onInstFilterChange() {
      updateFilterDepartments();
      renderDirectory();
    }

    let filterDrawerOpen = false;

    function expandFilterDrawer() {
      if (filterDrawerOpen) return;
      filterDrawerOpen = true;
      document.getElementById('filterDrawer').classList.remove('hidden');
      document.getElementById('filterToggleBtn').classList.add('open');
      document.getElementById('filterArrow').textContent = '▴';
    }

    function collapseFilterDrawer() {
      filterDrawerOpen = false;
      document.getElementById('filterDrawer').classList.add('hidden');
      document.getElementById('filterToggleBtn').classList.remove('open');
      document.getElementById('filterArrow').textContent = '▾';
    }

    function toggleFilterDrawer() {
      if (filterDrawerOpen) collapseFilterDrawer();
      else expandFilterDrawer();
    }

    function onSearchInput() {
      const val = document.getElementById('searchInput').value;
      document.getElementById('clearSearchBtn').style.display = val ? 'inline-block' : 'none';
      expandFilterDrawer();
      renderDirectory();
    }

    function clearSearchText() {
      document.getElementById('searchInput').value = '';
      document.getElementById('clearSearchBtn').style.display = 'none';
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
    let networkSub = 'requests';
    let exploreSub = 'jobs';
    let map = null;
    let markersLayer = null;
    let deleteTarget = null;
    let lastCitiesKey = '';
    let lastBatchesKey = '';
    let regPhotoDataUrl = '';
    let editPhotoDataUrl = '';

    let filterLogic = 'AND';
    let boolFilters = {
      alumniOnly: false,
      mentor: false,
      higherStudies: false,
      entrepreneur: false
    };

    function setFilterLogic(mode) {
      filterLogic = mode;
      document.getElementById('logicAndBtn').classList.toggle('active', mode === 'AND');
      document.getElementById('logicOrBtn').classList.toggle('active', mode === 'OR');
      renderDirectory();
    }

    function toggleBooleanFilter(key) {
      boolFilters[key] = !boolFilters[key];
      const mapBtn = {
        alumniOnly: 'chipAlumniOnly',
        mentor: 'chipMentor',
        higherStudies: 'chipHigherStudies',
        entrepreneur: 'chipEntrepreneur'
      };
      document.getElementById(mapBtn[key]).classList.toggle('active', boolFilters[key]);
      renderDirectory();
    }

    function resetAllFilters() {
      document.getElementById('searchInput').value = '';
      document.getElementById('clearSearchBtn').style.display = 'none';
      document.getElementById('instFilter').value = '';
      updateFilterDepartments();
      document.getElementById('batchFilter').value = '';
      document.getElementById('cityFilter').value = '';
      document.getElementById('companyFilter').value = '';
      document.getElementById('designationFilter').value = '';
      document.getElementById('domainFilter').value = '';
      document.getElementById('skillFilter').value = '';
      boolFilters = { alumniOnly: false, mentor: false, higherStudies: false, entrepreneur: false };
      ['chipAlumniOnly', 'chipMentor', 'chipHigherStudies', 'chipEntrepreneur'].forEach(id => {
        document.getElementById(id).classList.remove('active');
      });
      setFilterLogic('AND');
    }

    function clearSingleFilter(type) {
      if (type === 'search') clearSearchText();
      if (type === 'inst') { document.getElementById('instFilter').value = ''; updateFilterDepartments(); }
      if (type === 'dept') document.getElementById('deptFilter').value = '';
      if (type === 'batch') document.getElementById('batchFilter').value = '';
      if (type === 'city') document.getElementById('cityFilter').value = '';
      if (type === 'company') document.getElementById('companyFilter').value = '';
      if (type === 'designation') document.getElementById('designationFilter').value = '';
      if (type === 'domain') document.getElementById('domainFilter').value = '';
      if (type === 'skill') document.getElementById('skillFilter').value = '';
      if (type in boolFilters) toggleBooleanFilter(type);
      renderDirectory();
    }

    function compressImageToDataUrl(file, maxSize = 260) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = ev => {
          const img = new Image();
          img.onload = () => {
            const canvas = document.createElement('canvas');
            let w = img.width, h = img.height;
            if (w > h) { if (w > maxSize) { h = Math.round(h * maxSize / w); w = maxSize; } }
            else { if (h > maxSize) { w = Math.round(w * maxSize / h); h = maxSize; } }
            canvas.width = w; canvas.height = h;
            canvas.getContext('2d').drawImage(img, 0, 0, w, h);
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
        alert('Could not load selected image.');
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
      if (member && member.photo_url) return `<img src="${member.photo_url}" alt="${member.name}" />`;
      return member ? initials(member.name) : 'M1';
    }

    function openMyProfileModal() {
      if (!currentUser) return;
      document.getElementById('profError').style.display = 'none';
      document.getElementById('profName').value = currentUser.name || '';
      document.getElementById('profInst').value = currentUser.institution || 'MSEC';
      updateProfileDepartments(currentUser.department || '');
      document.getElementById('profBatch').value = currentUser.batch || '';
      document.getElementById('profType').value = currentUser.member_type || 'Alumni';
      document.getElementById('profDesignation').value = currentUser.designation || '';
      document.getElementById('profCompany').value = currentUser.company || '';
      document.getElementById('profDomain').value = currentUser.industry_domain || 'Software & IT';
      document.getElementById('profCity').value = currentUser.city || '';
      document.getElementById('profSkills').value = currentUser.skills || '';
      document.getElementById('profHigherStudies').value = currentUser.higher_studies || '';
      document.getElementById('profBio').value = currentUser.bio || '';
      document.getElementById('profSocial').value = currentUser.social_link || '';
      document.getElementById('profEntrepreneur').checked = Boolean(currentUser.is_entrepreneur);
      document.getElementById('profMentor').checked = Boolean(currentUser.mentor_available);
      document.getElementById('profVisibility').value = currentUser.contact_visibility || 'connections';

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
      const desig = document.getElementById('profDesignation').value.trim();
      const comp = document.getElementById('profCompany').value.trim();

      const res = await fetch(`/api/members/${currentUser.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: document.getElementById('profName').value,
          institution: document.getElementById('profInst').value,
          department: document.getElementById('profDept').value,
          batch: document.getElementById('profBatch').value,
          member_type: document.getElementById('profType').value,
          role_org: `${desig} at ${comp}`,
          company: comp,
          designation: desig,
          industry_domain: document.getElementById('profDomain').value,
          higher_studies: document.getElementById('profHigherStudies').value,
          is_entrepreneur: document.getElementById('profEntrepreneur').checked,
          city: document.getElementById('profCity').value,
          mentor_available: document.getElementById('profMentor').checked,
          contact_visibility: document.getElementById('profVisibility').value,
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
      const conn = getConnectionStatus(m.id);
      const canSeeContact = m.contact_visibility === 'public' || conn.status === 'accepted';
      const socialHref = formatSocialUrl(m.social_link);

      document.getElementById('memberDetailContent').innerHTML = `
        <div class="profile-hero-card">
          <div class="profile-big-avatar">${renderAvatarInner(m)}</div>
          <div style="font-size:18px;font-weight:800;color:var(--navy);">${m.name}</div>
          <div style="font-size:12.5px;font-weight:700;color:var(--gold-dark);margin-top:2px;">${m.institution} • ${m.member_type} • ${m.industry_domain}</div>
        </div>
        <div class="profile-detail-list">
          <div class="profile-detail-row">
            <div class="profile-detail-label">Role & Company</div>
            <div class="profile-detail-val">${m.designation} • ${m.company}</div>
          </div>
          <div class="profile-detail-row">
            <div class="profile-detail-label">Department & Batch</div>
            <div class="profile-detail-val">${deptFull} (${yearText})</div>
          </div>
          <div class="profile-detail-row">
            <div class="profile-detail-label">Location</div>
            <div class="profile-detail-val">${m.city}</div>
          </div>
          ${socialHref ? `
          <div class="profile-detail-row">
            <div class="profile-detail-label">LinkedIn / GitHub Profile</div>
            <div class="profile-detail-val"><a href="${socialHref}" target="_blank" rel="noopener noreferrer" style="color:#0284c7;text-decoration:underline;">🔗 ${m.social_link}</a></div>
          </div>` : ''}
          ${m.higher_studies ? `<div class="profile-detail-row"><div class="profile-detail-label">Higher Studies</div><div class="profile-detail-val">${m.higher_studies}</div></div>` : ''}
          ${m.skills ? `<div class="profile-detail-row"><div class="profile-detail-label">Skills</div><div class="profile-detail-val">${m.skills}</div></div>` : ''}
          <div class="profile-detail-row">
            <div class="profile-detail-label">Email / Login ID</div>
            <div class="profile-detail-val">${canSeeContact ? m.public_contact : '🔒 Protected (Connect to view)'}</div>
          </div>
          ${m.bio ? `<div class="profile-detail-row"><div class="profile-detail-label">About</div><div class="profile-detail-val" style="font-weight:500;">${m.bio}</div></div>` : ''}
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
      document.getElementById('signInForm').classList.add('hidden');
      document.getElementById('registerForm').classList.add('hidden');
      document.getElementById('forgotPasswordForm').classList.remove('hidden');
      const typedLogin = document.getElementById('loginId').value.trim();
      if (typedLogin) document.getElementById('forgotIdInput').value = typedLogin;
      document.getElementById('forgotError').style.display = 'none';
    }

    function closeForgotPasswordPage(restoreSignIn = true) {
      document.getElementById('forgotPasswordForm').classList.add('hidden');
      document.getElementById('authTabsBar').classList.remove('hidden');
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
      if (provider === 'GitHub') placeholder = 'Enter GitHub username or link';
      if (provider === 'Apple ID') placeholder = 'Enter your Apple ID email';

      document.getElementById('loginId').placeholder = placeholder;
      document.getElementById('regId').placeholder = placeholder;
      document.getElementById('forgotIdInput').placeholder = placeholder;
    }

    async function handleForgotPasswordReset(e) {
      e.preventDefault();
      const err = document.getElementById('forgotError');
      err.style.display = 'none';
      const res = await fetch('/api/auth/forgot-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          auth_provider: selectedProvider,
          auth_identifier: document.getElementById('forgotIdInput').value,
          name: document.getElementById('forgotNameInput').value,
          institution: document.getElementById('forgotInstInput').value,
          new_password: document.getElementById('forgotNewPassword').value
        })
      });
      const data = await res.json();
      if (!res.ok) {
        err.textContent = data.detail || 'Could not reset password.';
        err.style.display = 'block';
        return;
      }
      e.target.reset();
      closeForgotPasswordPage(true);
      currentUser = data;
      localStorage.setItem('msgi_logged_user', JSON.stringify(currentUser));
      enterApp();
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
        err.textContent = data.detail || 'Invalid credentials.';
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
      const desig = document.getElementById('regDesignation').value.trim();
      const comp = document.getElementById('regCompany').value.trim();

      const res = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          auth_provider: selectedProvider,
          auth_identifier: document.getElementById('regId').value,
          password: document.getElementById('regPassword').value,
          name: document.getElementById('regName').value,
          institution: document.getElementById('regInst').value,
          department: document.getElementById('regDept').value,
          batch: document.getElementById('regBatch').value,
          member_type: document.getElementById('regType').value,
          role_org: `${desig} at ${comp}`,
          company: comp,
          designation: desig,
          industry_domain: document.getElementById('regDomain').value,
          higher_studies: document.getElementById('regHigherStudies').value,
          is_entrepreneur: document.getElementById('regEntrepreneur').checked,
          city: document.getElementById('regCity').value,
          mentor_available: document.getElementById('regMentor').checked,
          contact_visibility: document.getElementById('regVisibility').value,
          privacy_consent: true,
          skills: document.getElementById('regSkills').value,
          social_link: document.getElementById('regSocial').value,
          photo_url: regPhotoDataUrl
        })
      });
      if (!res.ok) {
        const data = await res.json();
        err.textContent = data.detail || 'Registration failed.';
        err.style.display = 'block';
        return;
      }
      clearSelectedPhoto('reg');
      currentUser = await res.json();
      localStorage.setItem('msgi_logged_user', JSON.stringify(currentUser));
      enterApp();
    }

    async function seedDemoRecords() {
      const res = await fetch('/api/seed-demo', { method: 'POST' });
      const data = await res.json();
      await refreshAll();
      alert(`Loaded ${data.inserted} sample MSGI alumni profiles!`);
    }

    function updateLoggedUserHeader() {
      if (!currentUser) return;
      document.getElementById('headerUserSubtitle').textContent = `${currentUser.name} • ${currentUser.institution} ${currentUser.batch}`;
      document.getElementById('topProfileAvatar').innerHTML = renderAvatarInner(currentUser);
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
      switchAuthMode('signin');
    }

    function openModal(id) { document.getElementById(id).classList.add('open'); }
    function closeModal(id) { document.getElementById(id).classList.remove('open'); }

    function openBrandSplash() {
      openModal('brandSplashModal');
    }

    function switchTab(tab) {
      ['directory', 'analytics', 'network', 'explore'].forEach(t => {
        document.getElementById('tab-' + t).classList.toggle('hidden', t !== tab);
        document.getElementById('nav-' + t).classList.toggle('active', t === tab);
      });
      if (tab === 'analytics') renderAnalytics();
      if (tab === 'network') {
        if (networkSub === '1to1') loadPrivateMessages();
        else if (networkSub === 'group') loadGroupMessages();
      }
      if (tab === 'explore' && exploreSub === 'map') initOrUpdateMap();
    }

    function switchNetworkSub(sub) {
      networkSub = sub;
      document.getElementById('netBtnRequests').classList.toggle('active', sub === 'requests');
      document.getElementById('netBtn1to1').classList.toggle('active', sub === '1to1');
      document.getElementById('netBtnGroup').classList.toggle('active', sub === 'group');
      document.getElementById('subpanel-requests').classList.toggle('hidden', sub !== 'requests');
      document.getElementById('subpanel-1to1').classList.toggle('hidden', sub !== '1to1');
      document.getElementById('subpanel-group').classList.toggle('hidden', sub !== 'group');
      if (sub === '1to1') loadPrivateMessages();
      if (sub === 'group') loadGroupMessages();
    }

    function switchExploreSub(sub) {
      exploreSub = sub;
      document.getElementById('expBtnJobs').classList.toggle('active', sub === 'jobs');
      document.getElementById('expBtnMap').classList.toggle('active', sub === 'map');
      document.getElementById('exppanel-jobs').classList.toggle('hidden', sub !== 'jobs');
      document.getElementById('exppanel-map').classList.toggle('hidden', sub !== 'map');
      if (sub === 'map') initOrUpdateMap();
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
      switchTab('network');
      switchNetworkSub('1to1');
    }

    function renderActionButton(m) {
      if (!currentUser) return '';
      if (m.id === currentUser.id) {
        return `<button class="connect-btn" style="background:var(--gold);color:var(--navy);" onclick="openMyProfileModal()">Edit ✎</button>`;
      }
      const conn = getConnectionStatus(m.id);
      if (conn.status === 'none' || conn.status === 'declined') {
        return `<button class="connect-btn" onclick="sendConnectRequest(${m.id})">Connect</button>`;
      }
      if (conn.status === 'pending' && !conn.incoming) {
        return `<button class="connect-btn pending" disabled>Sent ⏳</button>`;
      }
      if (conn.status === 'pending' && conn.incoming) {
        return `<button class="btn-accept" onclick="respondConnection(${conn.id}, 'accept')">Accept ✓</button>`;
      }
      if (conn.status === 'accepted') {
        return `<button class="connect-btn accepted" onclick="openPrivateChatWith(${m.id})">Chat 💬</button>`;
      }
      return '';
    }

    function renderDirectory() {
      const t0 = performance.now();
      const q = document.getElementById('searchInput').value.trim().toLowerCase();
      const inst = document.getElementById('instFilter').value;
      const dept = document.getElementById('deptFilter').value;
      const batchVal = document.getElementById('batchFilter').value;
      const cityVal = document.getElementById('cityFilter').value.trim().toLowerCase();
      const companyVal = document.getElementById('companyFilter').value.trim().toLowerCase();
      const desigVal = document.getElementById('designationFilter').value.trim().toLowerCase();
      const domainVal = document.getElementById('domainFilter').value;
      const skillVal = document.getElementById('skillFilter').value.trim().toLowerCase();
      const sortMode = document.getElementById('sortSelect').value;

      const chips = [];
      if (q) chips.push({ key: 'search', label: `"${q}"` });
      if (inst) chips.push({ key: 'inst', label: inst });
      if (dept) chips.push({ key: 'dept', label: dept });
      if (batchVal) chips.push({ key: 'batch', label: `20${batchVal}` });
      if (cityVal) chips.push({ key: 'city', label: cityVal });
      if (companyVal) chips.push({ key: 'company', label: companyVal });
      if (desigVal) chips.push({ key: 'designation', label: desigVal });
      if (domainVal) chips.push({ key: 'domain', label: domainVal });
      if (skillVal) chips.push({ key: 'skill', label: skillVal });
      if (boolFilters.alumniOnly) chips.push({ key: 'alumniOnly', label: 'Alumni' });
      if (boolFilters.mentor) chips.push({ key: 'mentor', label: 'Mentors' });
      if (boolFilters.higherStudies) chips.push({ key: 'higherStudies', label: 'Higher Studies' });
      if (boolFilters.entrepreneur) chips.push({ key: 'entrepreneur', label: 'Entrepreneurs' });

      const nonSearchCount = chips.filter(c => c.key !== 'search').length;
      const badgeEl = document.getElementById('activeFilterBadge');
      const toggleBtn = document.getElementById('filterToggleBtn');
      if (nonSearchCount > 0) {
        badgeEl.textContent = nonSearchCount;
        badgeEl.classList.remove('hidden');
        toggleBtn.classList.add('has-filters');
      } else {
        badgeEl.classList.add('hidden');
        toggleBtn.classList.remove('has-filters');
      }

      const chipsEl = document.getElementById('activeFilterChips');
      if (chips.length > 0) {
        chipsEl.classList.remove('hidden');
        chipsEl.innerHTML = chips.map(c =>
          `<span class="active-filter-chip">${c.label} <button onclick="clearSingleFilter('${c.key}')">✕</button></span>`
        ).join('');
      } else {
        chipsEl.classList.add('hidden');
      }

      const filtered = members.filter(m => {
        const checks = [];
        if (q) {
          const hay = [
            m.name, m.institution, m.department, m.batch, m.company, m.designation,
            m.role_org, m.industry_domain, m.city, m.skills, m.higher_studies
          ].join(' ').toLowerCase();
          checks.push(hay.includes(q));
        }
        if (inst) checks.push(m.institution === inst);
        if (dept) checks.push(m.department === dept);
        if (batchVal) checks.push(normalizeBatchCode(m.batch) === batchVal);
        if (cityVal) checks.push((m.city || '').toLowerCase().includes(cityVal));
        if (companyVal) checks.push((m.company || '').toLowerCase().includes(companyVal));
        if (desigVal) checks.push((m.designation || '').toLowerCase().includes(desigVal));
        if (domainVal) checks.push(m.industry_domain === domainVal);
        if (skillVal) checks.push((m.skills || '').toLowerCase().includes(skillVal));
        if (boolFilters.alumniOnly) checks.push((m.member_type || '').toLowerCase() === 'alumni');
        if (boolFilters.mentor) checks.push(Boolean(m.mentor_available));
        if (boolFilters.higherStudies) checks.push(Boolean((m.higher_studies || '').trim()));
        if (boolFilters.entrepreneur) checks.push(Boolean(m.is_entrepreneur));

        if (checks.length === 0) return true;
        return filterLogic === 'AND' ? checks.every(Boolean) : checks.some(Boolean);
      });

      filtered.sort((a, b) => {
        if (sortMode === 'name_asc') return a.name.localeCompare(b.name);
        if (sortMode === 'batch_desc') return normalizeBatchFullYear(b.batch) - normalizeBatchFullYear(a.batch);
        if (sortMode === 'batch_asc') return normalizeBatchFullYear(a.batch) - normalizeBatchFullYear(b.batch);
        if (sortMode === 'company_asc') return (a.company || '').localeCompare(b.company || '');
        return b.id - a.id;
      });

      const elapsed = Math.max(0.1, (performance.now() - t0)).toFixed(1);
      document.getElementById('resultCountLabel').textContent = `${filtered.length} of ${members.length} members`;
      document.getElementById('querySpeedLabel').textContent = `⚡ ${elapsed} ms`;
      document.getElementById('seedDemoBtn').classList.toggle('hidden', members.length >= 15);

      const list = document.getElementById('directoryList');
      list.innerHTML = filtered.length ? filtered.map(m => {
        const socialHref = formatSocialUrl(m.social_link);
        return `
        <div class="card">
          <div>
            <div class="card-top">
              <div class="avatar" onclick="openMemberProfile(${m.id})">${renderAvatarInner(m)}</div>
              <div class="member-info">
                <div class="member-name" onclick="openMemberProfile(${m.id})">${m.name}</div>
                <div class="member-sub">${m.institution} • ${m.department} '${normalizeBatchCode(m.batch)}</div>
              </div>
              <span class="role-pill ${m.member_type.toLowerCase() === 'alumni' ? 'alumni' : ''}">${m.member_type}</span>
            </div>

            <div class="meta">
              <div><strong>${m.designation}</strong> • ${m.company}</div>
              <div>📍 ${m.city}</div>
              ${m.skills ? `<div style="font-size:12px;color:#475569;">Skills: ${m.skills}</div>` : ''}
              ${socialHref ? `<a class="social-badge-link" href="${socialHref}" target="_blank" rel="noopener noreferrer">🔗 LinkedIn / Profile</a>` : ''}
            </div>
          </div>

          <div class="card-footer">
            <span class="${m.mentor_available ? 'mentor-tag' : ''}" style="cursor:pointer;" onclick="openMemberProfile(${m.id})">
              ${m.mentor_available ? '✓ Mentor' : 'Details →'}
            </span>
            ${renderActionButton(m)}
          </div>
        </div>
      `;
      }).join('') : `
        <div class="card" style="grid-column:1/-1;text-align:center;padding:28px;">
          <div style="font-size:15px;font-weight:800;color:var(--navy);margin-bottom:6px;">No matching alumni found</div>
          <div style="font-size:12.5px;color:var(--muted);margin-bottom:12px;">Try clearing a filter or switching to Match ANY (OR) mode.</div>
          <button type="button" class="btn-gold" onclick="resetAllFilters()">↺ Reset Filters</button>
        </div>
      `;
    }

    function renderAnalytics() {
      const grid = document.getElementById('analyticsGrid');
      const total = Math.max(1, members.length);

      function buildBarCard(title, countsObj) {
        const entries = Object.entries(countsObj).sort((a, b) => b[1] - a[1]).slice(0, 6);
        const maxVal = entries.length ? entries[0][1] : 1;
        return `
          <div class="card">
            <div style="font-size:14.5px;font-weight:800;color:var(--navy);margin-bottom:12px;">${title}</div>
            ${entries.length ? entries.map(([label, cnt]) => {
              const pct = Math.round((cnt / maxVal) * 100);
              const share = Math.round((cnt / total) * 100);
              return `
                <div class="bar-row">
                  <div class="bar-label"><span>${label}</span><span>${cnt} (${share}%)</span></div>
                  <div class="bar-track"><div class="bar-fill" style="width:${pct}%;"></div></div>
                </div>`;
            }).join('') : '<div style="font-size:12px;color:var(--muted);">No data yet</div>'}
          </div>`;
      }

      const byInst = {};
      const byDomain = {};
      const byCompany = {};
      const byCity = {};

      members.forEach(m => {
        byInst[m.institution] = (byInst[m.institution] || 0) + 1;
        byDomain[m.industry_domain] = (byDomain[m.industry_domain] || 0) + 1;
        if (m.company && m.company !== 'MSGI Campus') {
          byCompany[m.company] = (byCompany[m.company] || 0) + 1;
        }
        const cityShort = (m.city || '').split(',')[0].trim();
        if (cityShort) byCity[cityShort] = (byCity[cityShort] || 0) + 1;
      });

      const alumniCount = members.filter(m => m.member_type === 'Alumni').length;
      const mentorCount = members.filter(m => m.mentor_available).length;
      const founderCount = members.filter(m => m.is_entrepreneur).length;
      const higherEdCount = members.filter(m => (m.higher_studies || '').trim()).length;

      const summaryCard = `
        <div class="card">
          <div style="font-size:14.5px;font-weight:800;color:var(--navy);margin-bottom:10px;">Network Highlights</div>
          <div class="profile-detail-list">
            <div class="profile-detail-row"><div class="profile-detail-label">Total Verified Members</div><div class="profile-detail-val">${members.length} (${alumniCount} Alumni)</div></div>
            <div class="profile-detail-row"><div class="profile-detail-label">Active Alumni Mentors</div><div class="profile-detail-val" style="color:var(--green);">${mentorCount} Ready to Mentor</div></div>
            <div class="profile-detail-row"><div class="profile-detail-label">Founders & Higher Studies</div><div class="profile-detail-val" style="color:var(--purple);">${founderCount} Founders • ${higherEdCount} Scholars</div></div>
          </div>
        </div>`;

      grid.innerHTML =
        summaryCard +
        buildBarCard('By Institution', byInst) +
        buildBarCard('By Industry Domain', byDomain) +
        buildBarCard('Top Hiring Companies', byCompany) +
        buildBarCard('Top Locations', byCity);
    }

    function renderRequests() {
      const list = document.getElementById('subpanel-requests');
      if (!currentUser) return;

      const incoming = connections.filter(c => c.receiver_id === currentUser.id && c.status === 'pending');
      const outgoing = connections.filter(c => c.sender_id === currentUser.id && c.status === 'pending');
      const accepted = connections.filter(c =>
        (c.sender_id === currentUser.id || c.receiver_id === currentUser.id) && c.status === 'accepted'
      );

      const totalIncomingCount = incoming.length + groupInvites.length;
      ['reqBadge', 'reqSubBadge'].forEach(id => {
        const el = document.getElementById(id);
        if (totalIncomingCount > 0) {
          el.textContent = totalIncomingCount;
          el.classList.remove('hidden');
        } else {
          el.classList.add('hidden');
        }
      });

      let html = '';

      if (groupInvites.length > 0) {
        html += groupInvites.map(inv => `
          <div class="card">
            <div class="card-top">
              <div class="avatar" style="background:var(--gold);color:var(--navy);">👥</div>
              <div class="member-info">
                <div class="member-name">${inv.group_name}</div>
                <div class="member-sub">Group Invitation</div>
              </div>
              <div style="display:flex;gap:6px;">
                <button class="btn-accept" onclick="respondGroupInvite(${inv.invite_id}, 'accept')">Accept</button>
                <button class="btn-decline" onclick="respondGroupInvite(${inv.invite_id}, 'decline')">✕</button>
              </div>
            </div>
          </div>`).join('');
      }

      if (incoming.length > 0) {
        html += incoming.map(c => {
          const sender = members.find(m => m.id === c.sender_id);
          if (!sender) return '';
          return `
            <div class="card">
              <div class="card-top">
                <div class="avatar" onclick="openMemberProfile(${sender.id})">${renderAvatarInner(sender)}</div>
                <div class="member-info">
                  <div class="member-name" onclick="openMemberProfile(${sender.id})">${sender.name}</div>
                  <div class="member-sub">${sender.institution} • ${sender.company}</div>
                </div>
                <div style="display:flex;gap:6px;">
                  <button class="btn-accept" onclick="respondConnection(${c.id}, 'accept')">Accept</button>
                  <button class="btn-decline" onclick="respondConnection(${c.id}, 'decline')">✕</button>
                </div>
              </div>
            </div>`;
        }).join('');
      }

      if (accepted.length > 0) {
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
                  <div class="member-sub">${peer.designation} • ${peer.company}</div>
                </div>
                <button class="connect-btn accepted" onclick="openPrivateChatWith(${peer.id})">Chat 💬</button>
              </div>
            </div>`;
        }).join('');
      }

      if (outgoing.length > 0) {
        html += outgoing.map(c => {
          const rec = members.find(m => m.id === c.receiver_id);
          if (!rec) return '';
          return `
            <div class="card">
              <div class="card-top">
                <div class="avatar">${renderAvatarInner(rec)}</div>
                <div class="member-info">
                  <div class="member-name">${rec.name}</div>
                  <div class="member-sub">${rec.institution} • ${rec.company}</div>
                </div>
                <span class="role-pill">Sent ⏳</span>
              </div>
            </div>`;
        }).join('');
      }

      list.innerHTML = html || `<div class="card" style="text-align:center;padding:24px;">No requests or connections yet. Tap <strong>Connect</strong> on any member in Directory!</div>`;
    }

    function openMsgDeleteDialog(kind, msgId, isSenderOrAdmin) {
      deleteTarget = { kind, id: msgId, canEveryone: isSenderOrAdmin };
      document.getElementById('deleteDialogTitle').textContent = 'Delete Message?';
      document.getElementById('delEveryoneBtn').classList.toggle('hidden', !isSenderOrAdmin);
      openModal('deleteDialogModal');
    }

    function openClearDialog(scope) {
      const grp = scope === 'group' ? myGroups.find(g => g.id === activeGroupId) : null;
      const canEveryone = scope === 'private' ? true : (grp && grp.created_by === currentUser.id);
      deleteTarget = { kind: scope === 'private' ? 'private_clear' : 'group_clear', id: null, canEveryone };
      document.getElementById('deleteDialogTitle').textContent = 'Clear Chat?';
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
        bar.innerHTML = `<div style="font-size:12px;color:var(--muted);">Accept a connection request first to chat 1-to-1.</div>`;
        document.getElementById('privateChatTitle').textContent = 'No connected peers yet';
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
        document.getElementById('privateChatTitle').innerHTML = `<span style="cursor:pointer;text-decoration:underline;" onclick="openMemberProfile(${activePeer.id})">${activePeer.name}</span>`;
        document.getElementById('clearPrivateChatBtn').classList.remove('hidden');
        document.getElementById('chatInput').disabled = false;
        document.getElementById('chatSendBtn').disabled = false;
      }
    }

    async function loadPrivateMessages() {
      renderChatContacts();
      const box = document.getElementById('chatMessages');
      if (!currentUser || !activePeerId) {
        box.innerHTML = `<div style="text-align:center;color:var(--muted);font-size:13px;margin-top:40px;">Connect with an alumni member to start messaging.</div>`;
        return;
      }
      const res = await fetch(`/api/private-messages?user_id=${currentUser.id}&peer_id=${activePeerId}`);
      if (!res.ok) return;
      privateMessages = await res.json();
      if (privateMessages.length === 0) {
        box.innerHTML = `<div style="text-align:center;color:var(--muted);font-size:13px;margin-top:40px;">Say hello below!</div>`;
        return;
      }
      box.innerHTML = privateMessages.map(msg => {
        const isMine = msg.sender_id === currentUser.id;
        const senderObj = members.find(m => m.id === msg.sender_id);
        return `
          <div class="msg-bubble ${isMine ? 'mine' : ''}">
            <div class="msg-meta"><span>${isMine ? 'You' : (senderObj ? senderObj.name : 'Member')} • ${msg.created_at}</span><button type="button" class="msg-del-btn" onclick="openMsgDeleteDialog('private_msg', ${msg.id}, ${isMine})">🗑️</button></div>
            <div>${msg.text}</div>
          </div>`;
      }).join('');
      box.scrollTop = box.scrollHeight;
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
      list.innerHTML = peers.length ? peers.map(p => `
        <label class="member-pick-item"><input type="checkbox" value="${p.id}" /><span>${p.name}</span></label>
      `).join('') : `<div style="font-size:12px;color:var(--muted);">Create the group now and invite peers later.</div>`;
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
          description: document.getElementById('gDesc').value || 'MSGI Group',
          created_by: currentUser.id,
          member_ids: checked
        })
      });
      if (res.ok) activeGroupId = (await res.json()).id;
      e.target.reset();
      closeModal('createGroupModal');
      await refreshAll();
      switchNetworkSub('group');
    }

    function openAddMemberModal() {
      const grp = myGroups.find(g => g.id === activeGroupId);
      if (!grp) return;
      const existingIds = [...(grp.member_ids || []), ...(grp.pending_member_ids || [])];
      const available = getConnectedPeers().filter(p => !existingIds.includes(p.id));
      document.getElementById('addMemberSelect').innerHTML = available.length
        ? available.map(p => `<option value="${p.id}">${p.name}</option>`).join('')
        : `<option value="">All connected peers are already invited</option>`;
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
      await fetch(`/api/groups/${activeGroupId}/members/${currentUser.id}`, { method: 'DELETE' });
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
        bar.innerHTML = `<div style="font-size:12px;color:var(--muted);">No groups yet. Tap <strong>+ New Group</strong> above.</div>`;
        document.getElementById('groupChatTitle').textContent = 'No Group Selected';
        document.getElementById('groupChatSubtitle').textContent = '';
        ['addGroupMemberBtn', 'clearGroupChatBtn', 'leaveGroupBtn'].forEach(id => document.getElementById(id).classList.add('hidden'));
        document.getElementById('groupInput').disabled = true;
        document.getElementById('groupSendBtn').disabled = true;
        return;
      }
      if (!activeGroupId || !myGroups.some(g => g.id === activeGroupId)) activeGroupId = myGroups[0].id;

      bar.innerHTML = myGroups.map(g =>
        `<button class="contact-chip ${g.id === activeGroupId ? 'active' : ''}" onclick="selectGroup(${g.id})">👥 ${g.name}</button>`
      ).join('');

      const activeGrp = myGroups.find(g => g.id === activeGroupId);
      if (activeGrp) {
        document.getElementById('groupChatTitle').textContent = activeGrp.name;
        document.getElementById('groupChatSubtitle').textContent = `${(activeGrp.member_ids || []).length} members`;
        ['addGroupMemberBtn', 'clearGroupChatBtn', 'leaveGroupBtn'].forEach(id => document.getElementById(id).classList.remove('hidden'));
        document.getElementById('groupInput').disabled = false;
        document.getElementById('groupSendBtn').disabled = false;
      }
    }

    async function loadGroupMessages() {
      renderGroupChips();
      const box = document.getElementById('groupMessages');
      if (!currentUser || !activeGroupId) return;
      const res = await fetch(`/api/groups/${activeGroupId}/messages?user_id=${currentUser.id}`);
      if (!res.ok) return;
      groupMessages = await res.json();
      const activeGrp = myGroups.find(g => g.id === activeGroupId);
      const isCreator = activeGrp && activeGrp.created_by === currentUser.id;
      box.innerHTML = groupMessages.length ? groupMessages.map(msg => {
        const isMine = msg.sender_id === currentUser.id;
        const senderObj = members.find(m => m.id === msg.sender_id);
        return `
          <div class="msg-bubble ${isMine ? 'mine' : ''}">
            <div class="msg-meta"><span>${isMine ? 'You' : (senderObj ? senderObj.name : 'Member')} • ${msg.created_at}</span><button type="button" class="msg-del-btn" onclick="openMsgDeleteDialog('group_msg', ${msg.id}, ${isMine || isCreator})">🗑️</button></div>
            <div>${msg.text}</div>
          </div>`;
      }).join('') : `<div style="text-align:center;color:var(--muted);font-size:13px;margin-top:40px;">Start the discussion below.</div>`;
      box.scrollTop = box.scrollHeight;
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

    async function deleteJob(jobId) {
      if (!currentUser) return;
      const res = await fetch(`/api/jobs/${jobId}?user_id=${currentUser.id}`, { method: 'DELETE' });
      if (!res.ok) {
        const err = await res.json();
        alert(err.detail || 'Could not delete job referral.');
        return;
      }
      await refreshAll();
    }

    async function deleteCollab(collabId) {
      if (!currentUser) return;
      const res = await fetch(`/api/collaborations/${collabId}?user_id=${currentUser.id}`, { method: 'DELETE' });
      if (res.ok) await refreshAll();
    }

    async function deletePost(postId) {
      if (!currentUser) return;
      const res = await fetch(`/api/feed/${postId}?user_id=${currentUser.id}`, { method: 'DELETE' });
      if (res.ok) await refreshAll();
    }

    function renderJobsAndBuild() {
      const list = document.getElementById('jobsAndBuildList');
      const myNamePrefix = currentUser ? `${currentUser.name} (${currentUser.institution})` : '';
      const myAuthorPrefix = currentUser ? `${currentUser.name} • ${currentUser.institution}` : '';

      const combined = [
        ...jobs.map(j => {
          const canDelete = currentUser && (j.poster_id === currentUser.id || j.posted_by === myNamePrefix || !j.poster_id);
          return `
          <div class="card">
            <div>
              <div class="card-top">
                <div class="member-info">
                  <div class="member-name">${j.title}</div>
                  <div class="member-sub">${j.company} • ${j.location}</div>
                </div>
                <span class="role-pill job">${j.job_type}</span>
              </div>
              <div class="meta">
                <div><strong>Posted by:</strong> ${j.posted_by}</div>
                <div><strong>Apply:</strong> ${j.apply_info}</div>
              </div>
            </div>
            ${canDelete ? `<div class="card-footer"><span style="color:var(--muted);font-size:11px;">${j.created_at || ''}</span><button type="button" class="btn-danger-sm" onclick="deleteJob(${j.id})">🗑️ Delete</button></div>` : ''}
          </div>`;
        }),
        ...collabs.map(c => {
          const canDelete = currentUser && (c.owner_id === currentUser.id || c.owner_name === currentUser.name);
          return `
          <div class="card">
            <div>
              <span class="role-pill">Project • ${c.institution}</span>
              <div class="member-name" style="margin-top:6px;">${c.title}</div>
              <div class="member-sub">By ${c.owner_name} • ${c.category}</div>
              <div class="meta"><div>${c.description}</div><div><strong>Skills:</strong> ${c.skills_needed}</div></div>
            </div>
            ${canDelete ? `<div class="card-footer"><span style="color:var(--muted);font-size:11px;">${c.created_at || ''}</span><button type="button" class="btn-danger-sm" onclick="deleteCollab(${c.id})">🗑️ Delete</button></div>` : ''}
          </div>`;
        }),
        ...posts.map(p => {
          const canDelete = currentUser && (p.author_id === currentUser.id || p.author_name === myAuthorPrefix);
          return `
          <div class="card">
            <div>
              <span class="role-pill alumni">${p.badge}</span>
              <div class="member-name" style="margin-top:6px;">${p.author_name}</div>
              <div class="meta" style="color:var(--text);font-size:13.5px;">${p.content}</div>
            </div>
            ${canDelete ? `<div class="card-footer"><span style="color:var(--muted);font-size:11px;">${p.created_at || ''}</span><button type="button" class="btn-danger-sm" onclick="deletePost(${p.id})">🗑️ Delete</button></div>` : ''}
          </div>`;
        })
      ];
      list.innerHTML = combined.length ? combined.join('') : `<div class="card" style="grid-column:1/-1;text-align:center;padding:24px;">No jobs or updates posted yet.</div>`;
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
          .bindPopup(`<strong>${m.name}</strong><br>${m.institution} • ${m.company}<br><em>${m.city}</em>`)
          .addTo(markersLayer);
      });
    }

    async function loadCityOptions() {
      const cityRes = await fetch('/api/cities');
      const allCities = await cityRes.json();
      const newKey = JSON.stringify(allCities);
      if (newKey === lastCitiesKey) return;
      lastCitiesKey = newKey;

      const citySelect = document.getElementById('cityFilter');
      const currentCity = citySelect.value;
      citySelect.innerHTML = `<option value="">All Locations</option>` +
        allCities.map(c => `<option value="${c}">${c}</option>`).join('');
      citySelect.value = currentCity;
      document.getElementById('citySuggestions').innerHTML = allCities.map(c => `<option value="${c}">`).join('');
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
      updateAutocompleteSuggestions();
      renderDirectory();
      renderRequests();
      renderJobsAndBuild();
      if (!document.getElementById('tab-analytics').classList.contains('hidden')) renderAnalytics();
      if (map && !document.getElementById('tab-explore').classList.contains('hidden') && exploreSub === 'map') initOrUpdateMap();
      if (!document.getElementById('tab-network').classList.contains('hidden')) {
        if (networkSub === '1to1') await loadPrivateMessages();
        else if (networkSub === 'group') await loadGroupMessages();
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
          posted_by: `${currentUser.name} (${currentUser.institution})`,
          poster_id: currentUser.id,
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
          owner_id: currentUser.id,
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
          author_name: `${currentUser.name} • ${currentUser.institution}`,
          author_id: currentUser.id,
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

    setInterval(refreshAll, 4000);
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


@app.post("/api/seed-demo")
def seed_demo_alumni():
    samples = [
        ("Karthik Subramanian", "MSEC", "IT", "2021", "Alumni", "Zoho Corporation", "Senior Member Technical Staff", "Software & IT", "", 0, "Chennai, India", 1, "Python, C++, Distributed Systems", "https://www.linkedin.com/in/karthik-subramanian-msec"),
        ("Priya Darshini", "MSEC", "CSE", "2020", "Alumni", "Google", "Software Engineer III", "AI & Data Science", "M.S. CS, Georgia Tech", 0, "San Francisco, USA", 1, "Machine Learning, Python, TensorFlow", "https://www.linkedin.com/in/priya-darshini-ai"),
        ("Vigneshwaran R", "MSEC", "ECE", "2019", "Alumni", "Qualcomm", "Staff Hardware Engineer", "Core Electronics & Embedded", "", 0, "Bengaluru, India", 1, "VLSI, Verilog, Embedded C", "https://www.linkedin.com/in/vigneshwaran-vlsi"),
        ("Ananya Krishnan", "MSSM", "MBA-FIN", "2022", "Alumni", "Goldman Sachs", "Investment Banking Associate", "Finance & FinTech", "", 0, "Bengaluru, India", 1, "Financial Modeling, Valuation, SQL", "https://www.linkedin.com/in/ananya-krishnan-mssm"),
        ("Divya Bharathi", "MCW", "CS", "2023", "Alumni", "TCS", "Systems Engineer", "Software & IT", "M.Sc. Data Analytics, University of Dublin", 0, "Dublin, Ireland", 1, "Java, Spring Boot, SQL", "https://www.linkedin.com/in/divya-bharathi-mcw"),
        ("Rahul Sundar", "IIET", "MECH", "2018", "Alumni", "Mercedes-Benz R&D", "Lead Design Engineer", "Core Mechanical & Manufacturing", "M.S. Automotive Eng, RWTH Aachen", 0, "Stuttgart, Germany", 1, "CAD, FEA, EV Powertrain", "https://www.linkedin.com/in/rahul-sundar-iiet"),
        ("Deepak Natarajan", "MSEC", "IT", "2017", "Alumni", "NexGen AgroTech", "Founder & CEO", "AI & Data Science", "", 1, "Chennai, India", 1, "IoT, Entrepreneurship, Product Strategy", "https://www.linkedin.com/in/deepak-natarajan-founder"),
        ("Swetha Ramanathan", "MSEC", "AIDS", "2024", "Alumni", "Amazon", "Data Scientist I", "AI & Data Science", "", 0, "Hyderabad, India", 1, "Python, PyTorch, AWS", "https://www.linkedin.com/in/swetha-ramanathan-ds"),
        ("Naveen Prakash", "MSEC", "EEE", "2020", "Alumni", "Siemens Energy", "Grid Automation Engineer", "Core Electronics & Embedded", "", 0, "Munich, Germany", 1, "SCADA, PLC, Power Systems", "https://www.linkedin.com/in/naveen-prakash-eee"),
        ("Meenakshi Sundaram", "MSEC", "CIVIL", "2016", "Alumni", "Larsen & Toubro", "Project Manager", "Civil & Infrastructure", "", 0, "Dubai, UAE", 1, "AutoCAD, BIM, Structural Design", "https://www.linkedin.com/in/meenakshi-sundaram-civil"),
        ("Harini Venkatesh", "MSSM", "MBA-BA", "2023", "Alumni", "Deloitte", "Management Consultant", "Management & Consulting", "", 0, "Mumbai, India", 1, "Tableau, PowerBI, Strategy", "https://www.linkedin.com/in/harini-venkatesh-ba"),
        ("Siddharth Menon", "MCW", "BCA", "2022", "Alumni", "Freshworks", "Frontend Engineer", "Software & IT", "", 0, "Chennai, India", 1, "React, TypeScript, UI/UX", "https://www.linkedin.com/in/siddharth-menon-ui"),
        ("Aishwarya Balaji", "MSEC", "CSE", "2021", "Alumni", "Microsoft", "Software Engineer II", "Software & IT", "", 0, "Seattle, USA", 1, "C#, Azure, Kubernetes", "https://www.linkedin.com/in/aishwarya-balaji-msft"),
        ("Prashanth K", "IIET", "ECE", "2020", "Alumni", "Texas Instruments", "Analog Design Engineer", "Core Electronics & Embedded", "M.Tech VLSI, IIT Madras", 0, "Bengaluru, India", 1, "CMOS, Analog IC, Cadence", "https://www.linkedin.com/in/prashanth-k-ti"),
        ("Keerthana Devi", "MCW", "BCOM", "2021", "Alumni", "EY", "Senior Audit Analyst", "Finance & FinTech", "ACCA London", 0, "London, UK", 0, "Corporate Finance, IFRS, Excel", "https://www.linkedin.com/in/keerthana-devi-ey"),
        ("Aravind Swaminathan", "MSEC", "IT", "2018", "Alumni", "CloudPulse Labs", "Co-Founder & CTO", "Software & IT", "", 1, "Singapore, Singapore", 1, "Go, Docker, SaaS Architecture", "https://www.linkedin.com/in/aravind-swaminathan-cto"),
        ("Nithya Shree", "MSEC", "CSE", "2023", "Alumni", "PayPal", "Backend Developer", "Finance & FinTech", "", 0, "Chennai, India", 1, "Java, Microservices, Kafka", "https://www.linkedin.com/in/nithya-shree-dev"),
        ("Gautham Raj", "IIET", "CSE", "2022", "Alumni", "Infosys", "Specialist Programmer", "Software & IT", "", 0, "Pune, India", 0, "Python, Django, PostgreSQL", "https://www.linkedin.com/in/gautham-raj-iiet"),
        ("Lakshmi Narayanan", "MSSM", "MBA-MKT", "2021", "Alumni", "Unilever", "Brand Manager", "Management & Consulting", "", 0, "Mumbai, India", 1, "Digital Marketing, Brand Strategy", "https://www.linkedin.com/in/lakshmi-narayanan-mssm"),
        ("Shruthi Mohan", "MCW", "BIO", "2022", "Alumni", "Biocon", "Clinical Research Associate", "Healthcare & Biotech", "M.Sc. Molecular Biology, NUS", 0, "Singapore, Singapore", 1, "Bioinformatics, Clinical Trials", "https://www.linkedin.com/in/shruthi-mohan-bio")
    ]
    conn = get_db()
    cur = conn.cursor()
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    pw_hash = hash_password("msgi26")
    inserted = 0
    for idx, s in enumerate(samples):
        name, inst, dept, batch, mtype, comp, desig, domain, hs, ent, city, mentor, skills, social = s
        email = f"{name.lower().replace(' ', '.')}.{idx+10}@gmail.com"
        lat, lng = resolve_coords(city)
        cur.execute("SELECT id FROM members WHERE auth_identifier = %s", (email,))
        if not cur.fetchone():
            cur.execute("""
                INSERT INTO members (
                    name, institution, department, batch, member_type, role_org,
                    company, designation, industry_domain, higher_studies, is_entrepreneur,
                    city, mentor_available, contact_visibility, privacy_consent,
                    lat, lng, auth_provider, auth_identifier, password_hash, skills, social_link, created_at
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'public',1,%s,%s,'Gmail',%s,%s,%s,%s,%s)
            """, (
                name, inst, dept, batch, mtype, f"{desig} at {comp}",
                comp, desig, domain, hs, ent,
                city, mentor, lat, lng, email, pw_hash, skills, social, now
            ))
            inserted += 1
    conn.commit()
    cur.close()
    conn.close()
    return {"inserted": inserted}


@app.post("/api/auth/forgot-password")
def reset_password_direct(payload: ForgotPasswordPayload):
    verified_id = normalize_auth_id(payload.auth_provider, payload.auth_identifier)
    clean_pw = validate_six_char_password(payload.new_password)

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM members WHERE auth_provider = %s AND auth_identifier = %s",
        (payload.auth_provider.strip(), verified_id)
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        raise HTTPException(status_code=404, detail="No account found with this ID.")

    if (
        row["name"].strip().lower() != payload.name.strip().lower()
        or row["institution"].strip().upper() != payload.institution.strip().upper()
    ):
        cur.close()
        conn.close()
        raise HTTPException(status_code=401, detail="Full Name or Institution does not match this account.")

    new_hash = hash_password(clean_pw)
    cur.execute("UPDATE members SET password_hash = %s WHERE id = %s RETURNING *", (new_hash, row["id"]))
    updated = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return sanitize_member(updated)


@app.post("/api/auth/register")
def register_user(payload: RegisterPayload):
    if not payload.name.strip() or not payload.city.strip():
        raise HTTPException(status_code=400, detail="Full Name and City are required.")

    clean_pw = validate_six_char_password(payload.password)
    verified_id = normalize_auth_id(payload.auth_provider, payload.auth_identifier)
    pw_hash = hash_password(clean_pw)
    lat, lng = resolve_coords(payload.city)
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    ro, comp, desig = parse_company_designation(payload.role_org, payload.company or "", payload.designation or "")

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM members WHERE auth_identifier = %s", (verified_id,))
    if cur.fetchone():
        cur.close()
        conn.close()
        raise HTTPException(status_code=400, detail="Account already exists! Please Sign In.")

    cur.execute("""
        INSERT INTO members (
            name, institution, department, batch, member_type, role_org,
            company, designation, industry_domain, higher_studies, is_entrepreneur,
            city, mentor_available, contact_visibility, privacy_consent,
            lat, lng, auth_provider, auth_identifier, password_hash, photo_url, skills, social_link, created_at
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        RETURNING *
    """, (
        payload.name.strip(),
        payload.institution.strip(),
        payload.department.strip(),
        payload.batch.strip(),
        payload.member_type.strip(),
        ro,
        comp,
        desig,
        (payload.industry_domain or "Software & IT").strip(),
        (payload.higher_studies or "").strip(),
        1 if payload.is_entrepreneur else 0,
        payload.city.strip(),
        1 if payload.mentor_available else 0,
        (payload.contact_visibility or "connections").strip(),
        1 if payload.privacy_consent else 0,
        lat,
        lng,
        payload.auth_provider.strip(),
        verified_id,
        pw_hash,
        (payload.photo_url or "").strip(),
        (payload.skills or "").strip(),
        (payload.social_link or "").strip(),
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
        raise HTTPException(status_code=404, detail="No account found with this ID. Click 'Create Account' first.")
    if row["password_hash"] != pw_hash:
        raise HTTPException(status_code=401, detail="Incorrect 6-character password.")

    return sanitize_member(row)


@app.put("/api/members/{member_id}")
def update_member_profile(member_id: int, payload: ProfileUpdatePayload):
    if not payload.name.strip() or not payload.city.strip():
        raise HTTPException(status_code=400, detail="Full Name and City are required.")

    lat, lng = resolve_coords(payload.city)
    ro, comp, desig = parse_company_designation(payload.role_org, payload.company or "", payload.designation or "")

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
            company = %s,
            designation = %s,
            industry_domain = %s,
            higher_studies = %s,
            is_entrepreneur = %s,
            city = %s,
            mentor_available = %s,
            contact_visibility = %s,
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
        ro,
        comp,
        desig,
        (payload.industry_domain or "Software & IT").strip(),
        (payload.higher_studies or "").strip(),
        1 if payload.is_entrepreneur else 0,
        payload.city.strip(),
        1 if payload.mentor_available else 0,
        (payload.contact_visibility or "connections").strip(),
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
        raise HTTPException(status_code=403, detail="Connection must be accepted before chatting.")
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
        raise HTTPException(status_code=403, detail="Connection must be accepted before chatting.")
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
            WHERE id = %s AND (sender_id = %s OR receiver_id = %s)
              AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
        """, (user_id, msg_id, user_id, user_id, user_id))
    else:
        cur.execute("DELETE FROM private_messages WHERE id = %s AND sender_id = %s", (msg_id, user_id))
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
        g_dict["member_ids"] = [m["member_id"] for m in cur.fetchall()]
        cur.execute("SELECT member_id FROM group_members WHERE group_id = %s AND status = 'pending'", (r["id"],))
        g_dict["pending_member_ids"] = [p["member_id"] for p in cur.fetchall()]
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
        cur.execute("UPDATE group_members SET status = 'accepted', joined_at = %s WHERE id = %s", (now, invite_id))
    else:
        cur.execute("DELETE FROM group_members WHERE id = %s", (invite_id,))
    conn.commit()
    cur.close()
    conn.close()
    return {"invite_id": invite_id, "status": payload.action}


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
    cur.execute("SELECT id FROM group_members WHERE group_id = %s AND member_id = %s", (group_id, payload.member_id))
    if not cur.fetchone():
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
    cur.execute("DELETE FROM group_members WHERE group_id = %s AND member_id = %s", (group_id, member_id))
    cur.execute("SELECT member_id FROM group_members WHERE group_id = %s AND status = 'accepted' ORDER BY id ASC LIMIT 1", (group_id,))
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
        raise HTTPException(status_code=403, detail="Not a member of this group.")
    cur.execute("""
        SELECT * FROM group_messages
        WHERE group_id = %s AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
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
        raise HTTPException(status_code=403, detail="Not a member of this group.")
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
        raise HTTPException(status_code=403, detail="Not a member.")
    if mode == "me":
        cur.execute("""
            UPDATE group_messages
            SET deleted_for = array_append(COALESCE(deleted_for, '{}'), %s)
            WHERE id = %s AND group_id = %s AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
        """, (user_id, msg_id, group_id, user_id))
    else:
        cur.execute("SELECT created_by FROM groups WHERE id = %s", (group_id,))
        grp = cur.fetchone()
        if grp and grp["created_by"] == user_id:
            cur.execute("DELETE FROM group_messages WHERE id = %s AND group_id = %s", (msg_id, group_id))
        else:
            cur.execute("DELETE FROM group_messages WHERE id = %s AND group_id = %s AND sender_id = %s", (msg_id, group_id, user_id))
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
        raise HTTPException(status_code=403, detail="Not a member.")
    if mode == "everyone":
        cur.execute("SELECT created_by FROM groups WHERE id = %s", (group_id,))
        grp = cur.fetchone()
        if not grp or grp["created_by"] != user_id:
            cur.close()
            conn.close()
            raise HTTPException(status_code=403, detail="Only group creator can clear for everyone.")
        cur.execute("DELETE FROM group_messages WHERE group_id = %s", (group_id,))
    else:
        cur.execute("""
            UPDATE group_messages
            SET deleted_for = array_append(COALESCE(deleted_for, '{}'), %s)
            WHERE group_id = %s AND NOT (%s = ANY(COALESCE(deleted_for, '{}')))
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
        INSERT INTO jobs (title, company, location, job_type, posted_by, poster_id, proof_contact, apply_info, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *
    """, (
        payload.title.strip(), payload.company.strip(), payload.location.strip(),
        payload.job_type.strip(), payload.posted_by.strip(), payload.poster_id,
        payload.proof_contact.strip(), payload.apply_info.strip(), now,
    ))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return dict(row)


@app.delete("/api/jobs/{job_id}")
def delete_job_item(job_id: int, user_id: int = 0):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM jobs WHERE id = %s", (job_id,))
    job = cur.fetchone()
    if not job:
        cur.close()
        conn.close()
        raise HTTPException(status_code=404, detail="Job not found.")
    cur.execute("DELETE FROM jobs WHERE id = %s", (job_id,))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "deleted", "id": job_id}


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
        INSERT INTO collaborations (title, owner_name, owner_id, institution, category, description, skills_needed, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *
    """, (
        payload.title.strip(), payload.owner_name.strip(), payload.owner_id, payload.institution.strip(),
        payload.category.strip(), payload.description.strip(), payload.skills_needed.strip(), now,
    ))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return dict(row)


@app.delete("/api/collaborations/{collab_id}")
def delete_collab_item(collab_id: int, user_id: int = 0):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM collaborations WHERE id = %s", (collab_id,))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "deleted", "id": collab_id}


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
        INSERT INTO feed_posts (author_name, author_id, badge, content, created_at)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING *
    """, (payload.author_name.strip(), payload.author_id, payload.badge.strip(), payload.content.strip(), now))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return dict(row)


@app.delete("/api/feed/{post_id}")
def delete_feed_item(post_id: int, user_id: int = 0):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM feed_posts WHERE id = %s", (post_id,))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "deleted", "id": post_id}
