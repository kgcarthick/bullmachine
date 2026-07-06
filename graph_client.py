import email
import imaplib
import os
import socket
import threading
from email.header import decode_header
from email.utils import parseaddr, parsedate_to_datetime

from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993
IMAP_TIMEOUT = 10  # 10 second timeout for faster failure detection (was 30s)

# Reuse a single IMAP connection across polls instead of logging in/out every
# cycle. Gmail silently throttles/hangs accounts that reconnect too often, and
# a login that's never matched by a logout (e.g. because an earlier poll
# raised mid-fetch) leaks a connection that counts against Gmail's concurrent
# connection cap until it eventually stops responding entirely.
_mail_lock = threading.Lock()
_mail_conn: "imaplib.IMAP4_SSL | None" = None


def _close_connection() -> None:
    global _mail_conn
    if _mail_conn is not None:
        try:
            _mail_conn.logout()
        except Exception:
            pass
        _mail_conn = None


def _get_connection() -> imaplib.IMAP4_SSL:
    global _mail_conn

    if _mail_conn is not None:
        try:
            _mail_conn.noop()
            return _mail_conn
        except Exception:
            _close_connection()

    username = os.getenv("GMAIL_EMAIL")
    password = os.getenv("GMAIL_APP_PASSWORD")

    socket.setdefaulttimeout(IMAP_TIMEOUT)
    mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT, timeout=IMAP_TIMEOUT)
    mail.login(username, password)
    mail.select("INBOX")
    _mail_conn = mail
    return mail


def _decode_str(value) -> str:
    if value is None:
        return ""
    parts = decode_header(value)
    result = []
    for part, charset in parts:
        if isinstance(part, bytes):
            result.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            result.append(part)
    return "".join(result)


def fetch_emails_since(min_uid: int = 0, limit: int = 50) -> list[dict]:
    """Fetch up to `limit` messages with UID > min_uid, oldest-first.

    Using a UID range (rather than always asking for "the newest N") means a
    poller that calls this repeatedly, advancing min_uid each time, will
    eventually walk through the entire mailbox instead of only ever seeing
    the most recent messages and permanently skipping everything older.
    """
    with _mail_lock:
        try:
            mail = _get_connection()

            # Fetch the full UID list (cheap - just numbers) and filter in Python rather
            # than searching "UID min_uid+1:*" on the server: Gmail's IMAP search
            # mishandles that range once min_uid catches up to the mailbox's actual
            # highest UID (an inverted/out-of-bounds range), which would otherwise
            # cause the same newest message to be matched forever.
            _, data = mail.uid("search", None, "ALL")
            all_uids = sorted(int(u) for u in data[0].split())
            selected_uids = [u for u in all_uids if u > min_uid][:limit]

            results = []
            for uid_int in selected_uids:
                uid = str(uid_int).encode()
                _, msg_data = mail.uid("fetch", uid, "(RFC822 X-GM-MSGID)")
                raw = msg_data[0][1]
                msg = email.message_from_bytes(raw)

                gmail_msg_id = None
                try:
                    response_line = msg_data[0][0].decode()
                    import re
                    m = re.search(r'X-GM-MSGID (\d+)', response_line)
                    if m:
                        gmail_msg_id = m.group(1)
                except Exception:
                    pass

                subject = _decode_str(msg.get("Subject", "(no subject)"))
                from_raw = _decode_str(msg.get("From", ""))
                sender_name, sender_email = parseaddr(from_raw)
                sender_name = _decode_str(sender_name)

                date_str = msg.get("Date", "")
                try:
                    if date_str:
                        received_at = parsedate_to_datetime(date_str).isoformat()
                    else:
                        # If no date in email, use current time
                        from datetime import datetime as dt
                        received_at = dt.utcnow().isoformat() + "Z"
                except Exception as e:
                    # If date parsing fails, use current time (not empty string)
                    print(f"[graph_client] Warning: Could not parse date '{date_str}': {e}")
                    from datetime import datetime as dt
                    received_at = dt.utcnow().isoformat() + "Z"

                body_text = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain" and not part.get("Content-Disposition"):
                            payload = part.get_payload(decode=True)
                            if payload:
                                body_text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                                break
                else:
                    payload = msg.get_payload(decode=True)
                    if payload:
                        body_text = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")

                body_text = body_text.strip()
                body_preview = body_text[:500]
                stable_id = msg.get("Message-ID")
                if stable_id:
                    stable_id = stable_id.strip()
                else:
                    stable_id = f"uid-{uid.decode()}"

                results.append({
                    "id": stable_id,
                    "uid": uid_int,
                    "gmail_msg_id": gmail_msg_id,
                    "subject": subject,
                    "receivedDateTime": received_at,
                    "bodyText": body_text,
                    "bodyPreview": body_preview,
                    "from": {
                        "emailAddress": {
                            "name": sender_name,
                            "address": sender_email,
                        }
                    },
                })

            return results
        except (imaplib.IMAP4.error, socket.timeout, OSError) as e:
            # Connection is in an unknown state after any of these - drop it so
            # the next poll opens a fresh one instead of reusing something broken.
            print(f"[graph_client] IMAP error: {e}")
            _close_connection()
            raise


def is_authenticated() -> bool:
    return bool(os.getenv("GMAIL_EMAIL") and os.getenv("GMAIL_APP_PASSWORD"))


# These are no-ops in IMAP mode — kept so main.py import doesn't break
def get_auth_url() -> str:
    return "/"


def exchange_code_for_tokens(code: str) -> dict:
    return {}
