# Mail2Base — Logistics Email Tracking System

An automated email ingestion and order tracking system for **Bull Machines**. Monitors a Gmail inbox, classifies incoming emails as **Order / Enquiry / Other** using Groq AI, creates order tickets with a 3-channel approval workflow (Finance → Legal → Management), and displays everything in a role-based dashboard with print-to-PDF support.

---

## Features

- **Auto email ingestion** — polls Gmail every 60 seconds via IMAP
- **AI classification** — Groq (`llama-3.3-70b-versatile`) classifies each email and extracts order fields (vendor, product, quantity, price, delivery date)
- **Order tickets** — auto-generates reference IDs (`TRK-YYYY-NNN`) for every Order email
- **Auto-reply** — confirmation email sent to vendor on order receipt
- **3-channel approval workflow** — Finance, Legal, Management approve independently
- **Role-based dashboard** — 5 roles: Sales Admin, Finance, Legal, Management, Managing Director
- **MD executive view** — pipeline value, approval funnel, email mix donut chart
- **Print to PDF** — clean A4 landscape print layout

---

## Tech Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.11+ · FastAPI · Uvicorn |
| Database | PostgreSQL · SQLAlchemy ORM |
| Email | Gmail IMAP (app password) · SMTP for auto-reply |
| AI | Groq API · `llama-3.3-70b-versatile` |
| Frontend | Vanilla HTML · Tailwind CSS CDN |

---

## Prerequisites

- Python 3.11 or higher
- PostgreSQL running locally
- A Gmail account with **2-Step Verification** enabled
- A [Groq API key](https://console.groq.com) (free tier works)

---

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/<your-username>/mail2base.git
cd mail2base
```

### 2. Install dependencies

```bash
pip3 install -r requirements.txt
```

> If `psycopg2-binary` fails to build on macOS, run `brew install postgresql@16` first, then retry.

### 3. Create your PostgreSQL database

```bash
createdb mail2base
```

If you get a "role does not exist" error, your PostgreSQL username is your Mac system username. Check with:
```bash
psql -l
```

### 4. Set up environment variables

Copy the example file and fill in your credentials:

```bash
cp .env.example .env
```

Open `.env` and fill in each value:

```env
GMAIL_EMAIL=your_gmail@gmail.com
GMAIL_APP_PASSWORD=your_16_char_app_password
GROQ_API_KEY=your_groq_api_key
DATABASE_URL=postgresql://<your_mac_username>@localhost:5432/mail2base
```

**How to get each value:**

#### Gmail App Password
1. Go to [myaccount.google.com](https://myaccount.google.com) → **Security**
2. Enable **2-Step Verification** if not already on
3. Go back to Security → **App passwords**
4. Name it `mail2base` → click **Create**
5. Copy the 16-character password (remove spaces when pasting)

#### Groq API Key
1. Sign up at [console.groq.com](https://console.groq.com)
2. Go to **API Keys** → **Create API Key**
3. Copy and paste into `GROQ_API_KEY`

#### DATABASE_URL
Replace `<your_mac_username>` with your actual Mac username (run `whoami` in terminal to find it):
```
DATABASE_URL=postgresql://john@localhost:5432/mail2base
```

### 5. Run the app

```bash
uvicorn main:app --reload
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

The dashboard loads immediately. Emails will start appearing within 60 seconds of the first poll.

---

## Dashboard Roles

Click any role button on the login screen — no password required.

| Role | Access |
|---|---|
| **Sales Admin** | All emails + order tickets table |
| **Finance** | Approve / reject orders (Finance channel) |
| **Legal** | Approve / reject orders (Legal channel) |
| **Management** | Final approval (only after Finance + Legal approved) |
| **Managing Director** | Full executive overview — pipeline value, charts, all approvals |

---

## Viewing the Database Locally

```bash
# List all tables
psql -U <your_mac_username> -d mail2base -c "\dt"

# View emails
psql -U <your_mac_username> -d mail2base -c "SELECT sender_name, subject, order_type, received_at FROM emails ORDER BY received_at DESC LIMIT 20;"

# View orders
psql -U <your_mac_username> -d mail2base -c "SELECT reference_id, vendor_name, product, finance_status, legal_status, management_status, overall_status FROM orders;"
```

---

## Project Structure

```
mail2base/
├── main.py           # FastAPI app + API endpoints
├── db.py             # SQLAlchemy models (Email, Order)
├── classifier.py     # Groq AI classification + field extraction
├── poller.py         # Background email polling loop
├── graph_client.py   # Gmail IMAP connection
├── mailer.py         # SMTP auto-reply sender
├── requirements.txt
├── .env.example      # Copy this to .env and fill in credentials
└── static/
    └── dashboard.html
```

---

## Troubleshooting

**`psycopg2-binary` build failure**
```bash
brew install postgresql@16
pip3 install psycopg2-binary --no-cache-dir
```

**`Address already in use` when starting uvicorn**
```bash
pkill -f uvicorn
uvicorn main:app --reload
```

**Emails not appearing**
- Make sure IMAP is enabled in Gmail: Settings → See all settings → Forwarding and POP/IMAP → Enable IMAP
- Check that `GMAIL_APP_PASSWORD` has no spaces
- Check terminal logs — the poller prints `[poller] Ingested N new email(s)` when it finds mail

**`role does not exist` PostgreSQL error**
- Your `DATABASE_URL` username must match your Mac system username, not `postgres`
- Run `whoami` to confirm your username
