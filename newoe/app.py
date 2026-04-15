import os
import json
from datetime import datetime, date
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from groq import Groq

from models import db, User, Event, Application, Notification

# ─────────────────────────────────────────────
# App Configuration
# ─────────────────────────────────────────────
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///activity_tracker.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

# Groq client (reads GROQ_API_KEY from environment)
groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY", ""))


# ─────────────────────────────────────────────
# Auth Decorators
# ─────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("Admin access required.", "error")
            return redirect(url_for("student_dashboard"))
        return f(*args, **kwargs)
    return decorated


def student_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "student":
            return redirect(url_for("admin_dashboard"))
        return f(*args, **kwargs)
    return decorated


# ─────────────────────────────────────────────
# Groq AI Validator — The Core
# ─────────────────────────────────────────────
def validate_application(student_data: dict, event_rules: dict) -> dict:
    """
    Calls Groq API to validate whether a student's application
    matches the event's criteria. Returns a structured verdict.

    student_data: {
        "category": "participation" | "volunteer",
        "description": "...",
        "submission_date": "YYYY-MM-DD"
    }
    event_rules: {
        "title": "...",
        "event_date": "YYYY-MM-DD",
        "requirements": "...",
        "participation_points": int,
        "volunteer_points": int,
    }
    """
    if not os.environ.get("GROQ_API_KEY"):
        # Graceful fallback when no API key is set
        return {
            "verdict": "warning",
            "confidence": 50,
            "feedback": "AI validation skipped: GROQ_API_KEY not configured. Manual review required.",
            "issues": ["No API key"],
        }

    prompt = f"""You are a strict academic activity validator. Analyze whether a student's application is legitimate for the given event.

EVENT DETAILS:
- Title: {event_rules.get('title')}
- Date: {event_rules.get('event_date')}
- Requirements: {event_rules.get('requirements', 'General participation or volunteering')}
- Participation Points: {event_rules.get('participation_points')}
- Volunteer Points: {event_rules.get('volunteer_points')}

STUDENT'S APPLICATION:
- Category claimed: {student_data.get('category')}
- Submission date: {student_data.get('submission_date')}
- Description: {student_data.get('description')}

VALIDATION TASKS:
1. Does the description match the claimed category (participation vs. volunteer)?
2. Are there any date inconsistencies (e.g., applying for an event that hasn't happened yet, or the event date doesn't match claimed participation)?
3. Does the description plausibly match this specific event's requirements?
4. Flag any suspicious patterns (e.g., vague descriptions, copy-paste patterns, impossible claims).

Respond ONLY with a valid JSON object in this exact format:
{{
  "verdict": "match" | "mismatch" | "warning",
  "confidence": <integer 0-100>,
  "feedback": "<one clear sentence summary for admin>",
  "issues": ["<issue 1>", "<issue 2>"]
}}

verdict meanings:
- "match": Application appears legitimate and consistent
- "warning": Minor inconsistencies, needs admin attention
- "mismatch": Clear inconsistencies or criteria not met, likely invalid
"""

    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": "You are a precise academic validator. Always respond with valid JSON only, no markdown, no explanation outside the JSON.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=400,
        )

        raw = response.choices[0].message.content.strip()
        # Strip markdown fences if model wraps in them
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())

        # Validate required fields
        return {
            "verdict": result.get("verdict", "warning"),
            "confidence": max(0, min(100, int(result.get("confidence", 50)))),
            "feedback": result.get("feedback", "AI analysis complete."),
            "issues": result.get("issues", []),
        }

    except json.JSONDecodeError:
        return {
            "verdict": "warning",
            "confidence": 50,
            "feedback": "AI returned non-parseable response. Manual review required.",
            "issues": ["AI parse error"],
        }
    except Exception as e:
        return {
            "verdict": "warning",
            "confidence": 0,
            "feedback": f"AI validation error: {str(e)[:100]}. Manual review required.",
            "issues": [str(e)[:100]],
        }


# ─────────────────────────────────────────────
# Auth Routes
# ─────────────────────────────────────────────
@app.route("/")
def index():
    if "user_id" in session:
        if session.get("role") == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("student_dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            session["user_id"] = user.id
            session["role"] = user.role
            session["name"] = user.name
            flash(f"Welcome back, {user.name}!", "success")
            return redirect(url_for("admin_dashboard" if user.role == "admin" else "student_dashboard"))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        student_id = request.form.get("student_id", "").strip()
        role = request.form.get("role", "student")

        if User.query.filter_by(email=email).first():
            flash("Email already registered.", "error")
            return render_template("register.html")

        user = User(name=name, email=email, role=role, student_id=student_id or None)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        flash("Account created! Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ─────────────────────────────────────────────
# Student Routes
# ─────────────────────────────────────────────
@app.route("/student")
@student_required
def student_dashboard():
    user = User.query.get(session["user_id"])
    events = Event.query.order_by(Event.event_date.desc()).limit(10).all()
    applications = Application.query.filter_by(student_id=user.id).order_by(Application.submitted_at.desc()).all()

    # Notifications: personal + broadcasts (recipient_id is None)
    notifications = (
        Notification.query
        .filter(
            (Notification.recipient_id == user.id) | (Notification.recipient_id == None)
        )
        .order_by(Notification.created_at.desc())
        .limit(20)
        .all()
    )
    unread_count = sum(1 for n in notifications if not n.is_read)

    return render_template(
        "student_dashboard.html",
        user=user,
        events=events,
        applications=applications,
        notifications=notifications,
        unread_count=unread_count,
    )


@app.route("/student/apply", methods=["POST"])
@student_required
def submit_application():
    user = User.query.get(session["user_id"])
    event_id = request.form.get("event_id")
    category = request.form.get("category")
    description = request.form.get("description", "").strip()
    proof_link = request.form.get("proof_link", "").strip()

    event = Event.query.get_or_404(event_id)

    # Prevent duplicate applications
    existing = Application.query.filter_by(student_id=user.id, event_id=event.id).first()
    if existing:
        flash("You have already applied for this event.", "error")
        return redirect(url_for("student_dashboard"))

    # ── AI Validation ──
    student_data = {
        "category": category,
        "description": description,
        "submission_date": date.today().isoformat(),
    }
    event_rules = {
        "title": event.title,
        "event_date": event.event_date.isoformat(),
        "requirements": event.requirements or event.description,
        "participation_points": event.participation_points,
        "volunteer_points": event.volunteer_points,
    }
    ai_result = validate_application(student_data, event_rules)

    # Determine status based on AI verdict
    status = "pending"
    if ai_result["verdict"] == "mismatch" and ai_result["confidence"] >= 75:
        status = "ai_flagged"

    points_map = {"participation": event.participation_points, "volunteer": event.volunteer_points}

    app_record = Application(
        student_id=user.id,
        event_id=event.id,
        category=category,
        description=description,
        proof_link=proof_link or None,
        status=status,
        points_awarded=points_map.get(category, 0),
        ai_feedback=ai_result["feedback"],
        ai_verdict=ai_result["verdict"],
        ai_confidence=ai_result["confidence"],
    )
    db.session.add(app_record)

    # Notify student of submission result
    notif_msg = f"Your application for '{event.title}' has been submitted. AI Status: {ai_result['verdict'].upper()} ({ai_result['confidence']}% confidence)."
    notif = Notification(
        message=notif_msg,
        notification_type="info" if ai_result["verdict"] == "match" else "warning",
        recipient_id=user.id,
        related_event_id=event.id,
    )
    db.session.add(notif)
    db.session.commit()

    flash(f"Application submitted! {ai_result['feedback']}", "success" if ai_result["verdict"] == "match" else "warning")
    return redirect(url_for("student_dashboard"))


@app.route("/student/notifications/read", methods=["POST"])
@student_required
def mark_notifications_read():
    user_id = session["user_id"]
    Notification.query.filter(
        (Notification.recipient_id == user_id) | (Notification.recipient_id == None),
        Notification.is_read == False,
    ).update({"is_read": True})
    db.session.commit()
    return jsonify({"ok": True})


# ─────────────────────────────────────────────
# Admin Routes
# ─────────────────────────────────────────────
@app.route("/admin")
@admin_required
def admin_dashboard():
    events = Event.query.order_by(Event.created_at.desc()).all()
    pending_apps = (
        Application.query
        .filter(Application.status.in_(["pending", "ai_flagged"]))
        .order_by(Application.submitted_at.desc())
        .all()
    )
    all_apps = Application.query.order_by(Application.submitted_at.desc()).limit(50).all()
    students = User.query.filter_by(role="student").all()

    stats = {
        "total_students": len(students),
        "total_events": Event.query.count(),
        "pending_count": len(pending_apps),
        "approved_count": Application.query.filter_by(status="approved").count(),
        "flagged_count": Application.query.filter_by(status="ai_flagged").count(),
    }

    return render_template(
        "admin_dashboard.html",
        events=events,
        pending_apps=pending_apps,
        all_apps=all_apps,
        students=students,
        stats=stats,
    )


@app.route("/admin/events/create", methods=["POST"])
@admin_required
def create_event():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    event_date_str = request.form.get("event_date")
    location = request.form.get("location", "").strip()
    participation_points = int(request.form.get("participation_points", 0))
    volunteer_points = int(request.form.get("volunteer_points", 0))
    requirements = request.form.get("requirements", "").strip()

    event_date = datetime.strptime(event_date_str, "%Y-%m-%d").date()

    event = Event(
        title=title,
        description=description,
        event_date=event_date,
        location=location,
        participation_points=participation_points,
        volunteer_points=volunteer_points,
        requirements=requirements,
        created_by=session["user_id"],
    )
    db.session.add(event)
    db.session.flush()  # Get event.id before commit

    # Broadcast notification to ALL students
    students = User.query.filter_by(role="student").all()
    broadcast = Notification(
        message=f"📢 New Event: '{title}' on {event_date.strftime('%b %d, %Y')}. Earn up to {max(participation_points, volunteer_points)} points!",
        notification_type="event",
        recipient_id=None,  # broadcast
        related_event_id=event.id,
    )
    db.session.add(broadcast)
    db.session.commit()

    flash(f"Event '{title}' created and {len(students)} students notified.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/applications/<int:app_id>/review", methods=["POST"])
@admin_required
def review_application(app_id):
    application = Application.query.get_or_404(app_id)
    action = request.form.get("action")  # 'approve' or 'reject'
    admin_notes = request.form.get("admin_notes", "").strip()

    application.status = "approved" if action == "approve" else "rejected"
    application.admin_notes = admin_notes
    application.reviewed_at = datetime.utcnow()
    application.reviewed_by = session["user_id"]

    if action == "reject":
        application.points_awarded = 0

    # Notify student
    event_title = application.event.title
    msg = (
        f"✅ Your application for '{event_title}' was APPROVED! +{application.points_awarded} points."
        if action == "approve"
        else f"❌ Your application for '{event_title}' was rejected. {admin_notes or 'Contact admin for details.'}"
    )
    notif = Notification(
        message=msg,
        notification_type="success" if action == "approve" else "warning",
        recipient_id=application.student_id,
        related_application_id=application.id,
        related_event_id=application.event_id,
    )
    db.session.add(notif)
    db.session.commit()

    flash(f"Application {action}d successfully.", "success")
    return redirect(url_for("admin_dashboard"))


# ─────────────────────────────────────────────
# API Endpoints (AJAX)
# ─────────────────────────────────────────────
@app.route("/api/ai-preview", methods=["POST"])
@login_required
def ai_preview():
    """Live AI feedback endpoint called from the student form."""
    data = request.get_json()
    event_id = data.get("event_id")
    category = data.get("category")
    description = data.get("description", "")

    if not event_id or not description or len(description) < 30:
        return jsonify({"verdict": "pending", "feedback": "Keep typing... (min 30 chars for AI analysis)", "confidence": 0})

    event = Event.query.get(event_id)
    if not event:
        return jsonify({"error": "Event not found"}), 404

    student_data = {
        "category": category,
        "description": description,
        "submission_date": date.today().isoformat(),
    }
    event_rules = {
        "title": event.title,
        "event_date": event.event_date.isoformat(),
        "requirements": event.requirements or event.description,
        "participation_points": event.participation_points,
        "volunteer_points": event.volunteer_points,
    }

    result = validate_application(student_data, event_rules)
    return jsonify(result)


@app.route("/api/events", methods=["GET"])
@login_required
def get_events():
    events = Event.query.order_by(Event.event_date.desc()).all()
    return jsonify([e.to_dict() for e in events])


@app.route("/api/student/stats", methods=["GET"])
@student_required
def student_stats():
    user = User.query.get(session["user_id"])
    return jsonify(user.to_dict())


# ─────────────────────────────────────────────
# DB Init & Seed
# ─────────────────────────────────────────────
def seed_database():
    """Create demo admin and student accounts if none exist."""
    if User.query.count() == 0:
        admin = User(name="Admin User", email="admin@college.edu", role="admin")
        admin.set_password("admin123")

        student1 = User(name="Priya Sharma", email="priya@student.edu", role="student", student_id="STU001")
        student1.set_password("student123")

        student2 = User(name="Arjun Nair", email="arjun@student.edu", role="student", student_id="STU002")
        student2.set_password("student123")

        db.session.add_all([admin, student1, student2])
        db.session.flush()

        # Seed an event
        evt = Event(
            title="Annual Tech Fest 2025",
            description="College annual technology festival with workshops, hackathons and competitions.",
            event_date=date(2025, 11, 15),
            location="Main Auditorium",
            participation_points=10,
            volunteer_points=20,
            requirements="Student must have attended sessions or volunteered in event setup/management.",
            created_by=admin.id,
        )
        db.session.add(evt)
        db.session.flush()

        notif = Notification(
            message="📢 New Event: 'Annual Tech Fest 2025' on Nov 15, 2025. Earn up to 20 points!",
            notification_type="event",
            recipient_id=None,
            related_event_id=evt.id,
        )
        db.session.add(notif)
        db.session.commit()
        print("✅ Demo data seeded. Admin: admin@college.edu / admin123 | Student: priya@student.edu / student123")


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        seed_database()
    app.run(debug=True, port=5000)