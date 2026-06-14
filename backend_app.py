"""
SRMS - Student Result Management System
Backend: Python Flask + PostgreSQL (AWS RDS) + AWS S3
Author: Fenk Modi
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import (
    JWTManager, create_access_token,
    jwt_required, get_jwt_identity
)
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import boto3
import os
from dotenv import load_dotenv
from functools import wraps

load_dotenv()

app = Flask(__name__)
CORS(app)

# ── Config ────────────────────────────────────────────────────────────────────
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY", "change-this-in-production")
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=8)

db = SQLAlchemy(app)
jwt = JWTManager(app)

# ── AWS clients ───────────────────────────────────────────────────────────────
s3 = boto3.client(
    "s3",
    region_name=os.getenv("AWS_REGION", "ap-south-1"),
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
)
ses = boto3.client(
    "ses",
    region_name=os.getenv("AWS_REGION", "ap-south-1"),
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
)
S3_BUCKET = os.getenv("S3_BUCKET_NAME", "srms-results-prod")


# ── Models ────────────────────────────────────────────────────────────────────
class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student")  # admin / student
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Student(db.Model):
    __tablename__ = "students"
    id = db.Column(db.String(20), primary_key=True)   # e.g. CE2024001
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    branch = db.Column(db.String(100), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    results = db.relationship("Result", backref="student", lazy=True, cascade="all, delete")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "branch": self.branch,
            "semester": self.semester,
        }


class Course(db.Model):
    __tablename__ = "courses"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    credits = db.Column(db.Integer, nullable=False)

    def to_dict(self):
        return {"id": self.id, "code": self.code, "name": self.name, "credits": self.credits}


class Result(db.Model):
    __tablename__ = "results"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.String(20), db.ForeignKey("students.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    academic_year = db.Column(db.String(20), nullable=False, default="2024-25")
    internal_marks = db.Column(db.Float, nullable=False)
    external_marks = db.Column(db.Float, nullable=False)
    is_published = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    course = db.relationship("Course", lazy=True)

    @property
    def total(self):
        return self.internal_marks + self.external_marks

    @property
    def grade(self):
        t = self.total
        if t >= 90: return "O"
        elif t >= 80: return "A+"
        elif t >= 70: return "A"
        elif t >= 60: return "B+"
        elif t >= 50: return "B"
        elif t >= 40: return "C"
        return "F"

    @property
    def grade_points(self):
        mapping = {"O": 10, "A+": 9, "A": 8, "B+": 7, "B": 6, "C": 5, "F": 0}
        return mapping.get(self.grade, 0)

    def to_dict(self):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "course": self.course.to_dict() if self.course else {},
            "semester": self.semester,
            "academic_year": self.academic_year,
            "internal_marks": self.internal_marks,
            "external_marks": self.external_marks,
            "total": self.total,
            "grade": self.grade,
            "grade_points": self.grade_points,
            "is_published": self.is_published,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────
def admin_required(fn):
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        identity = get_jwt_identity()
        if identity.get("role") != "admin":
            return jsonify({"error": "Admin access required"}), 403
        return fn(*args, **kwargs)
    return wrapper


def calculate_sgpa(results):
    if not results:
        return 0.0
    num = sum(r.grade_points * r.course.credits for r in results)
    den = sum(r.course.credits for r in results)
    return round(num / den, 2) if den else 0.0


# ── Auth routes ───────────────────────────────────────────────────────────────
@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "Invalid email or password"}), 401

    token = create_access_token(identity={"id": user.id, "email": user.email, "role": user.role})
    return jsonify({"token": token, "role": user.role, "email": user.email}), 200


@app.route("/api/auth/me", methods=["GET"])
@jwt_required()
def me():
    identity = get_jwt_identity()
    return jsonify(identity), 200


# ── Student routes ────────────────────────────────────────────────────────────
@app.route("/api/students", methods=["GET"])
@admin_required
def get_students():
    branch = request.args.get("branch")
    semester = request.args.get("semester")
    q = Student.query
    if branch:
        q = q.filter_by(branch=branch)
    if semester:
        q = q.filter_by(semester=int(semester))
    students = q.order_by(Student.name).all()
    return jsonify([s.to_dict() for s in students]), 200


@app.route("/api/students/<student_id>", methods=["GET"])
@jwt_required()
def get_student(student_id):
    identity = get_jwt_identity()
    # Students can only view their own profile
    if identity["role"] == "student" and identity.get("student_id") != student_id:
        return jsonify({"error": "Forbidden"}), 403
    student = Student.query.get_or_404(student_id)
    return jsonify(student.to_dict()), 200


@app.route("/api/students", methods=["POST"])
@admin_required
def add_student():
    data = request.get_json()
    required = ["id", "name", "email", "branch", "semester"]
    if not all(k in data for k in required):
        return jsonify({"error": "Missing required fields"}), 400
    if Student.query.get(data["id"]):
        return jsonify({"error": "Student ID already exists"}), 409

    student = Student(
        id=data["id"], name=data["name"], email=data["email"],
        branch=data["branch"], semester=data["semester"]
    )
    db.session.add(student)
    db.session.commit()
    return jsonify(student.to_dict()), 201


@app.route("/api/students/<student_id>", methods=["DELETE"])
@admin_required
def delete_student(student_id):
    student = Student.query.get_or_404(student_id)
    db.session.delete(student)
    db.session.commit()
    return jsonify({"message": "Student deleted"}), 200


# ── Course routes ─────────────────────────────────────────────────────────────
@app.route("/api/courses", methods=["GET"])
@jwt_required()
def get_courses():
    courses = Course.query.order_by(Course.code).all()
    return jsonify([c.to_dict() for c in courses]), 200


@app.route("/api/courses", methods=["POST"])
@admin_required
def add_course():
    data = request.get_json()
    course = Course(code=data["code"], name=data["name"], credits=data["credits"])
    db.session.add(course)
    db.session.commit()
    return jsonify(course.to_dict()), 201


# ── Result routes ─────────────────────────────────────────────────────────────
@app.route("/api/results/<student_id>", methods=["GET"])
@jwt_required()
def get_results(student_id):
    identity = get_jwt_identity()
    if identity["role"] == "student" and identity.get("student_id") != student_id:
        return jsonify({"error": "Forbidden"}), 403

    semester = request.args.get("semester")
    q = Result.query.filter_by(student_id=student_id)
    if semester:
        q = q.filter_by(semester=int(semester))
    if identity["role"] == "student":
        q = q.filter_by(is_published=True)

    results = q.all()
    sgpa = calculate_sgpa(results)
    return jsonify({"results": [r.to_dict() for r in results], "sgpa": sgpa}), 200


@app.route("/api/results", methods=["POST"])
@admin_required
def upsert_result():
    data = request.get_json()
    required = ["student_id", "course_id", "semester", "internal_marks", "external_marks"]
    if not all(k in data for k in required):
        return jsonify({"error": "Missing required fields"}), 400

    # Validate marks
    if not (0 <= data["internal_marks"] <= 25):
        return jsonify({"error": "Internal marks must be 0–25"}), 400
    if not (0 <= data["external_marks"] <= 75):
        return jsonify({"error": "External marks must be 0–75"}), 400

    result = Result.query.filter_by(
        student_id=data["student_id"],
        course_id=data["course_id"],
        semester=data["semester"]
    ).first()

    if result:
        result.internal_marks = data["internal_marks"]
        result.external_marks = data["external_marks"]
        result.updated_at = datetime.utcnow()
    else:
        result = Result(
            student_id=data["student_id"],
            course_id=data["course_id"],
            semester=data["semester"],
            academic_year=data.get("academic_year", "2024-25"),
            internal_marks=data["internal_marks"],
            external_marks=data["external_marks"],
        )
        db.session.add(result)

    db.session.commit()
    return jsonify(result.to_dict()), 200


@app.route("/api/results/publish", methods=["POST"])
@admin_required
def publish_results():
    """Publish all results for a semester and notify students via AWS SES."""
    data = request.get_json()
    semester = data.get("semester")
    if not semester:
        return jsonify({"error": "semester is required"}), 400

    results = Result.query.filter_by(semester=semester, is_published=False).all()
    notified = []
    for r in results:
        r.is_published = True
        student = Student.query.get(r.student_id)
        if student and student.email not in notified:
            _send_result_email(student)
            notified.append(student.email)

    db.session.commit()
    return jsonify({"message": f"Published {len(results)} results. Notified {len(notified)} students."}), 200


def _send_result_email(student):
    """Send result notification email via AWS SES."""
    try:
        ses.send_email(
            Source=os.getenv("SES_SENDER_EMAIL", "noreply@srms.edu"),
            Destination={"ToAddresses": [student.email]},
            Message={
                "Subject": {"Data": "Your Semester Results are Published — SRMS"},
                "Body": {
                    "Text": {
                        "Data": (
                            f"Dear {student.name},\n\n"
                            f"Your semester results have been published on the SRMS portal.\n"
                            f"Login at https://srms.yourdomain.com to view your marksheet.\n\n"
                            f"— SRMS Team"
                        )
                    }
                },
            },
        )
    except Exception as e:
        print(f"SES error for {student.email}: {e}")


# ── Dashboard / Analytics ─────────────────────────────────────────────────────
@app.route("/api/dashboard/stats", methods=["GET"])
@admin_required
def dashboard_stats():
    total_students = Student.query.count()
    total_results = Result.query.filter_by(is_published=True).count()
    branches = db.session.query(Student.branch).distinct().count()

    # Average SGPA across all published results
    all_published = Result.query.filter_by(is_published=True).all()
    avg_sgpa = calculate_sgpa(all_published) if all_published else 0.0

    # Branch-wise breakdown
    branch_data = []
    for (branch,) in db.session.query(Student.branch).distinct():
        students = Student.query.filter_by(branch=branch).all()
        ids = [s.id for s in students]
        branch_results = Result.query.filter(
            Result.student_id.in_(ids), Result.is_published == True
        ).all()
        branch_data.append({
            "branch": branch,
            "count": len(students),
            "avg_sgpa": calculate_sgpa(branch_results),
        })

    return jsonify({
        "total_students": total_students,
        "total_results": total_results,
        "branches": branches,
        "avg_sgpa": avg_sgpa,
        "branch_breakdown": branch_data,
    }), 200


# ── S3 marksheet upload/download ──────────────────────────────────────────────
@app.route("/api/marksheet/upload-url", methods=["POST"])
@admin_required
def get_upload_url():
    """Generate a pre-signed S3 URL for uploading a marksheet PDF."""
    data = request.get_json()
    student_id = data.get("student_id")
    semester = data.get("semester")
    if not student_id or not semester:
        return jsonify({"error": "student_id and semester required"}), 400

    key = f"marksheets/{student_id}/sem{semester}.pdf"
    url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": S3_BUCKET, "Key": key, "ContentType": "application/pdf"},
        ExpiresIn=300,  # 5 minutes
    )
    return jsonify({"upload_url": url, "key": key}), 200


@app.route("/api/marksheet/download-url/<student_id>/<int:semester>", methods=["GET"])
@jwt_required()
def get_download_url(student_id, semester):
    """Generate a pre-signed S3 URL for downloading a marksheet PDF."""
    identity = get_jwt_identity()
    if identity["role"] == "student" and identity.get("student_id") != student_id:
        return jsonify({"error": "Forbidden"}), 403

    key = f"marksheets/{student_id}/sem{semester}.pdf"
    url = s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": S3_BUCKET, "Key": key},
        ExpiresIn=600,  # 10 minutes
    )
    return jsonify({"download_url": url}), 200


# ── Health check (for AWS ALB / EC2 health checks) ───────────────────────────
@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "timestamp": datetime.utcnow().isoformat()}), 200


# ── DB init ───────────────────────────────────────────────────────────────────
@app.cli.command("init-db")
def init_db():
    """Initialize database tables and seed data."""
    db.create_all()

    # Seed admin user
    if not User.query.filter_by(email="admin@srms.edu").first():
        admin = User(email="admin@srms.edu", role="admin")
        admin.set_password("admin123")
        db.session.add(admin)

    # Seed courses
    courses_data = [
        ("CE701", "Data Structures & Algorithms", 4),
        ("CE702", "Operating Systems", 4),
        ("CE703", "Computer Networks", 3),
        ("CE704", "Database Management Systems", 3),
        ("CE705", "Cloud Computing", 3),
    ]
    for code, name, credits in courses_data:
        if not Course.query.filter_by(code=code).first():
            db.session.add(Course(code=code, name=name, credits=credits))

    db.session.commit()
    print("Database initialized successfully.")


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5000)
