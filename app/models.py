from datetime import UTC, datetime

import bcrypt
from flask_login import UserMixin
from sqlalchemy import Index, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGBLOB

from .extensions import db


def utcnow():
    return datetime.now(UTC)


CATEGORIES = [
    "Gropa në rrugë", "Ndriçim publik", "Mbeturina/Ndotje", "Trotuare të dëmtuara",
    "Ujësjellës/Kanalizim", "Shenja trafiku/Sinjalizim", "Gjelbërim/Parqe",
    "Kafshë endacake", "Tjetër",
]
STATUSES = ["pending", "in_review", "in_progress", "resolved", "rejected"]
SETTLEMENTS = [
    "Viti", "Kllokot", "Pozharan", "Ramjan", "Smirë", "Sllatinë", "Letnicë",
    "Gërmovë", "Drobesh", "Sadovinë e Jerlive", "Skifteraj", "Kabash", "Tjetër",
]
STATUS_LABELS = {"pending": "Në pritje", "in_review": "Në shqyrtim", "in_progress": "Në proces", "resolved": "I zgjidhur", "rejected": "I refuzuar"}


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(160), nullable=False, default="")
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user", index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    reports = db.relationship("Report", back_populates="user", lazy=True)
    sent_messages = db.relationship("Message", foreign_keys="Message.sender_id", back_populates="sender", lazy=True)
    received_messages = db.relationship("Message", foreign_keys="Message.recipient_id", back_populates="recipient", lazy=True)

    def set_password(self, password):
        self.password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    def check_password(self, password):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), self.password_hash.encode("utf-8"))
        except (ValueError, TypeError):
            return False


class UserSession(db.Model):
    __tablename__ = "user_sessions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_token = db.Column(db.String(128), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    user = db.relationship("User")


class Report(db.Model):
    __tablename__ = "reports"
    __table_args__ = (Index("ix_reports_user_status", "user_id", "status"), Index("ix_reports_geo", "latitude", "longitude"), Index("ix_reports_created_category", "created_at", "category"))
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    tracking_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(80), nullable=False, default="Tjetër", index=True)
    category_confidence = db.Column(db.Float, default=0.0)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    address_text = db.Column(db.String(220))
    village = db.Column(db.String(120))
    department = db.Column(db.String(120))
    photo_path = db.Column(db.String(255))
    photo_display_path = db.Column(db.String(255))
    photo_source_path = db.Column(db.String(255))
    photo_url = db.Column(db.String(1024))
    photo_display_url = db.Column(db.String(1024))
    photo_width = db.Column(db.Integer)
    photo_height = db.Column(db.Integer)
    photo_mime = db.Column(db.String(80))
    # Render's free filesystem is ephemeral. Keep a durable copy in Aiven so
    # report photos survive restarts without requiring a Render disk.
    photo_blob = db.Column(db.LargeBinary().with_variant(LONGBLOB(), "mysql"))
    photo_display_blob = db.Column(db.LargeBinary().with_variant(LONGBLOB(), "mysql"))
    status = db.Column(db.String(30), nullable=False, default="pending", index=True)
    urgency_score = db.Column(db.Integer, default=25)
    duplicate_of = db.Column(db.Integer, db.ForeignKey("reports.id"), nullable=True)
    upvotes = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="reports")
    duplicate_parent = db.relationship("Report", remote_side=[id], backref="duplicates")
    history = db.relationship("ReportStatusHistory", back_populates="report", cascade="all, delete-orphan", order_by="ReportStatusHistory.changed_at.asc()")
    comments = db.relationship("Comment", back_populates="report", cascade="all, delete-orphan", order_by="Comment.created_at.asc()")
    messages = db.relationship("Message", back_populates="report", cascade="all, delete-orphan", order_by="Message.created_at.asc()")
    photos = db.relationship("ReportPhoto", back_populates="report", cascade="all, delete-orphan", order_by="ReportPhoto.id")

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def priority_label(self):
        return "Urgjente" if (self.urgency_score or 0) >= 75 else ("E lartë" if (self.urgency_score or 0) >= 45 else "Normal")

    @property
    def public_photo_url(self):
        return self.photo_url or (f"/raporto/{self.tracking_code}/foto" if self.photo_path else None)

    @property
    def public_photo_display_url(self):
        return self.photo_display_url or (f"/raporto/{self.tracking_code}/foto?variant=display" if self.photo_path else None)

    def to_dict(self, include_private=False):
        if self.photos:
            images = [f"/raporto/{self.tracking_code}/foto/{photo.id}?variant=display" for photo in self.photos]
        elif self.photo_path:
            images = [f"/raporto/{self.tracking_code}/foto?variant=display"]
        else:
            images = []
        result = {"id": self.id, "tracking_code": self.tracking_code, "title": self.title, "description": self.description, "category": self.category, "latitude": self.latitude, "longitude": self.longitude, "address_text": self.address_text, "village": self.village, "department": self.department, "photo_url": self.public_photo_url, "photo_display_url": self.public_photo_display_url, "images": images, "photo_width": self.photo_width, "photo_height": self.photo_height, "status": self.status, "status_label": self.status_label, "urgency_score": self.urgency_score, "priority_label": self.priority_label, "upvotes": self.upvotes, "created_at": self.created_at.isoformat() if self.created_at else None, "updated_at": self.updated_at.isoformat() if self.updated_at else None}
        if include_private:
            result["user"] = {"id": self.user.id, "username": self.user.username, "email": self.user.email} if self.user else None
        return result


class ReportPhoto(db.Model):
    __tablename__ = "report_photos"
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    photo_path = db.Column(db.String(255), nullable=False)
    photo_display_path = db.Column(db.String(255))
    photo_source_path = db.Column(db.String(255))
    photo_width = db.Column(db.Integer)
    photo_height = db.Column(db.Integer)
    photo_mime = db.Column(db.String(80))
    photo_blob = db.Column(db.LargeBinary().with_variant(LONGBLOB(), "mysql"))
    photo_display_blob = db.Column(db.LargeBinary().with_variant(LONGBLOB(), "mysql"))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    report = db.relationship("Report", back_populates="photos")


class ReportStatusHistory(db.Model):
    __tablename__ = "report_status_history"
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    old_status = db.Column(db.String(30))
    new_status = db.Column(db.String(30), nullable=False)
    changed_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    note = db.Column(db.String(500))
    changed_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    report = db.relationship("Report", back_populates="history")
    actor = db.relationship("User", foreign_keys=[changed_by])


class Comment(db.Model):
    __tablename__ = "comments"
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    text = db.Column(db.Text, nullable=False)
    is_public = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    report = db.relationship("Report", back_populates="comments")
    admin = db.relationship("User")


class ActivityLog(db.Model):
    __tablename__ = "activity_log"
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    action = db.Column(db.String(100), nullable=False)
    details = db.Column(db.Text)
    ip = db.Column(db.String(64))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    admin = db.relationship("User")


class Upvote(db.Model):
    __tablename__ = "report_upvotes"
    __table_args__ = (UniqueConstraint("report_id", "voter_key", name="uq_report_voter"),)
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    voter_key = db.Column(db.String(128), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)


class Message(db.Model):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_recipient", "recipient_id"),
        Index("ix_messages_report", "report_id"),
    )
    # SQLite (used by the isolated test suite) only auto-increments an INTEGER
    # rowid; MySQL keeps the production BIGINT-compatible definition.
    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True, autoincrement=True)
    report_id = db.Column(db.Integer, db.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    report = db.relationship("Report", back_populates="messages")
    sender = db.relationship("User", foreign_keys=[sender_id], back_populates="sent_messages")
    recipient = db.relationship("User", foreign_keys=[recipient_id], back_populates="received_messages")
