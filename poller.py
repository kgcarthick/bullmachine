import asyncio
import os
from datetime import datetime, timezone

from classifier import classify_email, extract_order_details
from db import Email, Order, SessionLocal
from graph_client import fetch_recent_emails, is_authenticated
from mailer import send_order_confirmation

POLL_INTERVAL = 60  # seconds


def _parse_dt(dt_str: str) -> datetime:
    return datetime.fromisoformat(dt_str.replace("Z", "+00:00")).replace(tzinfo=None)


def _next_reference_id(session) -> str:
    year = datetime.utcnow().year
    count = session.query(Order).filter(Order.reference_id.like(f"TRK-{year}-%")).count()
    return f"TRK-{year}-{count + 1:03d}"


def sync_emails():
    if not is_authenticated():
        return

    try:
        raw_emails = fetch_recent_emails(top=50)
    except Exception as e:
        print(f"[poller] Graph API error: {e}")
        return

    session = SessionLocal()
    try:
        existing_ids = {row[0] for row in session.query(Email.id).all()}
        existing_gmail_ids = {row[0] for row in session.query(Email.gmail_msg_id).filter(Email.gmail_msg_id.isnot(None)).all()}

        new_count = 0
        for item in raw_emails:
            sender = item.get("from", {}).get("emailAddress", {})
            sender_address = sender.get("address", "")

            # Ignore auto-replies sent from our own mailbox to prevent feedback loops
            if sender_address.lower() == os.getenv("GMAIL_EMAIL", "").lower():
                continue

            msg_id = item["id"]
            gmail_msg_id = item.get("gmail_msg_id")
            if msg_id in existing_ids or (gmail_msg_id and gmail_msg_id in existing_gmail_ids):
                continue

            subject = item.get("subject", "(no subject)")
            body_text = item.get("bodyText", item.get("bodyPreview", ""))
            body_preview = item.get("bodyPreview", "")
            received_at = _parse_dt(item["receivedDateTime"])

            order_type, reason = classify_email(subject, body_text)

            email = Email(
                id=msg_id,
                gmail_msg_id=gmail_msg_id,
                sender_name=sender.get("name", ""),
                sender_email=sender.get("address", ""),
                subject=subject,
                received_at=received_at,
                body_preview=body_preview,
                order_type=order_type,
                classification_reason=reason,
                created_at=datetime.utcnow(),
            )
            session.add(email)
            new_count += 1
            existing_ids.add(msg_id)
            if gmail_msg_id:
                existing_gmail_ids.add(gmail_msg_id)

            if order_type == "Order":
                details = extract_order_details(subject, body_text, sender.get("name", ""))
                reference_id = _next_reference_id(session)

                order = Order(
                    reference_id=reference_id,
                    email_id=msg_id,
                    vendor_name=details["vendor_name"],
                    vendor_email=sender.get("address", ""),
                    product=details["product"],
                    quantity=details["quantity"],
                    price=details["price"],
                    requested_delivery_date=details["requested_delivery_date"],
                    created_at=datetime.utcnow(),
                )
                session.add(order)

                sent = send_order_confirmation(
                    to_email=sender.get("address", ""),
                    vendor_name=details["vendor_name"],
                    reference_id=reference_id,
                    product=details["product"],
                )
                order.auto_reply_sent = "Yes" if sent else "No"

        session.commit()
        if new_count:
            print(f"[poller] Ingested {new_count} new email(s)")
    except Exception as e:
        session.rollback()
        print(f"[poller] DB error: {e}")
    finally:
        session.close()


async def poll_loop():
    print("[poller] Starting email poll loop (60s interval)")
    while True:
        sync_emails()
        await asyncio.sleep(POLL_INTERVAL)
