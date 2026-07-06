import asyncio
import sys
from contextlib import asynccontextmanager

# Log lines use emoji (⏳ ✓ ✗ etc.) which crash print() with UnicodeEncodeError
# when stdout isn't UTF-8 (e.g. Windows console codepage, or redirected output) -
# that crash was silently killing the classification background task.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from fastapi import FastAPI, HTTPException, Query
from sqlalchemy import desc

from db import Email, SessionLocal, init_db
from poller import poll_loop, sync_emails, classify_pending_emails


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("[mail2base] Starting lifespan context...", flush=True)
    sys.stdout.flush()
    init_db()
    print("[mail2base] Database initialized", flush=True)
    sys.stdout.flush()
    try:
        print("[mail2base] Creating poll loop task...", flush=True)
        sys.stdout.flush()
        poll_task = asyncio.create_task(poll_loop())
        print("[mail2base] Poll loop task created successfully", flush=True)
        sys.stdout.flush()

        print("[mail2base] Creating background classification task...", flush=True)
        sys.stdout.flush()
        classify_task = asyncio.create_task(classify_pending_emails())
        print("[mail2base] Classification task created successfully", flush=True)
        sys.stdout.flush()

        yield
        poll_task.cancel()
        classify_task.cancel()
    except Exception as e:
        print(f"[mail2base] Error starting tasks: {type(e).__name__}: {e}", flush=True)
        sys.stdout.flush()
        import traceback
        traceback.print_exc()
        yield


app = FastAPI(title="Mail2Base Email Ingestion Service", lifespan=lifespan)


@app.get("/api/emails")
def list_emails():
    session = SessionLocal()
    try:
        emails = session.query(Email).order_by(desc(Email.date_time)).all()
        return [
            {
                "id": e.id,
                "sender_name": e.sender,
                "sender_email": e.sender_email,
                "subject": e.subject,
                "received_at": e.date_time.isoformat() if e.date_time else None,
                "body_preview": e.preview,
                "order_type": e.type,
                "classification_reason": e.reason,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in emails
        ]
    finally:
        session.close()


@app.get("/api/emails/{email_id}")
def get_email(email_id: str):
    session = SessionLocal()
    try:
        email = session.get(Email, email_id)
        if not email:
            raise HTTPException(status_code=404, detail="Email not found")
        return {
            "id": email.id,
            "sender_name": email.sender,
            "sender_email": email.sender_email,
            "subject": email.subject,
            "received_at": email.date_time.isoformat() if email.date_time else None,
            "body_preview": email.preview,
            "order_type": email.type,
            "classification_reason": email.reason,
            "created_at": email.created_at.isoformat() if email.created_at else None,
        }
    finally:
        session.close()


@app.post("/api/sync")
def manual_sync():
    sync_emails()
    return {"ok": True}
