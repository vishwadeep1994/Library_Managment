# models.py
from __future__ import annotations
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List
import os

BASE_DIR = os.path.dirname(__file__)
DB_DIR = os.path.join(BASE_DIR, "db")
DB_PATH = os.path.join(DB_DIR, "library.db")

def ensure_db_dir():
    if not os.path.exists(DB_DIR):
        os.makedirs(DB_DIR, exist_ok=True)

def get_conn():
    ensure_db_dir()
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES|sqlite3.PARSE_COLNAMES)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS books (
        book_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        author TEXT NOT NULL,
        is_issued INTEGER NOT NULL DEFAULT 0,
        issued_to TEXT,
        issued_on TEXT
    );
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS students (
        student_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT,
        phone TEXT
    );
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS borrow_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        book_id TEXT NOT NULL,
        student_id TEXT NOT NULL,
        action TEXT NOT NULL,
        action_on TEXT NOT NULL
    );
    """)
    conn.commit()
    conn.close()

@dataclass
class Book:
    book_id: str
    title: str
    author: str
    is_issued: bool = False
    issued_to: Optional[str] = None
    issued_on: Optional[str] = None

    @staticmethod
    def from_row(row):
        if row is None:
            return None
        return Book(
            book_id=row["book_id"],
            title=row["title"],
            author=row["author"],
            is_issued=bool(row["is_issued"]),
            issued_to=row["issued_to"],
            issued_on=row["issued_on"]
        )

@dataclass
class Student:
    student_id: str
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None

    @staticmethod
    def from_row(row):
        if row is None:
            return None
        return Student(
            student_id=row["student_id"],
            name=row["name"],
            email=row["email"],
            phone=row["phone"]
        )

# Book CRUD
def add_book(book: Book) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO books (book_id, title, author, is_issued, issued_to, issued_on) VALUES (?, ?, ?, ?, ?, ?)",
        (book.book_id, book.title, book.author, int(book.is_issued), book.issued_to, book.issued_on)
    )
    conn.commit()
    conn.close()

def get_book(book_id: str) -> Optional[Book]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    row = cur.fetchone()
    conn.close()
    return Book.from_row(row)

def list_books(limit: Optional[int] = None) -> List[Book]:
    conn = get_conn()
    cur = conn.cursor()
    q = "SELECT * FROM books ORDER BY title"
    if limit:
        q += " LIMIT ?"
        cur.execute(q, (limit,))
    else:
        cur.execute(q)
    rows = cur.fetchall()
    conn.close()
    return [Book.from_row(r) for r in rows]

def search_books(qtext: str) -> List[Book]:
    conn = get_conn()
    cur = conn.cursor()
    pattern = f"%{qtext}%"
    cur.execute("SELECT * FROM books WHERE title LIKE ? OR author LIKE ? OR book_id LIKE ? ORDER BY title",
                (pattern, pattern, pattern))
    rows = cur.fetchall()
    conn.close()
    return [Book.from_row(r) for r in rows]

def update_book_issue(book_id: str, issued: bool, issued_to: Optional[str] = None) -> bool:
    conn = get_conn()
    cur = conn.cursor()
    issued_on = datetime.utcnow().isoformat() if issued else None
    cur.execute("UPDATE books SET is_issued = ?, issued_to = ?, issued_on = ? WHERE book_id = ?",
                (int(issued), issued_to, issued_on, book_id))
    conn.commit()
    changed = cur.rowcount > 0
    conn.close()
    return changed

# Student CRUD
def add_student(s: Student) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO students (student_id, name, email, phone) VALUES (?, ?, ?, ?)",
                (s.student_id, s.name, s.email, s.phone))
    conn.commit()
    conn.close()

def get_student(student_id: str) -> Optional[Student]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM students WHERE student_id = ?", (student_id,))
    row = cur.fetchone()
    conn.close()
    return Student.from_row(row)

def list_students() -> List[Student]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM students ORDER BY name")
    rows = cur.fetchall()
    conn.close()
    return [Student.from_row(r) for r in rows]

# Borrow history
def record_history(book_id: str, student_id: str, action: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO borrow_history (book_id, student_id, action, action_on) VALUES (?, ?, ?, ?)",
                (book_id, student_id, action, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()

def get_history(limit: int = 100):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM borrow_history ORDER BY id DESC LIMIT ?", (limit,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]