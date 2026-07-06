import json
import os
from groq import Groq, RateLimitError, APITimeoutError, APIConnectionError, InternalServerError
from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

SYSTEM_PROMPT = """You are classifying emails for a tractor company.
Reply with JSON only, no extra text: {"type": "Order", "reason": "one sentence"}
Use type "Order" only for emails that clearly express a purchase order, order confirmation, firm order quantity, price agreement, delivery request, or a specific order reference.
Use type "Enquiry" for emails asking about product models, specifications, pricing, availability, delivery timelines, quotations, or follow-up requests about a previous enquiry.
If the email is a reply or follow-up asking for a response, quotation, or more details without a confirmed purchase, classify it as "Enquiry".
Use type "Other" for everything else (spam, newsletters, internal, unrelated)."""

# Timeout settings
GROQ_TIMEOUT = 10  # 10 second timeout for Groq API


class ClassificationRetryable(Exception):
    """Raised when the Groq call fails transiently (rate limit, timeout, connection,
    server error) so the caller can leave the email pending instead of marking it Other."""


def classify_email(subject: str, body_text: str) -> tuple[str, str]:
    """Classify email with timeout protection"""
    # Remove problematic Unicode characters
    content = f"Subject: {subject}\n\nBody: {body_text[:2000]}"
    content = content.encode('utf-8', errors='replace').decode('utf-8')

    try:
        # ⚡ TIMEOUT: 10 seconds max for Groq API
        response = _client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            temperature=0,
            max_tokens=150,
            timeout=GROQ_TIMEOUT,  # Add timeout
        )
        raw = response.choices[0].message.content.strip()
        data = json.loads(raw)
        order_type = data.get("type", "Other")
        reason = data.get("reason", "").encode('utf-8', errors='replace').decode('utf-8')
        if order_type not in ("Order", "Enquiry", "Other"):
            order_type = "Other"
        return order_type, reason
    except (TimeoutError, RateLimitError, APITimeoutError, APIConnectionError, InternalServerError) as e:
        print(f"[classifier] ⏱ Retryable error: {type(e).__name__}: {e}")
        raise ClassificationRetryable(f"{type(e).__name__}: {e}") from e
    except json.JSONDecodeError as e:
        print(f"[classifier] ✗ Invalid JSON response: {e}")
        return "Other", f"Invalid Groq response: {e}"
    except Exception as e:
        print(f"[classifier] ✗ {type(e).__name__}: {e}")
        return "Other", f"{type(e).__name__}: {str(e)[:150]}"
