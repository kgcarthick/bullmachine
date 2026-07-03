import os
import smtplib
from email.mime.text import MIMEText
from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def send_order_confirmation(to_email: str, vendor_name: str, reference_id: str, product: str | None):
    sender = os.getenv("GMAIL_EMAIL")
    password = os.getenv("GMAIL_APP_PASSWORD")
    if not to_email or not sender or not password:
        return False

    product_line = f" for {product}" if product else ""
    body = (
        f"Dear {vendor_name},\n\n"
        f"Thank you for your order{product_line}.\n"
        f"Your order has been received and assigned reference ID: {reference_id}\n\n"
        f"Our team will review and process your order shortly. "
        f"Please quote this reference ID in any future correspondence.\n\n"
        f"Best regards,\n"
        f"Bull Machines Sales Team"
    )

    msg = MIMEText(body)
    msg["Subject"] = f"Order Received — Reference {reference_id}"
    msg["From"] = sender
    msg["To"] = to_email

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(sender, password)
            server.sendmail(sender, [to_email], msg.as_string())
        return True
    except Exception as e:
        print(f"[mailer] Failed to send auto-reply: {e}")
        return False
