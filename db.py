import os
from datetime import datetime
from sqlalchemy import create_engine, Column, String, Text, DateTime, Integer
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

# Use ATLAS database (shared database) instead of mail2base database
pg_host = os.getenv("PG_HOST", "localhost")
pg_port = os.getenv("PG_PORT", "5432")
pg_user = os.getenv("PG_USER", "postgres")
pg_password = os.getenv("PG_PASSWORD", "")
pg_database = "atlas"  # Use ATLAS database, not mail2base

database_url = f"postgresql://{pg_user}:{pg_password}@{pg_host}:{pg_port}/{pg_database}"
engine = create_engine(database_url)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


class Email(Base):
    __tablename__ = "emails"

    id = Column(String, primary_key=True)
    sender = Column(String)  # Maps to sender_name
    sender_email = Column(String)
    subject = Column(Text)
    date_time = Column(DateTime)  # Maps to received_at
    preview = Column(Text)  # Maps to body_preview
    type = Column(String(50), default="Other")  # Maps to order_type
    reason = Column(Text, default="")  # Maps to classification_reason
    created_at = Column(DateTime, default=datetime.utcnow)


class MailSyncState(Base):
    """Tracks the highest IMAP UID already synced per mailbox, so polling can
    fetch strictly-new mail (`UID > last_uid`) instead of only ever looking at
    the newest N messages and silently never backfilling older history."""

    __tablename__ = "mail_sync_state"

    mailbox = Column(String, primary_key=True)
    last_uid = Column(Integer, default=0)


def init_db():
    Base.metadata.create_all(engine)
