#!/usr/bin/env python3
"""
Fix incorrectly timestamped emails in PostgreSQL.
This script resets all emails to allow them to be re-fetched with correct dates.
"""

import os
from db import SessionLocal, Email
from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

def fix_timestamps():
    """Clear all emails so they can be re-fetched with correct dates"""
    session = SessionLocal()
    try:
        count = session.query(Email).count()
        print(f"[fix] Found {count} emails in database")
        
        if count > 0:
            confirm = input(f"Delete all {count} emails and re-fetch with correct timestamps? (yes/no): ")
            if confirm.lower() == "yes":
                session.query(Email).delete()
                session.commit()
                print(f"✓ Deleted {count} emails")
                print("\nNext steps:")
                print("1. Restart mail2base: Ctrl+C then 'uvicorn main:app --reload'")
                print("2. Emails will be re-fetched with CORRECT timestamps from Gmail")
                print("3. Refresh ATLAS inbox to see corrected timestamps")
            else:
                print("Cancelled - no changes made")
        else:
            print("No emails to fix")
            
    except Exception as e:
        print(f"✗ Error: {e}")
        session.rollback()
    finally:
        session.close()

if __name__ == "__main__":
    fix_timestamps()
