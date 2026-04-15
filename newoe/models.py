from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student")  # 'student' or 'admin'
    student_id = db.Column(db.String(50), unique=True, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    applications = db.relationship("Application", backref="student", lazy=True, foreign_keys="Application.student_id")
    notifications = db.relationship("Notification", backref="recipient", lazy=True, foreign_keys="Notification.recipient_id")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def total_points(self):
        approved = Application.query.filter_by(student_id=self.id, status="approved").all()
        return sum(a.points_awarded or 0 for a in approved)

    @property
    def participation_points(self):
        approved = Application.query.filter_by(student_id=self.id, status="approved", category="participation").all()
        return sum(a.points_awarded or 0 for a in approved)

    @property
    def volunteer_points(self):
        approved = Application.query.filter_by(student_id=self.id, status="approved", category="volunteer").all()
        return sum(a.points_awarded or 0 for a in approved)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
            "student_id": self.student_id,
            "total_points": self.total_points,
            "participation_points": self.participation_points,
            "volunteer_points": self.volunteer_points,
        }


class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    event_date = db.Column(db.Date, nullable=False)
    location = db.Column(db.String(200), nullable=True)
    participation_points = db.Column(db.Integer, nullable=False, default=0)
    volunteer_points = db.Column(db.Integer, nullable=False, default=0)
    max_participants = db.Column(db.Integer, nullable=True)
    requirements = db.Column(db.Text, nullable=True)  # Event-specific criteria for AI
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    applications = db.relationship("Application", backref="event", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "event_date": self.event_date.isoformat() if self.event_date else None,
            "location": self.location,
            "participation_points": self.participation_points,
            "volunteer_points": self.volunteer_points,
            "requirements": self.requirements,
            "created_at": self.created_at.isoformat(),
        }


class Application(db.Model):
    __tablename__ = "applications"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    category = db.Column(db.String(50), nullable=False)  # 'participation' or 'volunteer'
    description = db.Column(db.Text, nullable=False)
    proof_link = db.Column(db.String(500), nullable=True)
    status = db.Column(db.String(30), nullable=False, default="pending")  # pending, ai_flagged, approved, rejected
    points_awarded = db.Column(db.Integer, nullable=True)
    ai_feedback = db.Column(db.Text, nullable=True)
    ai_verdict = db.Column(db.String(30), nullable=True)  # match, mismatch, warning
    ai_confidence = db.Column(db.Integer, nullable=True)  # 0-100
    admin_notes = db.Column(db.Text, nullable=True)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "student_name": self.student.name if self.student else "Unknown",
            "event_id": self.event_id,
            "event_title": self.event.title if self.event else "Unknown",
            "category": self.category,
            "description": self.description,
            "proof_link": self.proof_link,
            "status": self.status,
            "points_awarded": self.points_awarded,
            "ai_feedback": self.ai_feedback,
            "ai_verdict": self.ai_verdict,
            "ai_confidence": self.ai_confidence,
            "admin_notes": self.admin_notes,
            "submitted_at": self.submitted_at.isoformat(),
            "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
        }


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(50), nullable=False, default="info")  # info, success, warning, event
    recipient_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)  # None = broadcast to all
    related_event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=True)
    related_application_id = db.Column(db.Integer, db.ForeignKey("applications.id"), nullable=True)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "message": self.message,
            "notification_type": self.notification_type,
            "is_read": self.is_read,
            "related_event_id": self.related_event_id,
            "related_application_id": self.related_application_id,
            "created_at": self.created_at.isoformat(),
        }