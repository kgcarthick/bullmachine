import email
import imaplib
import os
from email.header import decode_header
from email.utils import parseaddr, parsedate_to_datetime

from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993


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


def fetch_recent_emails(top: int = 50) -> list[dict]:
    username = os.getenv("GMAIL_EMAIL")
    password = os.getenv("GMAIL_APP_PASSWORD")

    mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    mail.login(username, password)
    mail.select("INBOX")

    # Use UID search so the same email is not reprocessed when sequence numbers shift
    _, data = mail.uid("search", None, "ALL")
    all_uids = data[0].split()
    selected_uids = all_uids[-top:] if len(all_uids) > top else all_uids
    selected_uids = list(reversed(selected_uids))  # newest first

    results = []
    for uid in selected_uids:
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
            received_at = parsedate_to_datetime(date_str).isoformat()
        except Exception:
            received_at = ""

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

    mail.logout()
    return results


def is_authenticated() -> bool:
    return bool(os.getenv("GMAIL_EMAIL") and os.getenv("GMAIL_APP_PASSWORD"))


# These are no-ops in IMAP mode — kept so main.py import doesn't break
def get_auth_url() -> str:
    return "/"


def exchange_code_for_tokens(code: str) -> dict:
    return {}
