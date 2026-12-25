
from sqlalchemy import Column, String, ForeignKey, DateTime, Boolean, Text
from sqlalchemy.orm import relationship
from datetime import datetime

from database import Base


class Firm(Base):
    __tablename__ = "firms"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)


class Client(Base):
    __tablename__ = "clients"

    id = Column(String, primary_key=True)
    firm_id = Column(String, ForeignKey("firms.id"), nullable=False)
    name = Column(String, nullable=False)


class Matter(Base):
    __tablename__ = "matters"

    id = Column(String, primary_key=True)
    firm_id = Column(String, ForeignKey("firms.id"), nullable=False)
    client_id = Column(String, ForeignKey("clients.id"), nullable=False)
    name = Column(String, nullable=False)


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    role = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)


class MatterMembership(Base):
    __tablename__ = "matter_memberships"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    matter_id = Column(String, ForeignKey("matters.id"), nullable=False)
    role = Column(String, nullable=False)


class Document(Base):
    __tablename__ = "documents"

    id = Column(String, primary_key=True)
    matter_id = Column(String, ForeignKey("matters.id"), nullable=False)
    title = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)


class DocumentRevision(Base):
    __tablename__ = "document_revisions"

    id = Column(String, primary_key=True)
    document_id = Column(String, ForeignKey("documents.id"), nullable=False)
    version_number = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String, ForeignKey("users.id"), nullable=False)


class Comment(Base):
    __tablename__ = "comments"

    id = Column(String, primary_key=True)
    document_id = Column(String, ForeignKey("documents.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Approval(Base):
    __tablename__ = "approvals"

    id = Column(String, primary_key=True)
    matter_id = Column(String, ForeignKey("matters.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    approved_version = Column(String, nullable=False)
    approved_at = Column(DateTime, default=datetime.utcnow)
