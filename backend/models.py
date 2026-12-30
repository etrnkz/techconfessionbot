from sqlalchemy import Column, Integer, BigInteger, String, Text, Boolean, TIMESTAMP, ARRAY, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import uuid

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    anonymous_id = Column(UUID(as_uuid=True), unique=True, nullable=False, default=uuid.uuid4, index=True)
    is_banned = Column(Boolean, default=False)
    is_admin = Column(Boolean, default=False)
    created_at = Column(TIMESTAMP, server_default=func.now())
    last_active = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())
    
    confessions = relationship("Confession", back_populates="user", foreign_keys="Confession.user_id")
    comments = relationship("Comment", back_populates="user", foreign_keys="Comment.user_id")
    notifications = relationship("Notification", back_populates="user", foreign_keys="Notification.user_id")

class Confession(Base):
    __tablename__ = "confessions"
    
    id = Column(Integer, primary_key=True, index=True)
    confession_number = Column(Integer, unique=True, nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    text = Column(Text, nullable=False)
    tags = Column(ARRAY(String), default=[])
    status = Column(String(20), default="pending", index=True)
    channel_message_id = Column(BigInteger, nullable=True)
    media_type = Column(String(20), nullable=True)
    media_url = Column(Text, nullable=True)
    media_file_id = Column(Text, nullable=True)
    locked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    locked_at = Column(TIMESTAMP, nullable=True)
    created_at = Column(TIMESTAMP, server_default=func.now())
    approved_at = Column(TIMESTAMP, nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    user = relationship("User", back_populates="confessions", foreign_keys=[user_id])
    approver = relationship("User", foreign_keys=[approved_by])
    locker = relationship("User", foreign_keys=[locked_by])
    comments = relationship("Comment", back_populates="confession", cascade="all, delete-orphan")

class Comment(Base):
    __tablename__ = "comments"
    
    id = Column(Integer, primary_key=True, index=True)
    confession_id = Column(Integer, ForeignKey("confessions.id", ondelete="CASCADE"), index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    parent_id = Column(Integer, ForeignKey("comments.id", ondelete="CASCADE"), nullable=True, index=True)
    text = Column(Text, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())
    is_deleted = Column(Boolean, default=False)
    
    confession = relationship("Confession", back_populates="comments")
    user = relationship("User", back_populates="comments", foreign_keys=[user_id])
    parent = relationship("Comment", remote_side=[id], backref="replies")

class Notification(Base):
    __tablename__ = "notifications"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type = Column(String(50), nullable=False)
    confession_id = Column(Integer, ForeignKey("confessions.id", ondelete="CASCADE"))
    comment_id = Column(Integer, ForeignKey("comments.id", ondelete="CASCADE"), nullable=True)
    triggered_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_read = Column(Boolean, default=False)
    sent_at = Column(TIMESTAMP, server_default=func.now())
    
    user = relationship("User", back_populates="notifications", foreign_keys=[user_id])
    triggerer = relationship("User", foreign_keys=[triggered_by])

class AdminAction(Base):
    __tablename__ = "admin_actions"
    
    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("users.id"))
    action_type = Column(String(50), nullable=False)
    target_type = Column(String(50))
    target_id = Column(Integer)
    reason = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP, server_default=func.now())

class NotificationSettings(Base):
    __tablename__ = "notification_settings"
    
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    comment_notifications = Column(Boolean, default=True)
    reply_notifications = Column(Boolean, default=True)
    mention_notifications = Column(Boolean, default=True)
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())

class Reaction(Base):
    __tablename__ = "reactions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    confession_id = Column(Integer, ForeignKey("confessions.id", ondelete="CASCADE"), nullable=True, index=True)
    comment_id = Column(Integer, ForeignKey("comments.id", ondelete="CASCADE"), nullable=True, index=True)
    reaction_type = Column(String(20), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())

class UserStats(Base):
    __tablename__ = "user_stats"
    
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    total_confessions = Column(Integer, default=0)
    approved_confessions = Column(Integer, default=0)
    total_comments = Column(Integer, default=0)
    total_reactions_received = Column(Integer, default=0)
    last_confession_at = Column(TIMESTAMP, nullable=True)
    last_comment_at = Column(TIMESTAMP, nullable=True)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())

class Broadcast(Base):
    __tablename__ = "broadcasts"
    
    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("users.id"))
    message = Column(Text, nullable=False)
    total_users = Column(Integer, default=0)
    sent_count = Column(Integer, default=0)
    failed_count = Column(Integer, default=0)
    status = Column(String(20), default="pending")
    created_at = Column(TIMESTAMP, server_default=func.now())
    completed_at = Column(TIMESTAMP, nullable=True)
