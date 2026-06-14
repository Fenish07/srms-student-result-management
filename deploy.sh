#!/bin/bash
# ═══════════════════════════════════════════════════════════════════════════════
#  SRMS — Complete AWS Deployment Script
#  Run this on a fresh Ubuntu 22.04 EC2 t2.micro instance
#  USAGE: chmod +x deploy.sh && ./deploy.sh
# ═══════════════════════════════════════════════════════════════════════════════

set -e  # Exit immediately if any command fails

echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║   SRMS — AWS EC2 Deployment Starting...      ║"
echo "╚══════════════════════════════════════════════╝"
echo ""

# ── Step 1: Update system ─────────────────────────────────────────────────────
echo "▶ Step 1/10 — Updating system packages..."
sudo apt-get update -y && sudo apt-get upgrade -y
sudo apt-get install -y python3 python3-pip python3-venv nginx git curl unzip

# ── Step 2: Install Node.js (for React build) ─────────────────────────────────
echo "▶ Step 2/10 — Installing Node.js..."
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs

# ── Step 3: Clone your project ────────────────────────────────────────────────
echo "▶ Step 3/10 — Cloning project from GitHub..."
# Replace with your actual GitHub repo URL
git clone https://github.com/YOUR_USERNAME/srms.git /home/ubuntu/srms
cd /home/ubuntu/srms

# ── Step 4: Python virtual environment ───────────────────────────────────────
echo "▶ Step 4/10 — Setting up Python virtual environment..."
cd /home/ubuntu/srms/backend
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
deactivate

# ── Step 5: Environment file ──────────────────────────────────────────────────
echo "▶ Step 5/10 — Setting up environment variables..."
cp .env.example .env
echo ""
echo "⚠️  IMPORTANT: Edit the .env file with your real values:"
echo "   nano /home/ubuntu/srms/backend/.env"
echo "   Then press ENTER to continue..."
read -r

# ── Step 6: Initialize database ───────────────────────────────────────────────
echo "▶ Step 6/10 — Initializing PostgreSQL database..."
source venv/bin/activate
flask init-db
deactivate
echo "✓ Database tables created and seed data inserted."

# ── Step 7: Build React frontend ──────────────────────────────────────────────
echo "▶ Step 7/10 — Building React frontend..."
cd /home/ubuntu/srms/frontend
npm install
npm run build
echo "✓ React build complete. Files in /frontend/build"

# ── Step 8: Configure Nginx ───────────────────────────────────────────────────
echo "▶ Step 8/10 — Configuring Nginx..."
sudo cp /home/ubuntu/srms/backend/srms.nginx.conf /etc/nginx/sites-available/srms
sudo ln -sf /etc/nginx/sites-available/srms /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default

# Serve React build via Nginx
sudo mkdir -p /var/www/srms
sudo cp -r /home/ubuntu/srms/frontend/build/* /var/www/srms/

sudo nginx -t
sudo systemctl restart nginx
sudo systemctl enable nginx
echo "✓ Nginx configured and running."

# ── Step 9: Gunicorn systemd service ─────────────────────────────────────────
echo "▶ Step 9/10 — Setting up Gunicorn service..."
sudo mkdir -p /var/log/srms
sudo chown ubuntu:ubuntu /var/log/srms
sudo cp /home/ubuntu/srms/backend/srms.service /etc/systemd/system/srms.service
sudo systemctl daemon-reload
sudo systemctl enable srms
sudo systemctl start srms
echo "✓ Gunicorn running as a system service."

# ── Step 10: SSL with Let's Encrypt ──────────────────────────────────────────
echo "▶ Step 10/10 — Installing SSL certificate (Let's Encrypt)..."
sudo apt-get install -y certbot python3-certbot-nginx
echo ""
echo "Run the following to get SSL:"
echo "  sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com"
echo ""

# ── Final status ──────────────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║   ✓ Deployment Complete!                     ║"
echo "╚══════════════════════════════════════════════╝"
echo ""
echo "🌐 App running at:    http://$(curl -s http://169.254.169.254/latest/meta-data/public-ipv4)"
echo "📋 API health check:  http://$(curl -s http://169.254.169.254/latest/meta-data/public-ipv4)/health"
echo "📝 View logs:         sudo journalctl -u srms -f"
echo "🔄 Restart app:       sudo systemctl restart srms"
echo ""
