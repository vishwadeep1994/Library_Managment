from flask import Flask, request, jsonify, send_file
import sqlite3, csv, io, uuid, time
from flask_cors import CORS
from datetime import datetime, timedelta

app = Flask(__name__)
CORS(app)
DATABASE = "library.db"

# ----------------- BOOK ISSUE LIMIT -----------------
MAX_ISSUED_BOOKS_PER_USER = 3


# ----------------- DATABASE INITIALIZATION -----------------
def init_db():
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()

    # USERS TABLE
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users';")
    if not c.fetchone():
        c.execute('''CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT CHECK(role IN ('admin','user')) NOT NULL
        )''')
    else:
        c.execute("PRAGMA table_info(users);")
        cols = [col[1] for col in c.fetchall()]
        if "role" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user';")

    # BOOKS TABLE
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='books';")
    if not c.fetchone():
        c.execute('''CREATE TABLE books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            quantity INTEGER DEFAULT 1,
            available INTEGER DEFAULT 1
        )''')

    # ISSUED BOOKS TABLE
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='issued_books';")
    if not c.fetchone():
        c.execute('''CREATE TABLE issued_books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER,
            user_id INTEGER,
            issue_date TEXT,
            return_date TEXT,
            FOREIGN KEY(book_id) REFERENCES books(id),
            FOREIGN KEY(user_id) REFERENCES users(id)
        )''')

    # Password resets
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='password_resets';")
    if not c.fetchone():
        c.execute('''CREATE TABLE password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            token TEXT UNIQUE,
            expires_at INTEGER,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )''')

    # Default admin
    c.execute("SELECT id FROM users WHERE role='admin';")
    if not c.fetchone():
        c.execute("INSERT INTO users (username, password, role) VALUES ('admin', 'admin123', 'admin');")

    conn.commit()
    conn.close()


# ----------------- UTILITY -----------------
def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_admin(user_id):
    if user_id is None:
        return False
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT role FROM users WHERE id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row and row["role"] == "admin"


# ----------------- API ROUTES -----------------

# REGISTER
@app.route("/register", methods=["POST"])
def register():
    try:
        data = request.get_json(force=True)
        username, password = data.get("username"), data.get("password")
        role = data.get("role", "user")

        if not username or not password:
            return jsonify({"error": "Username and password required"}), 400

        conn = get_db_connection()
        c = conn.cursor()
        c.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                  (username, password, role))
        conn.commit()
        conn.close()

        return jsonify({"message": "Registration successful"}), 201

    except sqlite3.IntegrityError:
        return jsonify({"error": "Username already exists"}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# LOGIN
@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True)
    username, password = data.get("username"), data.get("password")

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT id, role FROM users WHERE username=? AND password=?", (username, password))
    user = c.fetchone()
    conn.close()

    if user:
        return jsonify({"message": "Login successful",
                        "user_id": user["id"],
                        "role": user["role"]})
    return jsonify({"error": "Invalid credentials"}), 401


# GET ALL BOOKS
@app.route("/books", methods=["GET"])
def get_books():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT id, title, author, quantity, available FROM books")
    books = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify(books)


# ADD BOOK (ADMIN)
@app.route("/add_book", methods=["POST"])
def add_book():
    data = request.get_json(force=True)
    user_id = data.get("user_id")

    if not check_admin(user_id):
        return jsonify({"error": "Access denied. Admins only."}), 403

    title = data.get("title")
    author = data.get("author")
    quantity = int(data.get("quantity", 1))

    if not title or not author or quantity < 1:
        return jsonify({"error": "Title, author, and quantity required"}), 400

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM books WHERE title=? AND author=?", (title, author))
    existing = c.fetchone()

    if existing:
        new_qty = existing["quantity"] + quantity
        new_avail = existing["available"] + quantity
        c.execute("UPDATE books SET quantity=?, available=? WHERE id=?",
                  (new_qty, new_avail, existing["id"]))
    else:
        c.execute("INSERT INTO books (title, author, quantity, available) VALUES (?, ?, ?, ?)",
                  (title, author, quantity, quantity))

    conn.commit()
    conn.close()

    return jsonify({"message": f"{quantity} copies of '{title}' added successfully"})


# ISSUE BOOK
@app.route("/issue", methods=["POST"])
def issue_book():
    data = request.get_json(force=True)
    book_id, user_id = data.get("book_id"), data.get("user_id")

    conn = get_db_connection()
    c = conn.cursor()

    # Check book exist
    c.execute("SELECT available FROM books WHERE id=?", (book_id,))
    book = c.fetchone()
    if not book:
        return jsonify({"error": "Book not found"}), 404
    if book["available"] <= 0:
        return jsonify({"error": "No copies available"}), 400

    # Check user limit
    c.execute("SELECT COUNT(*) AS cnt FROM issued_books WHERE user_id=? AND return_date IS NULL",
              (user_id,))
    count = c.fetchone()["cnt"]
    if count >= MAX_ISSUED_BOOKS_PER_USER:
        return jsonify({"error": f"Limit reached: Max {MAX_ISSUED_BOOKS_PER_USER} books"}), 400

    # Issue
    c.execute("UPDATE books SET available = available - 1 WHERE id=?", (book_id,))
    c.execute("INSERT INTO issued_books (book_id, user_id, issue_date) VALUES (?, ?, ?)",
              (book_id, user_id, datetime.now().strftime("%Y-%m-%d %H:%M")))

    conn.commit()
    conn.close()

    return jsonify({"message": "Book issued successfully"})


# RETURN BOOK
@app.route("/return", methods=["POST"])
def return_book():
    data = request.get_json(force=True)
    book_id = data.get("book_id")

    conn = get_db_connection()
    c = conn.cursor()

    # Check book exists
    c.execute("SELECT * FROM books WHERE id=?", (book_id,))
    book = c.fetchone()
    if not book:
        return jsonify({"error": "Book not found"}), 404

    # Check if issued and not returned
    c.execute("SELECT * FROM issued_books WHERE book_id=? AND return_date IS NULL", (book_id,))
    issued = c.fetchone()
    if not issued:
        return jsonify({"error": "Book is not currently issued"}), 400

    # Return book
    c.execute("UPDATE books SET available = available + 1 WHERE id=?", (book_id,))
    c.execute("UPDATE issued_books SET return_date=? WHERE id=?",
              (datetime.now().strftime("%Y-%m-%d %H:%M"), issued["id"]))

    conn.commit()
    conn.close()

    return jsonify({"message": "Book returned successfully"})


# STUDENT — GET MY ISSUED BOOKS  ⭐⭐ NEW ENDPOINT ⭐⭐
@app.route("/issued_books_user", methods=["GET"])
def issued_books_user():
    user_id = request.args.get("user_id")

    conn = get_db_connection()
    c = conn.cursor()

    c.execute("""
        SELECT ib.id, b.id AS book_id, b.title, b.author, ib.issue_date, ib.return_date
        FROM issued_books ib
        JOIN books b ON ib.book_id = b.id
        WHERE ib.user_id=?
    """, (user_id,))

    rows = c.fetchall()
    conn.close()

    result = []
    for row in rows:
        result.append({
            "issue_id": row["id"],
            "book_id": row["book_id"],
            "title": row["title"],
            "author": row["author"],
            "issue_date": row["issue_date"],
            "return_date": row["return_date"]
        })

    return jsonify(result)


# SEARCH BOOKS
@app.route("/search", methods=["GET"])
def search():
    q = request.args.get("q", "")

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM books WHERE title LIKE ? OR author LIKE ?", (f"%{q}%", f"%{q}%"))
    books = [dict(row) for row in c.fetchall()]
    conn.close()

    return jsonify(books)


# DOWNLOAD CSV
@app.route("/download_books", methods=["GET"])
def download_books():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM books")
    rows = c.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Title", "Author", "Quantity", "Available"])

    for r in rows:
        writer.writerow([r["id"], r["title"], r["author"], r["quantity"], r["available"]])

    output.seek(0)
    return send_file(io.BytesIO(output.getvalue().encode()),
                     mimetype="text/csv",
                     as_attachment=True,
                     download_name="books.csv")


# ADMIN — GET USERS
@app.route("/users", methods=["GET"])
def get_users():
    user_id = request.args.get("user_id")

    if not check_admin(user_id):
        return jsonify({"error": "Admins only"}), 403

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT id, username, role FROM users")
    users = [dict(row) for row in c.fetchall()]
    conn.close()

    return jsonify(users)


# ADMIN — ALL ISSUED BOOKS
@app.route("/admin/issued_books", methods=["GET"])
def admin_issued_books():
    user_id = request.args.get("user_id")
    if not check_admin(user_id):
        return jsonify({"error": "Admins only"}), 403

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("""
        SELECT b.title, b.author, u.username, ib.issue_date, ib.return_date
        FROM issued_books ib
        JOIN books b ON ib.book_id = b.id
        JOIN users u ON ib.user_id = u.id
    """)
    rows = c.fetchall()
    conn.close()

    result = []
    for r in rows:
        result.append({
            "title": r["title"],
            "author": r["author"],
            "issued_to": r["username"],
            "issue_date": r["issue_date"],
            "return_date": r["return_date"]
        })

    return jsonify(result)


# ADMIN — USER ISSUED COUNT
@app.route("/admin/user_issued_count", methods=["GET"])
def admin_user_issued_count():
    user_id = request.args.get("user_id")
    if not check_admin(user_id):
        return jsonify({"error": "Admins only"}), 403

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("""
        SELECT u.username, COUNT(*) AS books_issued
        FROM issued_books ib
        JOIN users u ON ib.user_id = u.id
        WHERE ib.return_date IS NULL
        GROUP BY u.username
    """)

    rows = c.fetchall()
    conn.close()

    result = []
    for r in rows:
        result.append({
            "username": r["username"],
            "books_issued": r["books_issued"]
        })

    return jsonify(result)


# DELETE BOOK
@app.route("/delete_book", methods=["POST"])
def delete_book():
    data = request.get_json(force=True)
    book_id = data.get("book_id")
    user_id = data.get("user_id")

    if not check_admin(user_id):
        return jsonify({"error": "Admins only"}), 403

    conn = get_db_connection()
    c = conn.cursor()

    c.execute("SELECT * FROM books WHERE id=?", (book_id,))
    book = c.fetchone()
    if not book:
        return jsonify({"error": "Book not found"}), 404

    c.execute("DELETE FROM books WHERE id=?", (book_id,))
    conn.commit()
    conn.close()

    return jsonify({"message": "Book deleted successfully"})


# PASSWORD RESET — FORGOT
@app.route("/forgot_password", methods=["POST"])
def forgot_password():
    data = request.get_json(force=True)
    username = data.get("username")

    if not username:
        return jsonify({"error": "username required"}), 400

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE username=?", (username,))
    user = c.fetchone()

    if not user:
        return jsonify({"error": "User not found"}), 404

    token = str(uuid.uuid4())
    expires_at = int((datetime.utcnow() + timedelta(minutes=15)).timestamp())

    c.execute("INSERT INTO password_resets (user_id, token, expires_at) VALUES (?, ?, ?)",
              (user["id"], token, expires_at))
    conn.commit()
    conn.close()

    return jsonify({"message": "Reset token generated", "token": token})


# PASSWORD RESET — RESET
@app.route("/reset_password", methods=["POST"])
def reset_password():
    data = request.get_json(force=True)
    token = data.get("token")
    new_password = data.get("new_password")

    conn = get_db_connection()
    c = conn.cursor()

    c.execute("SELECT * FROM password_resets WHERE token=?", (token,))
    row = c.fetchone()

    if not row:
        return jsonify({"error": "Invalid token"}), 400

    if int(datetime.utcnow().timestamp()) > row["expires_at"]:
        c.execute("DELETE FROM password_resets WHERE id=?", (row["id"],))
        conn.commit()
        conn.close()
        return jsonify({"error": "Token expired"}), 400

    c.execute("UPDATE users SET password=? WHERE id=?", (new_password, row["user_id"]))
    c.execute("DELETE FROM password_resets WHERE id=?", (row["id"],))

    conn.commit()
    conn.close()

    return jsonify({"message": "Password reset successful"})


# ----------------- MAIN -----------------
if __name__ == "__main__":
    init_db()
    app.run(debug=True)