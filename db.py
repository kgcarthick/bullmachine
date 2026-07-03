import os
from datetime import datetime
from sqlalchemy import create_engine, Column, String, Text, DateTime, Numeric, Integer, ForeignKey
from sqlalchemy.orm import DeclarativeBase, sessionmaker, relationship
from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

engine = create_engine(os.getenv("DATABASE_URL"))
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


class Email(Base):
    __tablename__ = "emails"

    id = Column(String, primary_key=True)
    gmail_msg_id = Column(String, nullable=True)
    sender_name = Column(Text)
    sender_email = Column(Text)
    subject = Column(Text)
    received_at = Column(DateTime)
    body_preview = Column(Text)
    order_type = Column(String(20))
    classification_reason = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_id = Column(String(30), unique=True)  # TRK-2026-001
    email_id = Column(String, ForeignKey("emails.id"))

    vendor_name = Column(Text)
    vendor_email = Column(Text)
    product = Column(Text)
    quantity = Column(Integer, nullable=True)
    price = Column(Numeric, nullable=True)
    requested_delivery_date = Column(Text, nullable=True)

    # Approval workflow
    finance_status = Column(String(20), default="Pending")   # Pending / Approved / Rejected
    finance_note = Column(Text, nullable=True)
    legal_status = Column(String(20), default="Pending")
    legal_note = Column(Text, nullable=True)
    management_status = Column(String(20), default="Pending")
    management_note = Column(Text, nullable=True)

    overall_status = Column(String(20), default="Pending Approval")

    auto_reply_sent = Column(String(10), default="No")
    created_at = Column(DateTime, default=datetime.utcnow)

    email = relationship("Email")


def init_db():
    Base.metadata.create_all(engine)
