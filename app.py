from flask import Flask, render_template, request, redirect, url_for
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import db

app = Flask(__name__)
app.secret_key = "supersecretkey"

# ---------------- FILE UPLOAD ---------------- #
UPLOAD_FOLDER = "static/uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# ---------------- LOGIN SETUP ---------------- #
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

# ---------------- INIT DB ---------------- #
db.init_db()

# ---------------- USER CLASS ---------------- #
class User(UserMixin):
    def __init__(self, id, username):
        self.id = id
        self.username = username

@login_manager.user_loader
def load_user(user_id):
    conn = db.get_connection()
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    conn.close()
    if user:
        return User(user["id"], user["username"])
    return None

# ---------------- REGISTER ---------------- #
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = generate_password_hash(request.form["password"])

        conn = db.get_connection()
        try:
            conn.execute("INSERT INTO users (username, password) VALUES (?, ?)",
                         (username, password))
            conn.commit()
        except:
            conn.close()
            return "User already exists"
        conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")

# ---------------- LOGIN ---------------- #
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = db.get_connection()
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            login_user(User(user["id"], user["username"]))
            return redirect(url_for("index"))
        else:
            return "Invalid credentials"

    return render_template("login.html")

# ---------------- LOGOUT ---------------- #
@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

# ---------------- DASHBOARD ---------------- #
@app.route("/")
@login_required
def index():
    conn = db.get_connection()

    # Total
    income = conn.execute(
        "SELECT SUM(amount) FROM income WHERE user_id=?",
        (current_user.id,)
    ).fetchone()[0] or 0

    expense = conn.execute(
        "SELECT SUM(amount) FROM expenses WHERE user_id=?",
        (current_user.id,)
    ).fetchone()[0] or 0

    savings = income - expense

    # Budget Alert
    BUDGET = 10000
    alert = None
    if expense > BUDGET:
        alert = "⚠️ Budget exceeded!"
    elif expense > BUDGET * 0.8:
        alert = "⚠️ 80% budget used"

    # Monthly
    current_month = datetime.now().strftime("%Y-%m")

    monthly_income = conn.execute(
        "SELECT SUM(amount) FROM income WHERE user_id=? AND date LIKE ?",
        (current_user.id, current_month + "%")
    ).fetchone()[0] or 0

    monthly_expense = conn.execute(
        "SELECT SUM(amount) FROM expenses WHERE user_id=? AND date LIKE ?",
        (current_user.id, current_month + "%")
    ).fetchone()[0] or 0

    # Filter
    start = request.args.get("start")
    end = request.args.get("end")

    query = "SELECT category, SUM(amount) FROM expenses WHERE user_id=?"
    params = [current_user.id]

    if start and end:
        query += " AND date BETWEEN ? AND ?"
        params.extend([start, end])

    query += " GROUP BY category"

    rows = conn.execute(query, params).fetchall()
    conn.close()

    categories = {row[0]: row[1] for row in rows}

    return render_template("index.html",
                           income=income,
                           expense=expense,
                           savings=savings,
                           categories=categories,
                           alert=alert,
                           monthly_income=monthly_income,
                           monthly_expense=monthly_expense)

# ---------------- ADD INCOME ---------------- #
@app.route("/add_income", methods=["POST"])
@login_required
def add_income():
    amount = float(request.form["amount"])

    conn = db.get_connection()
    conn.execute(
        "INSERT INTO income (user_id, amount, date) VALUES (?, ?, ?)",
        (current_user.id, amount, datetime.now().strftime("%Y-%m-%d"))
    )
    conn.commit()
    conn.close()

    return redirect(url_for("index"))

# ---------------- ADD EXPENSE ---------------- #
@app.route("/add_expense", methods=["POST"])
@login_required
def add_expense():
    amount = float(request.form["amount"])
    category = request.form["category"]

    conn = db.get_connection()
    conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date) VALUES (?, ?, ?, ?)",
        (current_user.id, amount, category, datetime.now().strftime("%Y-%m-%d"))
    )
    conn.commit()
    conn.close()

    return redirect(url_for("index"))

# ---------------- PROFILE ---------------- #
@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    conn = db.get_connection()

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        file = request.files["profile_pic"]

        filename = None

        if file and file.filename:
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        if username:
            conn.execute("UPDATE users SET username=? WHERE id=?",
                         (username, current_user.id))

        if password:
            hashed = generate_password_hash(password)
            conn.execute("UPDATE users SET password=? WHERE id=?",
                         (hashed, current_user.id))

        if filename:
            conn.execute("UPDATE users SET profile_pic=? WHERE id=?",
                         (filename, current_user.id))

        conn.commit()
        conn.close()

        return redirect(url_for("profile"))

    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (current_user.id,)
    ).fetchone()

    conn.close()

    return render_template("profile.html", user=user)

# ---------------- RUN ---------------- #
app.run(debug=True)