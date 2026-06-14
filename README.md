# SRMS — Student Result Management System

> A cloud-native web application for managing, publishing, and analysing student semester results — built with Python Flask, PostgreSQL on AWS RDS, React, and AWS S3/SES/EC2.

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-3.0-000000?logo=flask)](https://flask.palletsprojects.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql)](https://postgresql.org)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react)](https://reactjs.org)
[![AWS](https://img.shields.io/badge/AWS-EC2%20·%20RDS%20·%20S3%20·%20SES-FF9900?logo=amazonaws)](https://aws.amazon.com)

---

## Live Demo

🌐 **[srms.yourdomain.com](https://srms.yourdomain.com)**

| Role    | Email / ID     | Password    |
|---------|----------------|-------------|
| Admin   | admin@srms.edu | admin123    |
| Student | CE2024001      | student123  |

---

## Problem Statement

Engineering colleges in India manage result publication through spreadsheets, manual email chains, and printed marksheets — a process that is slow, error-prone, and offers no analytics. SRMS replaces this with a secure, cloud-hosted platform where faculty publish results in one click and students access their marksheets instantly from any device.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                        Internet                         │
└──────────────────────┬──────────────────────────────────┘
                       │ HTTPS
          ┌────────────▼────────────┐
          │   AWS EC2 (t2.micro)    │
          │   Ubuntu 22.04          │
          │   Nginx (reverse proxy) │
          │   Gunicorn + Flask API  │
          └────┬──────────┬─────────┘
               │          │
    ┌──────────▼───┐  ┌───▼──────────────┐
    │   AWS RDS    │  │    AWS S3        │
    │  PostgreSQL  │  │  marksheet PDFs  │
    │  (ap-south-1)│  │  (pre-signed URL)│
    └──────────────┘  └──────────────────┘
                           │
               ┌───────────▼──────────┐
               │      AWS SES         │
               │  Result notification │
               │  emails to students  │
               └──────────────────────┘

   Frontend: React → built → hosted on S3 + CloudFront
```

---

## Features

### Admin / Faculty
- **Dashboard** — live stats: total students, average SGPA, grade distribution, top performer, course-wise average bar chart
- **Student management** — add/remove students, search by name/ID, filter by branch
- **Result entry** — enter/edit internal (out of 25) and external (out of 75) marks per course per student
- **One-click publish** — marks all results as published and fires email notifications via AWS SES
- **Reports** — branch-wise SGPA table, export to PDF/CSV via S3 pre-signed URLs
- **AWS settings** — configure S3 bucket, RDS endpoint, SES sender

### Student
- **My Results** — full marksheet: subject-wise marks, grade, grade points, SGPA, CGPA
- **Performance chart** — visual bar chart of marks per subject
- **Marksheet download** — one-click PDF download via S3 pre-signed URL (10-minute expiry)
- **My Profile** — personal academic details

---

## Tech Stack

| Layer       | Technology                             | Why this choice                                      |
|-------------|----------------------------------------|------------------------------------------------------|
| Frontend    | React 18, Tailwind CSS                 | Component-based UI, fast re-renders, ecosystem       |
| Backend     | Python Flask, Flask-JWT-Extended       | Lightweight REST API, great Python ecosystem         |
| Database    | PostgreSQL 16 on AWS RDS               | ACID compliance, relational joins, managed backups   |
| File store  | AWS S3 + pre-signed URLs               | Secure, scalable, time-limited access to PDFs        |
| Email       | AWS SES                                | Reliable transactional email at low cost             |
| Hosting     | AWS EC2 t2.micro + Nginx + Gunicorn    | Full control, free tier eligible                     |
| Auth        | JWT (stateless)                        | Scalable, no server-side session state               |
| ORM         | SQLAlchemy                             | Pythonic DB access, easy migrations                  |

---

## Project Structure

```
srms/
├── backend/
│   ├── app.py                # Flask app — all routes, models, business logic
│   ├── requirements.txt      # Python dependencies
│   ├── .env.example          # Environment variable template
│   ├── srms.nginx.conf       # Nginx reverse proxy config
│   └── srms.service          # Systemd service for Gunicorn
├── frontend/
│   ├── src/
│   │   ├── App.jsx           # Main React app
│   │   ├── components/       # Reusable UI components
│   │   └── api/              # Axios API client
│   └── package.json
├── deploy.sh                 # One-command EC2 deployment script
└── README.md
```

---

## API Reference

### Auth
| Method | Endpoint          | Description          | Auth     |
|--------|-------------------|----------------------|----------|
| POST   | `/api/auth/login` | Login, returns JWT   | Public   |
| GET    | `/api/auth/me`    | Get current user     | JWT      |

### Students
| Method | Endpoint                  | Description             | Auth     |
|--------|---------------------------|-------------------------|----------|
| GET    | `/api/students`           | List all students       | Admin    |
| POST   | `/api/students`           | Add a new student       | Admin    |
| GET    | `/api/students/:id`       | Get student by ID       | JWT      |
| DELETE | `/api/students/:id`       | Delete student          | Admin    |

### Results
| Method | Endpoint                           | Description                   | Auth     |
|--------|------------------------------------|-------------------------------|----------|
| GET    | `/api/results/:student_id`         | Get results for a student     | JWT      |
| POST   | `/api/results`                     | Add/update a result           | Admin    |
| POST   | `/api/results/publish`             | Publish semester results      | Admin    |

### Files
| Method | Endpoint                                      | Description                         | Auth  |
|--------|-----------------------------------------------|-------------------------------------|-------|
| POST   | `/api/marksheet/upload-url`                   | S3 pre-signed PUT URL (upload PDF)  | Admin |
| GET    | `/api/marksheet/download-url/:id/:semester`   | S3 pre-signed GET URL (download)    | JWT   |

### Analytics
| Method | Endpoint                 | Description              | Auth  |
|--------|--------------------------|--------------------------|-------|
| GET    | `/api/dashboard/stats`   | Aggregate stats          | Admin |

---

## Local Setup

### Prerequisites
- Python 3.11+, Node.js 20+, PostgreSQL 16 (or Docker)

### Backend

```bash
# 1. Clone the repo
git clone https://github.com/YOUR_USERNAME/srms.git && cd srms/backend

# 2. Create virtual environment
python3 -m venv venv && source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your DB URL and AWS keys

# 5. Initialize database
flask init-db

# 6. Run development server
flask run --host=0.0.0.0 --port=5000
```

### Frontend

```bash
cd ../frontend
npm install
npm start          # Development server on http://localhost:3000
npm run build      # Production build
```

---

## AWS Deployment (Step-by-Step)

### 1. Launch EC2 instance
- AMI: Ubuntu Server 22.04 LTS
- Instance type: t2.micro (free tier)
- Security Group: allow ports 22 (SSH), 80 (HTTP), 443 (HTTPS)
- Key pair: download and keep safe

### 2. Create RDS PostgreSQL instance
- Engine: PostgreSQL 16
- Template: Free tier
- DB name: `srms_db`, Username: `srms_user`
- VPC: Same VPC as EC2
- Security group: allow port 5432 from EC2's private IP only

### 3. Create S3 bucket
```bash
aws s3 mb s3://srms-results-prod --region ap-south-1
# Block all public access (files served via pre-signed URLs only)
```

### 4. SSH and deploy
```bash
ssh -i your-key.pem ubuntu@<EC2-PUBLIC-IP>
curl -O https://raw.githubusercontent.com/YOUR_USERNAME/srms/main/deploy.sh
chmod +x deploy.sh && ./deploy.sh
```

### 5. Add SSL
```bash
sudo certbot --nginx -d yourdomain.com
```

---

## SGPA Calculation

Uses GTU grading scheme:

| Marks (out of 100) | Grade | Grade Points |
|--------------------|-------|--------------|
| ≥ 90               | O     | 10           |
| 80 – 89            | A+    | 9            |
| 70 – 79            | A     | 8            |
| 60 – 69            | B+    | 7            |
| 50 – 59            | B     | 6            |
| 40 – 49            | C     | 5            |
| < 40               | F     | 0            |

**SGPA** = Σ(Grade Points × Credits) / Σ(Credits)

---

## Security Practices

- **Passwords** hashed with Werkzeug (bcrypt-based) — never stored in plain text
- **JWT tokens** expire after 8 hours; role embedded in payload
- **S3 files** never publicly accessible — served only via time-limited pre-signed URLs (10 min)
- **RDS** placed in private subnet — no public IP; accessible only from EC2 security group
- **CORS** restricted to frontend origin in production
- **Environment variables** never committed to Git (`.env` in `.gitignore`)

---

## Interview Talking Points

> Use these when interviewers ask "tell me about your project":

1. **Why AWS RDS over a local DB?** — Managed service: automated backups, multi-AZ failover, no DB administration overhead. Free tier covers 20GB which is more than enough for a college.

2. **Why pre-signed S3 URLs?** — Files are never publicly accessible. A URL is generated on-demand with a 10-minute expiry. Even if someone shares the URL, it expires. Far more secure than serving PDFs from the web server directly.

3. **Why JWT over sessions?** — Stateless auth scales horizontally. If we add a second EC2 instance, no shared session store is needed. The token contains the role (admin/student), so authorization checks are a single dictionary lookup.

4. **Why Nginx in front of Gunicorn?** — Nginx handles SSL termination, static file serving, and connection buffering. Gunicorn handles Python requests. Separating concerns means neither is doing a job it's not optimised for.

5. **What would you change at scale?** — Replace EC2 with AWS ECS (containerised), use ElastiCache (Redis) for caching dashboard stats, add SQS queue for email notifications so publish doesn't block the API response.

---

## Author

**Fenk Modi**
B.Tech Computer Engineering — Semester 7
GTU, Ahmedabad, Gujarat

- GitHub: [@FenkModi](https://github.com/FenkModi)
- LinkedIn: [linkedin.com/in/fenkmodi](https://linkedin.com/in/fenkmodi)

---

*Built as a placement portfolio project demonstrating full-stack development with Python, cloud infrastructure on AWS, and database design.*
