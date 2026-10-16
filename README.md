cd RT-backend
./local.sh              # builds and starts everything + makemigrations + migrate
./local.sh superuser    # create an admin account (first time only)
On first run the script creates .env from .env.example with a new SECRET_KEY.

Useful commands
Command	What it does
./local.sh	Start the project (runs migrations automatically)
./local.sh up --scan	Start with the ClamAV virus scanner
./local.sh logs web	Follow the API logs
./local.sh manage <cmd>	Any manage.py command
./local.sh down	Stop
./local.sh reset	Delete local data and start fresh
Local URLs
Service	URL
API	http://localhost:8004/api/v1/
Swagger docs	http://localhost:8004/api/docs/
Public website API	http://localhost:8004/api/v1/public/home/
Django admin	http://localhost:8004/admin/
MinIO console	http://localhost:9001
PostgreSQL	localhost:5434
Production domains
Domain	                Purpose
rtmarketing.com	      Public website (Next.js)
app.rtmarketing.com	  Dashboard (Next.js)
api.rtmarketing.com	  API (Django)
files.rtmarketing.com	Files (MinIO, signed URLs only)
Notes
Two-factor authentication (TOTP) is off locally (TOTP_REQUIRED=False) and must be on in production.
Don't commit .env, but always commit new files under apps/*/migrations/.
Full project details are in CLAUDE.md.
