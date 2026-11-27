import sqlite3
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI(title="MSGI One Alumni Network API")

# Allow the frontend (index.html) to communicate with this backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_NAME = "msgi_one.db"


# --- Database Setup & Seed Data ---
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # Alumni & Student Directory Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS alumni (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            institution TEXT NOT NULL,
            department TEXT NOT NULL,
            batch INTEGER NOT NULL,
            company TEXT NOT NULL,
            city TEXT NOT NULL,
            country TEXT NOT NULL,
            mentor_available BOOLEAN DEFAULT 1
        )
    """)

    # Community Feed Posts Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_name TEXT NOT NULL,
            author_meta TEXT NOT NULL,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            likes INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)

    # Insert initial sample records if database is empty
    cursor.execute("SELECT COUNT(*) FROM alumni")
    if cursor.fetchone()[0] == 0:
        sample_alumni = [
            ("Karthik Subramanian", "Alumni", "MSEC", "IT", 2016, "Zoho Corporation", "Chennai", "India", 1),
            ("Priya Dharshini", "Alumni", "MSEC", "CSE", 2018, "Amazon Web Services", "Seattle", "USA", 1),
            ("Arvind Swaminathan", "Alumni", "MSSM", "MBA", 2015, "Deloitte", "London", "UK", 1),
            ("Deepika Venkatesh", "Alumni", "MCW", "CSE", 2019, "Microsoft", "Bengaluru", "India", 1),
            ("Rohan Krishnan", "Alumni", "MSEC", "ECE", 2014, "Bosch Global", "Munich", "Germany", 0),
            ("Siva", "Student", "MSEC", "IT", 2030, "B.Tech IT (1st Year)", "Chennai", "India", 0),
        ]
        cursor.executemany(
            """INSERT INTO alumni (name, role, institution, department, batch, company, city, country, mentor_available)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            sample_alumni,
        )

    cursor.execute("SELECT COUNT(*) FROM posts")
    if cursor.fetchone()[0] == 0:
        sample_posts = [
            (
                "Karthik Subramanian",
                "MSEC IT '16 • Senior Engineer at Zoho",
                "Referral",
                "Looking for 2026/2027 MSEC IT & CSE students interested in backend Python & C systems internships in Chennai. Drop your GitHub links!",
                18,
                datetime.now().strftime("%Y-%m-%d %H:%M"),
            ),
            (
                "Priya Dharshini",
                "MSEC CSE '18 • Cloud Architect at AWS Seattle",
                "Mentorship",
                "Hosting a 45-minute weekend AMA for MSGI students preparing for cloud certifications and global tech roles.",
                24,
                datetime.now().strftime("%Y-%m-%d %H:%M"),
            ),
        ]
        cursor.executemany(
            """INSERT INTO posts (author_name, author_meta, category, content, likes, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            sample_posts,
        )

    conn.commit()
    conn.close()


init_db()


# --- Data Models ---
class AlumniCreate(BaseModel):
    name: str
    role: str = "Alumni"
    institution: str
    department: str
    batch: int
    company: str
    city: str
    country: str
    mentor_available: bool = True


class PostCreate(BaseModel):
    author_name: str
    author_meta: str
    category: str = "Update"
    content: str


# --- API Endpoints ---
@app.get("/")
def serve_frontend():
    """Serves your index.html file directly at http://127.0.0.1:8000"""
    return FileResponse("index.html")


@app.get("/api/alumni")
def get_alumni(institution: Optional[str] = None, city: Optional[str] = None):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    query = "SELECT * FROM alumni WHERE 1=1"
    params = []
    if institution and institution != "All":
        query += " AND institution = ?"
        params.append(institution)
    if city and city != "All":
        query += " AND city = ?"
        params.append(city)

    query += " ORDER BY id DESC"
    cursor.execute(query, params)
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows


@app.post("/api/alumni")
def register_alumni(member: AlumniCreate):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO alumni (name, role, institution, department, batch, company, city, country, mentor_available)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            member.name,
            member.role,
            member.institution,
            member.department,
            member.batch,
            member.company,
            member.city,
            member.country,
            int(member.mentor_available),
        ),
    )
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {"id": new_id, "message": "Profile registered successfully", **member.model_dump()}


@app.get("/api/posts")
def get_posts():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM posts ORDER BY id DESC")
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows


@app.post("/api/posts")
def create_post(post: PostCreate):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    cursor.execute(
        """INSERT INTO posts (author_name, author_meta, category, content, likes, created_at)
           VALUES (?, ?, ?, ?, 0, ?)""",
        (post.author_name, post.author_meta, post.category, post.content, timestamp),
    )
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {"id": new_id, "likes": 0, "created_at": timestamp, **post.model_dump()}


@app.post("/api/posts/{post_id}/like")
def like_post(post_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE posts SET likes = likes + 1 WHERE id = ?", (post_id,))
    if cursor.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail="Post not found")
    conn.commit()
    conn.close()
    return {"status": "liked"}
