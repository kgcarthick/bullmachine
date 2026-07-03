import json
import os
from groq import Groq
from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

SYSTEM_PROMPT = """You are classifying emails for a tractor company.
Reply with JSON only, no extra text: {"type": "Order", "reason": "one sentence"}
Use type "Order" only for emails that clearly express a purchase order, order confirmation, firm order quantity, price agreement, delivery request, or a specific order reference.
Use type "Enquiry" for emails asking about product models, specifications, pricing, availability, delivery timelines, quotations, or follow-up requests about a previous enquiry.
If the email is a reply or follow-up asking for a response, quotation, or more details without a confirmed purchase, classify it as "Enquiry".
Use type "Other" for everything else (spam, newsletters, internal, unrelated)."""


def classify_email(subject: str, body_text: str) -> tuple[str, str]:
    content = f"Subject: {subject}\n\nBody: {body_text[:2000]}"
    try:
        response = _client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            temperature=0,
            max_tokens=150,
        )
        raw = response.choices[0].message.content.strip()
        data = json.loads(raw)
        order_type = data.get("type", "Other")
        reason = data.get("reason", "")
        if order_type not in ("Order", "Enquiry", "Other"):
            order_type = "Other"
        return order_type, reason
    except Exception:
        return "Other", "Classification failed"


EXTRACTION_PROMPT = """You are extracting structured order details from a vendor's email to a tractor/construction equipment company.
Reply with JSON only, no extra text:
{"vendor_name": "...", "product": "...", "quantity": <integer or null>, "price": <number or null>, "requested_delivery_date": "<string or null>"}

Rules:
- vendor_name: the company or person placing the order, inferred from the email signature/body, fallback to sender name
- product: the equipment/model being ordered (e.g. "Backhoe Loader BH-200")
- quantity: number of units, null if not mentioned
- price: numeric price if mentioned (strip currency symbols), null if not mentioned
- requested_delivery_date: any date or timeframe mentioned for delivery, null if not mentioned
"""


def extract_order_details(subject: str, body_text: str, sender_name: str) -> dict:
    content = f"Sender: {sender_name}\nSubject: {subject}\n\nBody: {body_text[:2000]}"
    try:
        response = _client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": EXTRACTION_PROMPT},
                {"role": "user", "content": content},
            ],
            temperature=0,
            max_tokens=200,
        )
        raw = response.choices[0].message.content.strip()
        data = json.loads(raw)
        return {
            "vendor_name": data.get("vendor_name") or sender_name,
            "product": data.get("product"),
            "quantity": data.get("quantity"),
            "price": data.get("price"),
            "requested_delivery_date": data.get("requested_delivery_date"),
        }
    except Exception:
        return {
            "vendor_name": sender_name,
            "product": None,
            "quantity": None,
            "price": None,
            "requested_delivery_date": None,
        }
