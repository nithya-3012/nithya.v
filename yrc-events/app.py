from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from datetime import datetime
import os
import secrets
import csv
import io
from functools import wraps
from flask import make_response
from datetime import timedelta

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "yrc-events-development-key")
DATABASE = os.path.join(app.root_path, "yrc_events.db")
app.config.update(PERMANENT_SESSION_LIFETIME=timedelta(hours=2), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'student',
            department TEXT,
            year TEXT,
            phone TEXT,
            roll_number TEXT,
            blocked INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT,
            venue TEXT,
            event_date TEXT,
            event_time TEXT,
            description TEXT,
            capacity INTEGER DEFAULT 100,
            status TEXT DEFAULT 'upcoming'
        );
        CREATE TABLE IF NOT EXISTS participations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            event_id INTEGER NOT NULL,
            registered_at TEXT,
            attended INTEGER DEFAULT 0,
            attendance_status TEXT DEFAULT 'pending',
            UNIQUE(user_id, event_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(event_id) REFERENCES events(id)
        );
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message TEXT NOT NULL,
            audience TEXT DEFAULT 'all',
            created_at TEXT,
            event_id INTEGER,
            title TEXT
        );
        CREATE TABLE IF NOT EXISTS alert_reads (
            user_id INTEGER NOT NULL,
            alert_id INTEGER NOT NULL,
            UNIQUE(user_id,alert_id)
        );
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            event_id INTEGER,
            rating INTEGER NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(event_id) REFERENCES events(id)
        );
    """)

    for statement in (
        "ALTER TABLE users ADD COLUMN roll_number TEXT",
        "ALTER TABLE users ADD COLUMN blocked INTEGER DEFAULT 0",
        "ALTER TABLE participations ADD COLUMN attendance_status TEXT DEFAULT 'pending'",
        "ALTER TABLE alerts ADD COLUMN event_id INTEGER",
        "ALTER TABLE alerts ADD COLUMN title TEXT",
    ):
        try:
            conn.execute(statement)
        except sqlite3.OperationalError:
            pass

    conn.execute("CREATE TABLE IF NOT EXISTS alert_reads (user_id INTEGER NOT NULL, alert_id INTEGER NOT NULL, UNIQUE(user_id,alert_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,event_id INTEGER,rating INTEGER NOT NULL,message TEXT NOT NULL,created_at TEXT,FOREIGN KEY(user_id) REFERENCES users(id),FOREIGN KEY(event_id) REFERENCES events(id))")
    conn.execute("UPDATE events SET category='Blood donation' WHERE title='Blood Donation Drive' AND category='Health'")
    conn.execute("UPDATE events SET category='Community service' WHERE title='Beach Cleanup' AND category='Environment'")
    conn.execute("UPDATE events SET category='Health awareness' WHERE title='First Aid Workshop' AND category='Training'")

    admin = conn.execute("SELECT id FROM users WHERE email = ?", ("admin@yrc.com",)).fetchone()
    if not admin:
        conn.execute("INSERT INTO users(name,email,password,role,department,blocked) VALUES(?,?,?,?,?,0)",
                     ("YRC Administrator", "admin@yrc.com", generate_password_hash("admin123"), "admin", "YRC"))

    student = conn.execute("SELECT id FROM users WHERE email = ?", ("student@yrc.edu",)).fetchone()
    if not student:
        conn.execute("INSERT INTO users(name,email,password,role,department,year,roll_number,phone,blocked) VALUES(?,?,?,?,?,?,?,?,0)",
                     ("Riya Sharma", "student@yrc.edu", generate_password_hash("student123"), "student", "CSE", "III Year", "21CS001", "9876543210"))
    if conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
        conn.execute("INSERT INTO events(title,category,venue,event_date,event_time,description,capacity,status) VALUES(?,?,?,?,?,?,?,?)",
                     ("Blood Donation Drive", "Blood donation", "Central Auditorium", "2026-12-12", "09:00", "Join us for a campus blood donation drive in partnership with the city blood bank.", 120, "upcoming"))
        conn.execute("INSERT INTO events(title,category,venue,event_date,event_time,description,capacity,status) VALUES(?,?,?,?,?,?,?,?)",
                     ("Beach Cleanup", "Community service", "Marina Beach", "2026-12-20", "07:00", "A community cleanup to restore the beach and protect marine life.", 80, "upcoming"))
        conn.execute("INSERT INTO events(title,category,venue,event_date,event_time,description,capacity,status) VALUES(?,?,?,?,?,?,?,?)",
                     ("First Aid Workshop", "Health awareness", "YRC Seminar Hall", "2026-11-28", "10:30", "Hands-on first aid training with certified volunteers.", 60, "completed"))
    conn.commit()
    conn.close()


init_db()


def create_alert(conn, title, message, audience="all", event_id=None):
    conn.execute("INSERT INTO alerts(title,message,audience,event_id,created_at) VALUES(?,?,?,?,?)",
                 (title, message, audience, event_id, datetime.now().strftime("%Y-%m-%d %H:%M")))


def current_user():
    if "user_id" not in session:
        return None
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    conn.close()
    return user


def login_required(admin=False):
    def decorator(fn):
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth", mode="login"))
            if admin and user["role"] != "admin":
                abort(403)
            return fn(*args, **kwargs)
        wrapped.__name__ = fn.__name__
        return wrapped
    return decorator


@app.before_request
def security_checks():
    if "user_id" in session:
        session.permanent = True
        conn = get_db()
        user = conn.execute("SELECT blocked FROM users WHERE id=?", (session["user_id"],)).fetchone()
        conn.close()
        if not user or user["blocked"]:
            session.clear()
            flash("Your account is blocked or no longer available.", "danger")
            return redirect(url_for("auth", mode="login"))


@app.before_request
def csrf_check():
    if request.method == "GET":
        session.setdefault("csrf_token", secrets.token_hex(16))
    elif request.form.get("csrf_token") != session.get("csrf_token"):
        abort(403)


@app.context_processor
def csrf_token():
    return {"csrf_token": session.get("csrf_token", "")}


@app.context_processor
def inject_user():
    return {"current_user": current_user(), "current_date": datetime.now().strftime("%Y-%m-%d")}


@app.context_processor
def unread_alert_count():
    user = current_user()
    if not user:
        return {"unread_alerts": 0}
    conn = get_db()
    count = conn.execute("""SELECT COUNT(*) FROM alerts a
        LEFT JOIN participations p ON p.event_id=a.event_id AND p.user_id=?
        LEFT JOIN alert_reads r ON r.alert_id=a.id AND r.user_id=?
        WHERE r.alert_id IS NULL AND (a.audience='all' OR (a.audience='event' AND p.id IS NOT NULL))""", (user["id"], user["id"])).fetchone()[0]
    conn.close()
    return {"unread_alerts": count}


@app.route("/")
def landing():
    conn = get_db()
    today = datetime.now().strftime("%Y-%m-%d")
    events = conn.execute("SELECT * FROM events WHERE status='upcoming' AND event_date>=? ORDER BY event_date LIMIT 3", (today,)).fetchall()
    conn.close()
    return render_template("landing.html", events=events)


@app.route("/auth", methods=["GET", "POST"])
def auth():
    mode = request.args.get("mode", "login")
    selected_role = request.args.get("role", "")
    if request.method == "POST":
        action = request.form.get("action", mode)
        conn = get_db()
        if action == "register":
            name = request.form["name"].strip()
            email = request.form["email"].strip().lower()
            password = request.form["password"]
            department = request.form.get("department", "").strip()
            roll_number = request.form.get("roll_number", "").strip()
            phone = request.form.get("phone", "").strip()
            if not name or not roll_number or not department or not phone:
                flash("All registration fields are required.", "danger")
            elif len(password) < 8:
                flash("Password must be at least 8 characters.", "danger")
            elif not phone.isdigit() or len(phone) < 7:
                flash("Enter a valid phone number.", "danger")
            elif "@" not in email or "." not in email:
                flash("Enter a valid email address.", "danger")
            elif conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
                flash("An account with this email already exists.", "danger")
            else:
                conn.execute("INSERT INTO users(name,email,password,role,department,roll_number,phone,blocked) VALUES(?,?,?,?,?,?,?,0)",
                             (name, email, generate_password_hash(password), "student", department, roll_number, phone))
                conn.commit()
                user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                session["user_id"] = user["id"]
                session.permanent = True
                conn.close()
                flash("Welcome to YRC Events!", "success")
                return redirect(url_for("home"))
        else:
            email = request.form["email"].strip().lower()
            password = request.form["password"]
            user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            conn.close()
            if user and not user["blocked"] and check_password_hash(user["password"], password):
                if selected_role == "admin" and user["role"] != "admin":
                    flash("This account is not an administrator.", "danger")
                    conn.close()
                    return redirect(url_for("auth", mode="login", role="admin"))
                if selected_role == "student" and user["role"] != "student":
                    flash("This account is not a student account.", "danger")
                    conn.close()
                    return redirect(url_for("auth", mode="login", role="student"))
                session["user_id"] = user["id"]
                session.permanent = True
                flash("Signed in successfully.", "success")
                return redirect(url_for("home"))
            flash("Invalid email or password.", "danger")
    return render_template("auth.html", mode=mode)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("landing"))


@app.route("/events")
def events():
    conn = get_db()
    category = request.args.get("category", "All")
    query = "SELECT * FROM events"
    params = []
    if category != "All":
        query += " WHERE category=?"
        params.append(category)
    query += " ORDER BY event_date"
    items = conn.execute(query, params).fetchall()
    categories = conn.execute("SELECT DISTINCT category FROM events ORDER BY category").fetchall()
    user = current_user()
    registered_ids = set()
    if user:
        for row in conn.execute("SELECT event_id FROM participations WHERE user_id=?", (user["id"],)).fetchall():
            registered_ids.add(row["event_id"])
    counts = {row["event_id"]: row["count"] for row in conn.execute("SELECT event_id,COUNT(*) count FROM participations GROUP BY event_id").fetchall()}
    conn.close()
    return render_template("events.html", events=items, categories=categories, selected=category, registered_ids=registered_ids, counts=counts)


@app.route("/events/<int:event_id>")
def event_detail(event_id):
    conn = get_db()
    event = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if not event:
        conn.close()
        abort(404)
    registered = False
    attendance_status = "pending"
    count = conn.execute("SELECT COUNT(*) FROM participations WHERE event_id=?", (event_id,)).fetchone()[0]
    user = current_user()
    if user:
        participation = conn.execute("SELECT id,attendance_status FROM participations WHERE user_id=? AND event_id=?", (user["id"], event_id)).fetchone()
        if participation:
            registered = True
            attendance_status = participation["attendance_status"] or "pending"
    conn.close()
    return render_template("event_detail.html", event=event, registered=registered, attendance_status=attendance_status, count=count)


@app.route("/events/<int:event_id>/participate", methods=["POST"])
@login_required()
def participate(event_id):
    user = current_user()
    conn = get_db()
    event = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if not event:
        conn.close()
        abort(404)
    count = conn.execute("SELECT COUNT(*) FROM participations WHERE event_id=?", (event_id,)).fetchone()[0]
    exists = conn.execute("SELECT id FROM participations WHERE user_id=? AND event_id=?", (user["id"], event_id)).fetchone()
    if exists:
        status = exists["attendance_status"] if "attendance_status" in exists.keys() else "pending"
        if status != "pending":
            flash("Registration cannot be cancelled after attendance is recorded.", "danger")
        else:
            conn.execute("DELETE FROM participations WHERE user_id=? AND event_id=?", (user["id"], event_id))
            conn.commit()
            flash("Registration cancelled.", "success")
    elif datetime.strptime(event["event_date"] + " " + (event["event_time"] or "00:00"), "%Y-%m-%d %H:%M") < datetime.now():
        flash("This event has already ended.", "danger")
    elif count >= event["capacity"]:
        flash("This event is full.", "danger")
    else:
        conn.execute("INSERT INTO participations(user_id,event_id,registered_at,attended,attendance_status) VALUES(?,?,?,?,?)",
                     (user["id"], event_id, datetime.now().strftime("%Y-%m-%d %H:%M"), 0, "pending"))
        create_alert(conn, "Registration confirmed", f"You are registered for {event['title']}.", "event", event_id)
        conn.commit()
        flash("You are registered successfully!", "success")
    conn.close()
    return redirect(url_for("event_detail", event_id=event_id))


@app.route("/participation")
@login_required()
def participation():
    user = current_user()
    conn = get_db()
    rows = conn.execute("""SELECT e.*, p.attended, p.attendance_status, p.registered_at
                           FROM participations p JOIN events e ON e.id=p.event_id
                           WHERE p.user_id=? ORDER BY e.event_date""", (user["id"],)).fetchall()
    conn.close()
    return render_template("participation.html", participations=rows)


@app.route("/feedback", methods=["GET", "POST"])
@login_required()
def feedback():
    user = current_user()
    if user["role"] != "student":
        abort(403)

    conn = get_db()
    if request.method == "POST":
        event_id = request.form.get("event_id")
        event_id = int(event_id) if event_id else None
        rating = int(request.form.get("rating", "0") or 0)
        message = request.form.get("message", "").strip()

        if event_id:
            valid_event = conn.execute("SELECT id FROM events WHERE id=?", (event_id,)).fetchone()
            if not valid_event:
                conn.close()
                flash("Choose a valid event.", "danger")
                return redirect(url_for("feedback"))
        if rating < 1 or rating > 5:
            flash("Select a rating from 1 to 5.", "danger")
        elif len(message) < 5:
            flash("Feedback must be at least 5 characters.", "danger")
        else:
            conn.execute("INSERT INTO feedback(user_id,event_id,rating,message,created_at) VALUES(?,?,?,?,?)",
                         (user["id"], event_id, rating, message, datetime.now().strftime("%Y-%m-%d %H:%M")))
            event_name = conn.execute("SELECT title FROM events WHERE id=?", (event_id,)).fetchone() if event_id else None
            create_alert(conn, "New student feedback", f"{user['name']} submitted {rating}/5 feedback" + (f" for {event_name['title']}" if event_name else " for YRC."), "all", event_id)
            conn.commit()
            flash("Feedback submitted successfully.", "success")
            conn.close()
            return redirect(url_for("feedback"))

    events = conn.execute("""SELECT DISTINCT e.* FROM participations p
                             JOIN events e ON e.id=p.event_id
                             WHERE p.user_id=? ORDER BY e.event_date DESC""", (user["id"],)).fetchall()
    rows = conn.execute("""SELECT f.*,e.title FROM feedback f
                           LEFT JOIN events e ON e.id=f.event_id
                           WHERE f.user_id=? ORDER BY f.id DESC""", (user["id"],)).fetchall()
    average = conn.execute("SELECT AVG(rating) FROM feedback WHERE user_id=?", (user["id"],)).fetchone()[0]
    conn.close()
    return render_template("feedback.html", events=events, feedback=rows, average=round(average or 0, 1), total=len(rows))


@app.route("/alerts")
@login_required()
def alerts():
    user = current_user()
    conn = get_db()
    rows = conn.execute("""SELECT a.* FROM alerts a
        LEFT JOIN participations p ON p.event_id=a.event_id AND p.user_id=?
        WHERE a.audience='all' OR (a.audience='event' AND p.id IS NOT NULL)
        ORDER BY a.id DESC""", (user["id"],)).fetchall()
    for row in rows:
        conn.execute("INSERT OR IGNORE INTO alert_reads(user_id,alert_id) VALUES(?,?)", (user["id"], row["id"]))
    conn.commit()
    conn.close()
    unread = 0
    return render_template("alerts.html", alerts=rows, unread=unread)


@app.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():
    user = current_user()
    if request.method == "POST":
        conn = get_db()
        conn.execute("UPDATE users SET name=?,department=?,year=?,phone=? WHERE id=?",
                     (request.form["name"], request.form.get("department", ""), request.form.get("year", ""), request.form.get("phone", ""), user["id"]))
        password = request.form.get("password", "").strip()
        if len(password) > 0:
            if len(password) < 8:
                flash("Password must be at least 8 characters.", "danger")
                return redirect(url_for("profile"))
            conn.execute("UPDATE users SET password=? WHERE id=?", (generate_password_hash(password), user["id"]))
        conn.commit()
        conn.close()
        flash("Profile updated.", "success")
        return redirect(url_for("profile"))
    conn = get_db()
    stats = conn.execute("""SELECT
        (SELECT COUNT(*) FROM participations WHERE user_id=?),
        (SELECT COUNT(*) FROM participations WHERE user_id=? AND attended=1)""", (user["id"], user["id"])).fetchone()
    conn.close()
    return render_template("profile.html", stats=stats)


@app.route("/admin")
@login_required(admin=True)
def admin_dashboard():
    conn = get_db()
    today = datetime.now().strftime("%Y-%m-%d")
    stats = {
      "events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
      "upcoming": conn.execute("SELECT COUNT(*) FROM events WHERE event_date>=?", (today,)).fetchone()[0],
      "students": conn.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0],
      "registrations": conn.execute("SELECT COUNT(*) FROM participations").fetchone()[0],
      "notifications": conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0],
      "attendance": conn.execute("SELECT COUNT(*) FROM participations WHERE attendance_status='present'").fetchone()[0],
    }
    attendance_total = conn.execute("SELECT COUNT(*) FROM participations WHERE attendance_status!='pending'").fetchone()[0]
    stats["attendance_rate"] = round(stats["attendance"] * 100 / attendance_total) if attendance_total else 0
    event_rows = conn.execute("""SELECT e.*,COUNT(p.id) registered_count,
      SUM(CASE WHEN p.attendance_status='present' THEN 1 ELSE 0 END) present_count,
      SUM(CASE WHEN p.attendance_status='absent' THEN 1 ELSE 0 END) absent_count
      FROM events e LEFT JOIN participations p ON p.event_id=e.id GROUP BY e.id ORDER BY e.event_date DESC""").fetchall()
    recent = conn.execute("""SELECT u.name,u.roll_number,e.title,p.registered_at FROM participations p
      JOIN users u ON u.id=p.user_id JOIN events e ON e.id=p.event_id ORDER BY p.id DESC LIMIT 5""").fetchall()
    alerts = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 5").fetchall()
    conn.close()
    return render_template("admin_dashboard.html", stats=stats, event_rows=event_rows, recent=recent, alerts=alerts)


@app.route("/admin/export/events")
@login_required(admin=True)
def export_events():
    conn = get_db()
    rows = conn.execute("""SELECT e.title,e.category,e.event_date,e.event_time,e.venue,e.capacity,
                           COUNT(p.id) registered_count,
                           SUM(CASE WHEN p.attendance_status='present' THEN 1 ELSE 0 END) present_count,
                           SUM(CASE WHEN p.attendance_status='absent' THEN 1 ELSE 0 END) absent_count
                           FROM events e LEFT JOIN participations p ON p.event_id=e.id
                           GROUP BY e.id ORDER BY e.event_date""").fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Event","Category","Date","Time","Venue","Capacity","Registered","Present","Absent"])
    for row in rows:
        writer.writerow([row["title"],row["category"],row["event_date"],row["event_time"],
                         row["venue"],row["capacity"],row["registered_count"],
                         row["present_count"] or 0,row["absent_count"] or 0])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=yrc_events.csv"
    response.headers["Content-Type"] = "text/csv"
    return response


@app.route("/admin/events")
@login_required(admin=True)
def admin_events():
    conn = get_db()
    rows = conn.execute("SELECT * FROM events ORDER BY event_date").fetchall()
    conn.close()
    return render_template("admin_events.html", events=rows)


@app.route("/admin/events/new", methods=["GET", "POST"])
@app.route("/admin/events/<int:event_id>/edit", methods=["GET", "POST"])
@login_required(admin=True)
def event_form(event_id=None):
    conn = get_db()
    event = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone() if event_id else None
    if request.method == "POST":
        fields = (request.form["title"], request.form["category"], request.form["venue"], request.form["event_date"], request.form["event_time"], request.form["description"], int(request.form["capacity"]), request.form["status"])
        if event_id:
            conn.execute("""UPDATE events SET title=?,category=?,venue=?,event_date=?,event_time=?,description=?,capacity=?,status=? WHERE id=?""", fields + (event_id,))
            create_alert(conn, "Event updated", f"{fields[0]} has been updated. Please review the latest date, venue and details.", "event", event_id)
            message = "Event updated successfully."
        else:
            conn.execute("INSERT INTO events(title,category,venue,event_date,event_time,description,capacity,status) VALUES(?,?,?,?,?,?,?,?)", fields)
            create_alert(conn, "New YRC event", "A new event has been published: " + fields[0], "all", None)
            message = "Event created successfully."
        conn.commit()
        conn.close()
        flash(message, "success")
        return redirect(url_for("admin_events"))
    conn.close()
    return render_template("event_form.html", event=event)


@app.route("/admin/events/<int:event_id>/delete", methods=["POST"])
@login_required(admin=True)
def delete_event(event_id):
    conn = get_db()
    event = conn.execute("SELECT title FROM events WHERE id=?", (event_id,)).fetchone()
    if event:
        create_alert(conn, "Event cancelled", f"The event '{event['title']}' has been cancelled.", "all", None)
    conn.execute("DELETE FROM participations WHERE event_id=?", (event_id,))
    conn.execute("DELETE FROM events WHERE id=?", (event_id,))
    conn.commit()
    conn.close()
    flash("Event deleted.", "success")
    return redirect(url_for("admin_events"))


@app.route("/admin/attendance", methods=["GET"])
@app.route("/admin/events/<int:event_id>/attendance", methods=["GET", "POST"])
@login_required(admin=True)
def attendance(event_id=None):
    conn = get_db()
    events = conn.execute("SELECT * FROM events ORDER BY event_date DESC").fetchall()
    event = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone() if event_id else (events[0] if events else None)
    if not event:
        conn.close()
        return render_template("attendance.html", event=None, events=events, rows=[])
    if request.method == "POST":
        action = request.form.get("action")
        if action == "mark_all":
            changed = conn.execute("SELECT COUNT(*) FROM participations WHERE event_id=? AND attendance_status='pending'", (event["id"],)).fetchone()[0]
            conn.execute("UPDATE participations SET attended=1,attendance_status='present' WHERE event_id=? AND attendance_status='pending'", (event["id"],))
            if changed:
                create_alert(conn, "Attendance updated", f"All unmarked students for {event['title']} were marked present.", "event", event["id"])
        elif action == "clear_all":
            changed = conn.execute("SELECT COUNT(*) FROM participations WHERE event_id=? AND attendance_status!='pending'", (event["id"],)).fetchone()[0]
            conn.execute("UPDATE participations SET attended=0,attendance_status='pending' WHERE event_id=?", (event["id"],))
            if changed:
                create_alert(conn, "Attendance cleared", f"Attendance marks for {event['title']} were cleared.", "event", event["id"])
        else:
            user_id = request.form.get("user_id")
            status = request.form.get("status")
            if user_id and status in ("present", "absent", "pending"):
                conn.execute("UPDATE participations SET attended=?,attendance_status=? WHERE event_id=? AND user_id=?",
                             (1 if status == "present" else 0, status, event["id"], user_id))
                status_label = "Attendance pending" if status == "pending" else status.capitalize()
                create_alert(conn, "Attendance updated", f"Your attendance for {event['title']} is now: {status_label}.", "event", event["id"])
        conn.commit()
        flash("Attendance updated.", "success")
    if request.args.get("export"):
        rows = conn.execute("""SELECT u.roll_number,u.name,u.department,p.attendance_status FROM participations p JOIN users u ON u.id=p.user_id WHERE p.event_id=? ORDER BY u.name""", (event["id"],)).fetchall()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Roll Number","Name","Department","Attendance"])
        for row in rows:
            writer.writerow([row["roll_number"], row["name"], row["department"], row["attendance_status"]])
        response = make_response(output.getvalue())
        response.headers["Content-Disposition"] = f"attachment; filename=attendance_{event['id']}.csv"
        response.headers["Content-Type"] = "text/csv"
        conn.close()
        return response
    conn.execute("UPDATE participations SET attendance_status='pending' WHERE attendance_status IS NULL")
    conn.execute("UPDATE participations SET attended=0 WHERE attended IS NULL")
    conn.commit()
    rows = conn.execute("""SELECT u.*,p.attendance_status,p.attended,p.registered_at
                           FROM participations p JOIN users u ON u.id=p.user_id
                           WHERE p.event_id=? AND u.blocked=0 ORDER BY u.name""", (event["id"],)).fetchall()
    conn.close()
    return render_template("attendance.html", event=event, events=events, rows=rows)


@app.route("/admin/notify", methods=["GET", "POST"])
@login_required(admin=True)
def notify():
    conn = get_db()
    if request.method == "POST":
        audience = request.form.get("audience", "all")
        event_id = int(request.form["event_id"] or 0) if request.form.get("event_id") else None
        title = request.form["title"].strip()
        message = request.form["message"].strip()
        if audience == "event" and (event_id is None or not conn.execute("SELECT id FROM events WHERE id=?", (event_id,)).fetchone()):
            flash("Choose a valid event for this notification.", "danger")
            conn.close()
            return redirect(url_for("notify"))
        if not title or not message:
            flash("Title and message are required.", "danger")
        else:
            conn.execute("INSERT INTO alerts(title,message,audience,event_id,created_at) VALUES(?,?,?,?,?)",
                         (title, message, audience, event_id if audience == "event" else None, datetime.now().strftime("%Y-%m-%d %H:%M")))
            conn.commit()
            flash("Notification sent.", "success")
            conn.close()
            return redirect(url_for("notify"))
    rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC").fetchall()
    events = conn.execute("SELECT * FROM events ORDER BY event_date DESC").fetchall()
    conn.close()
    return render_template("notify.html", alerts=rows, events=events)


@app.route("/admin/feedback")
@login_required(admin=True)
def admin_feedback():
    conn = get_db()
    rows = conn.execute("""SELECT f.*,u.name,u.roll_number,u.department,e.title AS event_title
                           FROM feedback f
                           JOIN users u ON u.id=f.user_id
                           LEFT JOIN events e ON e.id=f.event_id
                           ORDER BY f.id DESC""").fetchall()
    average = conn.execute("SELECT AVG(rating) FROM feedback").fetchone()[0]
    conn.close()
    return render_template("admin_feedback.html", feedback=rows,
                           average=round(average or 0, 1), total=len(rows))


@app.route("/admin/students")
@login_required(admin=True)
def students():
    conn = get_db()
    rows = conn.execute("""SELECT u.*,COUNT(DISTINCT p.id) registered_count,
        SUM(CASE WHEN p.attendance_status='present' THEN 1 ELSE 0 END) attended_count
        FROM users u LEFT JOIN participations p ON p.user_id=u.id
        WHERE u.role='student' GROUP BY u.id ORDER BY u.name""").fetchall()
    conn.close()
    return render_template("students.html", students=rows)


@app.route("/admin/students/<int:user_id>/toggle", methods=["POST"])
@login_required(admin=True)
def toggle_student(user_id):
    conn = get_db()
    row = conn.execute("SELECT blocked FROM users WHERE id=? AND role='student'", (user_id,)).fetchone()
    if row:
        conn.execute("UPDATE users SET blocked=? WHERE id=?", (0 if row["blocked"] else 1, user_id))
        conn.commit()
        flash("Student account updated.", "success")
    conn.close()
    return redirect(url_for("students"))


@app.route("/home")
@login_required()
def home():
    user = current_user()
    if user["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    return redirect(url_for("events"))


@app.errorhandler(403)
def forbidden(error):
    return render_template("base.html", error="403"), 403


@app.errorhandler(404)
def not_found(error):
    return render_template("base.html", error="404"), 404


if __name__ == "__main__":
    app.run(debug=True)
