# mail2base Cleanup - Approval Workflow Removed

## Summary
mail2base has been simplified to be an **email ingestion service only**. All approval workflow and order management functionality has been removed since ATLAS handles that separately.

## Changes Made

### Code Removed
- **Email Classification**: `classifier.py` - No longer classifies emails as Order/Enquiry/Other
- **Auto-Reply**: `mailer.py` - Removed auto-reply confirmation emails
- **Dashboard UI**: `static/dashboard.html` - Removed approval workflow dashboard

### Database Schema Simplified
**Before:**
- `emails` table with: order_type, classification_reason, gmail_msg_id
- `orders` table with: reference_id, approval statuses (finance, legal, management), auto_reply_sent, extracted fields

**After:**
- `emails` table with: id, sender_name, sender_email, subject, received_at, body_preview, created_at
- ✅ **Order table completely removed** - ATLAS handles order management instead

### API Endpoints Removed
- ❌ `GET /` - Dashboard page
- ❌ `GET /api/orders` - List orders
- ❌ `POST /api/orders/{order_id}/approve/{channel}` - Order approval workflow
- ❌ `GET /api/status` - Status endpoint

### API Endpoints Remaining
- ✅ `GET /api/emails` - List all ingested emails
- ✅ `GET /api/emails/{email_id}` - Get specific email
- ✅ `POST /api/sync` - Manually trigger email sync from Gmail

### Dependencies Removed
- `groq==0.11.0` - AI email classification
- `httpx==0.27.2` - HTTP client (was for Groq API)

## Current Function
mail2base now:
1. ✅ Connects to Gmail IMAP
2. ✅ Polls for new emails every 60 seconds
3. ✅ Stores emails in PostgreSQL
4. ✅ Provides REST API for ATLAS to fetch emails

## What To Delete (Optional)
You can safely delete these files as they're no longer used:
```
mail2base-main/
├── classifier.py        # Email classification (REMOVE)
├── mailer.py            # Auto-reply sender (REMOVE)
├── static/              # Dashboard UI (REMOVE)
│   └── dashboard.html
└── __pycache__/         # Cache files (REMOVE)
```

## Data Migration Note
If you had existing data in the `orders` table, it will not be accessible through mail2base anymore. ATLAS now manages all order data through its own PostgreSQL tables.

To fully clean the database:
```sql
DROP TABLE IF EXISTS orders;
```

## Testing
After deployment, verify mail2base still works:
```bash
curl http://localhost:8001/api/emails
# Should return: [] or list of email objects
```
