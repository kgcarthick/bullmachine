import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import desc

from db import Email, Order, SessionLocal, init_db
from graph_client import is_authenticated
from poller import poll_loop, sync_emails


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    task = asyncio.create_task(poll_loop())
    yield
    task.cancel()


app = FastAPI(title="Mail2Base", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
def dashboard():
    html = (Path(__file__).parent / "static" / "dashboard.html").read_text(encoding="utf-8")
    return HTMLResponse(html)



@app.get("/api/emails")
def list_emails(type: str | None = Query(None)):
    session = SessionLocal()
    try:
        q = session.query(Email).order_by(desc(Email.received_at))
        if type:
            q = q.filter(Email.order_type == type)
        emails = q.all()
        return [
            {
                "id": e.id,
                "gmail_msg_id": e.gmail_msg_id,
                "sender_name": e.sender_name,
                "sender_email": e.sender_email,
                "subject": e.subject,
                "received_at": e.received_at.isoformat() if e.received_at else None,
                "body_preview": e.body_preview,
                "order_type": e.order_type,
                "classification_reason": e.classification_reason,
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
            "sender_name": email.sender_name,
            "sender_email": email.sender_email,
            "subject": email.subject,
            "received_at": email.received_at.isoformat() if email.received_at else None,
            "body_preview": email.body_preview,
            "order_type": email.order_type,
            "classification_reason": email.classification_reason,
        }
    finally:
        session.close()


@app.get("/api/status")
def status():
    return {"authenticated": is_authenticated()}


@app.post("/api/sync")
def manual_sync():
    sync_emails()
    return {"ok": True}


def _serialize_order(o: Order) -> dict:
    return {
        "id": o.id,
        "reference_id": o.reference_id,
        "email_id": o.email_id,
        "vendor_name": o.vendor_name,
        "vendor_email": o.vendor_email,
        "product": o.product,
        "quantity": o.quantity,
        "price": float(o.price) if o.price is not None else None,
        "requested_delivery_date": o.requested_delivery_date,
        "finance_status": o.finance_status,
        "finance_note": o.finance_note,
        "legal_status": o.legal_status,
        "legal_note": o.legal_note,
        "management_status": o.management_status,
        "management_note": o.management_note,
        "overall_status": o.overall_status,
        "auto_reply_sent": o.auto_reply_sent,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }


@app.get("/api/orders")
def list_orders():
    session = SessionLocal()
    try:
        orders = session.query(Order).order_by(desc(Order.created_at)).all()
        return [_serialize_order(o) for o in orders]
    finally:
        session.close()


class ApprovalUpdate(BaseModel):
    status: str  # Approved / Rejected
    note: str | None = None


def _recompute_overall_status(order: Order):
    statuses = [order.finance_status, order.legal_status, order.management_status]
    if "Rejected" in statuses:
        order.overall_status = "Rejected"
    elif all(s == "Approved" for s in statuses):
        order.overall_status = "Approved"
    else:
        order.overall_status = "Pending Approval"


@app.post("/api/orders/{order_id}/approve/{channel}")
def approve_order(order_id: int, channel: str, body: ApprovalUpdate):
    if channel not in ("finance", "legal", "management"):
        raise HTTPException(status_code=400, detail="Invalid channel")
    if body.status not in ("Approved", "Rejected"):
        raise HTTPException(status_code=400, detail="Invalid status")

    session = SessionLocal()
    try:
        order = session.get(Order, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")

        setattr(order, f"{channel}_status", body.status)
        setattr(order, f"{channel}_note", body.note)
        _recompute_overall_status(order)

        session.commit()
        return _serialize_order(order)
    finally:
        session.close()
