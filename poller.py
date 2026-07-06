import asyncio
import os
import sys
from datetime import datetime

from classifier import classify_email, ClassificationRetryable
from db import Email, MailSyncState, SessionLocal
from graph_client import fetch_emails_since, is_authenticated

POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "2"))  # seconds (default 2s, was 1s - reduced for stability)
MAX_EMAILS_PER_FETCH = int(os.getenv("MAX_EMAILS_PER_FETCH", "10"))  # Fetch 10 emails per cycle (was 20 - reduced for stability)
CLASSIFICATION_INTERVAL = int(os.getenv("CLASSIFICATION_INTERVAL", "10"))  # seconds between classification runs (was 5s)
CLASSIFICATION_BATCH_SIZE = int(os.getenv("CLASSIFICATION_BATCH_SIZE", "5"))  # Process 5 emails per cycle (was 20 - reduced to prevent hangs)

MAILBOX_KEY = "gmail_inbox"


def _parse_dt(dt_str: str) -> datetime:
    return datetime.fromisoformat(dt_str.replace("Z", "+00:00")).replace(tzinfo=None)


def sync_emails():
    print("[poller] Starting sync_emails()", flush=True)
    sys.stdout.flush()
    if not is_authenticated():
        print("[poller] Not authenticated", flush=True)
        sys.stdout.flush()
        return

    session = SessionLocal()
    try:
        state = session.get(MailSyncState, MAILBOX_KEY)
        if state is None:
            state = MailSyncState(mailbox=MAILBOX_KEY, last_uid=0)
            session.add(state)
            session.flush()
        last_uid = state.last_uid

        try:
            print(f"[poller] Fetching emails since UID {last_uid}...", flush=True)
            sys.stdout.flush()
            raw_emails = fetch_emails_since(min_uid=last_uid, limit=MAX_EMAILS_PER_FETCH)
            print(f"[poller] Fetched {len(raw_emails)} emails", flush=True)
            sys.stdout.flush()
        except Exception as e:
            print(f"[poller] Graph API error: {e}", flush=True)
            sys.stdout.flush()
            return

        if not raw_emails:
            print("[poller] No new emails", flush=True)
            sys.stdout.flush()
            return

        existing_ids = {row[0] for row in session.query(Email.id).all()}

        new_count = 0
        unique_senders = set()
        for item in raw_emails:
            sender = item.get("from", {}).get("emailAddress", {})
            sender_address = sender.get("address", "")

            # Ignore auto-replies sent from our own mailbox to prevent feedback loops
            if sender_address.lower() == os.getenv("GMAIL_EMAIL", "").lower():
                continue

            msg_id = item["id"]
            if msg_id in existing_ids:
                continue

            # Track unique senders
            if sender_address:
                unique_senders.add(sender_address)

            subject = item.get("subject", "(no subject)")
            preview = item.get("bodyPreview", "")
            date_time = _parse_dt(item["receivedDateTime"])

            # Store email first with default type, classify asynchronously in background
            # This prevents blocking when Groq API is slow
            email_type = "Other"  # Default type
            reason = "Pending classification"  # Will be updated asynchronously

            email = Email(
                id=msg_id,
                sender=sender.get("name", ""),
                sender_email=sender.get("address", ""),
                subject=subject,
                date_time=date_time,
                preview=preview,
                type=email_type,
                reason=reason,
                created_at=datetime.utcnow(),
            )
            session.add(email)
            new_count += 1
            existing_ids.add(msg_id)

        # Advance past every fetched UID regardless of whether it was stored, so a
        # skipped self-sent message (or one already ingested) is never refetched.
        state.last_uid = max(item["uid"] for item in raw_emails)
        session.commit()

        if new_count:
            print(f"[poller] ✓ Ingested {new_count} email(s) from {len(unique_senders)} sender(s) | pending classification: {session.query(Email).filter(Email.reason == 'Pending classification').count()}", flush=True)
        else:
            print(f"[poller] Advanced sync to UID {state.last_uid}, no new emails to ingest", flush=True)
        sys.stdout.flush()
    except Exception as e:
        session.rollback()
        print(f"[poller] ✗ DB error: {e}", flush=True)
        sys.stdout.flush()
    finally:
        session.close()


async def classify_pending_emails():
    """Background task to classify emails that are pending classification (with timeout protection)"""
    print(f"[classifier] Starting background classification task ({CLASSIFICATION_INTERVAL}s interval, batch {CLASSIFICATION_BATCH_SIZE})", flush=True)
    sys.stdout.flush()
    await asyncio.sleep(0.5)  # Small startup delay

    consecutive_timeouts = 0
    max_consecutive_timeouts = 3

    while True:
        session = SessionLocal()
        try:
            # Find emails pending classification
            pending = session.query(Email).filter(Email.reason == "Pending classification").limit(CLASSIFICATION_BATCH_SIZE).all()

            if pending:
                print(f"[classifier] ⏳ Processing {len(pending)}/{CLASSIFICATION_BATCH_SIZE} pending email(s)...", flush=True)
                sys.stdout.flush()

                classified = 0
                skipped = 0
                for email in pending:
                    try:
                        # ⏱️ ADD TIMEOUT: 15 seconds per email classification
                        try:
                            email_type, reason = await asyncio.wait_for(
                                asyncio.to_thread(classify_email, email.subject, email.preview),
                                timeout=15.0  # 15 second timeout per email
                            )
                        except asyncio.TimeoutError:
                            # Leave reason as "Pending classification" so the next cycle retries it
                            print(f"[classifier] ⏱ TIMEOUT on '{email.subject[:40]}' - will retry next cycle", flush=True)
                            skipped += 1
                            consecutive_timeouts += 1
                            if consecutive_timeouts >= max_consecutive_timeouts:
                                print(f"[classifier] ⚠ Too many timeouts ({consecutive_timeouts}), backing off for 30s...", flush=True)
                                await asyncio.sleep(30)
                                consecutive_timeouts = 0
                            continue
                        except ClassificationRetryable as e:
                            # Transient Groq error (rate limit, connection, server error) - leave
                            # reason as "Pending classification" so the next cycle retries it
                            print(f"[classifier] ⏱ Retryable on '{email.subject[:40]}': {e} - will retry next cycle", flush=True)
                            skipped += 1
                            consecutive_timeouts += 1
                            if consecutive_timeouts >= max_consecutive_timeouts:
                                print(f"[classifier] ⚠ Too many retryable errors ({consecutive_timeouts}), backing off for 30s...", flush=True)
                                await asyncio.sleep(30)
                                consecutive_timeouts = 0
                            continue

                        consecutive_timeouts = 0  # Reset on success
                        email.type = email_type
                        email.reason = reason
                        session.commit()
                        classified += 1
                        print(f"[classifier] ✓ {email.subject[:40]:40s} → {email_type}", flush=True)
                    except Exception as e:
                        print(f"[classifier] ✗ Error on '{email.subject[:40]}': {type(e).__name__}: {str(e)[:80]}", flush=True)
                        sys.stdout.flush()
                        skipped += 1
                        continue

                    # Small gap between calls to avoid bursting past Groq's per-minute rate limit
                    await asyncio.sleep(1.5)

                print(f"[classifier] Completed {classified}/{len(pending)} (skipped {skipped})", flush=True)
            
            sys.stdout.flush()
        except Exception as e:
            print(f"[classifier] ✗ Session error: {type(e).__name__}: {e}", flush=True)
            sys.stdout.flush()
        finally:
            session.close()

        await asyncio.sleep(CLASSIFICATION_INTERVAL)  # 10s interval instead of 5s

async def poll_loop():
    print(f"[poller] Starting email poll loop ({POLL_INTERVAL}s interval, {MAX_EMAILS_PER_FETCH} emails/poll, STABLE MODE)", flush=True)
    sys.stdout.flush()
    await asyncio.sleep(1)  # 1 second startup delay for stability
    
    consecutive_errors = 0
    max_consecutive_errors = 5
    
    while True:
        try:
            # ⏱️ ADD TIMEOUT: 30 seconds for polling
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(sync_emails),
                    timeout=30.0
                )
                consecutive_errors = 0  # Reset error counter on success
            except asyncio.TimeoutError:
                consecutive_errors += 1
                print(f"[poller] ⏱ TIMEOUT during sync (attempt {consecutive_errors}/{max_consecutive_errors})", flush=True)
                if consecutive_errors >= max_consecutive_errors:
                    print(f"[poller] Too many timeouts, backing off for 60 seconds...", flush=True)
                    await asyncio.sleep(60)
                    consecutive_errors = 0
                continue
                
        except Exception as e:
            consecutive_errors += 1
            print(f"[poller] ✗ Sync error #{consecutive_errors}: {type(e).__name__}: {str(e)[:100]}", flush=True)
            sys.stdout.flush()
            if consecutive_errors > max_consecutive_errors:
                print(f"[poller] Too many errors, backing off for 30 seconds...", flush=True)
                await asyncio.sleep(30)
                consecutive_errors = 0
        
        await asyncio.sleep(POLL_INTERVAL)
