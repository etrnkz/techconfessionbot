from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid
import logging

from database import get_db, engine, Base
from models import User, Confession, Comment, Notification
from schemas import CommentCreate, CommentResponse, UserProfileResponse, ConfessionResponse
from utils import validate_telegram_webapp_data, extract_mentions, build_comment_tree
from config import settings

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create tables
Base.metadata.create_all(bind=engine)

VALID_REACTIONS = {"deploy", "code", "bug", "fire", "facepalm", "performance"}

app = FastAPI(title="Anonymous Confession API")

allowed_origins = [settings.webapp_url]
if settings.environment == "development":
    allowed_origins.extend(["http://localhost:3000", "http://localhost:5173"])

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_current_user(
    authorization: str = Header(...),
    db: Session = Depends(get_db)
) -> User:
    """Validate Telegram WebApp data and return user."""
    telegram_id = validate_telegram_webapp_data(authorization)
    if not telegram_id:
        raise HTTPException(status_code=401, detail="Invalid authorization")
    
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        user = User(telegram_id=telegram_id, is_admin=(telegram_id in settings.admin_ids_list))
        db.add(user)
        db.commit()
        db.refresh(user)
    
    if user.is_banned:
        raise HTTPException(status_code=403, detail="User is banned")
    
    return user

@app.get("/")
def root():
    return {"status": "ok", "service": "Anonymous Confession API"}

@app.get("/confessions/{confession_id}")
def get_confession(confession_id: int, db: Session = Depends(get_db)):
    """Get confession details - Public endpoint."""
    confession = db.query(Confession).filter(
        Confession.id == confession_id,
        Confession.status == "approved"
    ).first()
    
    if not confession:
        raise HTTPException(status_code=404, detail="Confession not found")
    
    return {
        "id": confession.id,
        "confession_number": confession.confession_number,
        "text": confession.text,
        "tags": confession.tags,
        "created_at": confession.created_at.isoformat()
    }

@app.get("/confessions/{confession_id}/comments")
def get_comments(confession_id: int, db: Session = Depends(get_db)):
    """Get all comments for a confession (nested tree) - Public endpoint."""
    confession = db.query(Confession).filter(
        Confession.id == confession_id,
        Confession.status == "approved"
    ).first()
    
    if not confession:
        raise HTTPException(status_code=404, detail="Confession not found")
    
    # Get all comments with user info
    comments = db.query(Comment, User.anonymous_id).join(
        User, Comment.user_id == User.id
    ).filter(
        Comment.confession_id == confession_id
    ).order_by(Comment.created_at).all()
    
    # Build tree structure
    comment_objects = []
    for comment, anon_id in comments:
        comment.anonymous_id = anon_id
        comment_objects.append(comment)
    
    tree = build_comment_tree(comment_objects)
    return {"comments": tree}

@app.post("/confessions/{confession_id}/comments")
def create_comment(
    confession_id: int,
    comment_data: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new comment."""
    confession = db.query(Confession).filter(
        Confession.id == confession_id,
        Confession.status == "approved"
    ).first()
    
    if not confession:
        raise HTTPException(status_code=404, detail="Confession not found")
    
    # Validate parent if provided
    if comment_data.parent_id:
        parent = db.query(Comment).filter(
            Comment.id == comment_data.parent_id,
            Comment.confession_id == confession_id
        ).first()
        if not parent:
            raise HTTPException(status_code=404, detail="Parent comment not found")
    
    # Create comment
    comment = Comment(
        confession_id=confession_id,
        user_id=current_user.id,
        parent_id=comment_data.parent_id,
        text=comment_data.text
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    
    # Handle notifications
    _create_notifications(comment, confession, current_user, db)
    
    # Update comment count in channel message (async)
    _update_channel_comment_count(confession.id, confession.channel_message_id)
    
    return {
        "id": comment.id,
        "confession_id": comment.confession_id,
        "anonymous_id": str(current_user.anonymous_id),
        "parent_id": comment.parent_id,
        "text": comment.text,
        "created_at": comment.created_at.isoformat()
    }

def _create_notifications(comment: Comment, confession: Confession, commenter: User, db: Session):
    """Create notifications for mentions and replies."""
    logger.info(f"Creating notifications for comment {comment.id} on confession {confession.id}")
    logger.info(f"Commenter user_id={commenter.id}, Confession author user_id={confession.user_id}")
    
    recipients = set()
    notifications_to_send = []  # Store notification info for bot delivery
    
    # Notify confession author
    if confession.user_id != commenter.id:
        recipients.add(confession.user_id)
        notif = Notification(
            user_id=confession.user_id,
            type="confession_comment",
            confession_id=confession.id,
            comment_id=comment.id,
            triggered_by=commenter.id
        )
        db.add(notif)
        notifications_to_send.append({
            'user_id': confession.user_id,
            'type': 'confession_comment',
            'confession_number': confession.confession_number,
            'confession_id': confession.id,
            'comment_text': comment.text
        })
        logger.info(f"Will notify confession author (user_id={confession.user_id})")
    else:
        logger.info(f"Skipping confession author notification (commenter is the author)")
    
    # Notify parent comment author
    if comment.parent_id:
        parent = db.query(Comment).filter(Comment.id == comment.parent_id).first()
        if parent and parent.user_id != commenter.id and parent.user_id not in recipients:
            recipients.add(parent.user_id)
            notif = Notification(
                user_id=parent.user_id,
                type="reply",
                confession_id=confession.id,
                comment_id=comment.id,
                triggered_by=commenter.id
            )
            db.add(notif)
            notifications_to_send.append({
                'user_id': parent.user_id,
                'type': 'reply',
                'confession_number': confession.confession_number,
                'confession_id': confession.id,
                'comment_text': comment.text
            })
            logger.info(f"Will notify parent comment author (user_id={parent.user_id})")
    
    # Handle mentions
    mentions = extract_mentions(comment.text)
    for mention_uuid in mentions:
        try:
            mentioned_user = db.query(User).filter(
                User.anonymous_id == uuid.UUID(mention_uuid)
            ).first()
            if mentioned_user and mentioned_user.id != commenter.id and mentioned_user.id not in recipients:
                recipients.add(mentioned_user.id)
                notif = Notification(
                    user_id=mentioned_user.id,
                    type="mention",
                    confession_id=confession.id,
                    comment_id=comment.id,
                    triggered_by=commenter.id
                )
                db.add(notif)
                notifications_to_send.append({
                    'user_id': mentioned_user.id,
                    'type': 'mention',
                    'confession_number': confession.confession_number,
                    'confession_id': confession.id,
                    'comment_text': comment.text
                })
                logger.info(f"Will notify mentioned user (user_id={mentioned_user.id})")
        except ValueError:
            continue
    
    db.commit()
    logger.info(f"Committed {len(notifications_to_send)} notifications to database")
    
    # Send bot notifications using Telegram Bot API immediately
    import requests
    
    logger.info(f"Starting to send {len(notifications_to_send)} bot notifications")
    
    for notif in notifications_to_send:
        try:
            # Get user's telegram_id from the same db session
            user = db.query(User).filter(User.id == notif['user_id']).first()
            if not user:
                logger.error(f"User {notif['user_id']} not found in database")
                continue
            
            logger.info(f"Sending notification to telegram_id={user.telegram_id}")
            
            # Create notification message
            webapp_url = f"https://t.me/{settings.telegram_bot_username}/webapp?startapp=confession_{notif['confession_id']}"
            
            comment_preview = notif['comment_text'][:100]
            if len(notif['comment_text']) > 100:
                comment_preview += "..."
            
            if notif['type'] == 'confession_comment':
                message = (
                    f"New comment on your Confession #{notif['confession_number']}\n\n"
                    f"Comment: {comment_preview}\n\n"
                    f"View: {webapp_url}"
                )
            elif notif['type'] == 'reply':
                message = (
                    f"Someone replied to your comment on Confession #{notif['confession_number']}\n\n"
                    f"Reply: {comment_preview}\n\n"
                    f"View: {webapp_url}"
                )
            elif notif['type'] == 'mention':
                message = (
                    f"You were mentioned in Confession #{notif['confession_number']}\n\n"
                    f"Comment: {comment_preview}\n\n"
                    f"View: {webapp_url}"
                )
            else:
                logger.warning(f"Unknown notification type: {notif['type']}")
                continue
            
            # Send via Telegram Bot API
            url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
            payload = {
                'chat_id': user.telegram_id,
                'text': message
            }
            
            logger.info(f"Sending notification to chat_id={user.telegram_id}")
            response = requests.post(url, json=payload, timeout=5)
            
            if response.status_code == 200:
                logger.info(f"✓ Notification sent successfully to user {user.telegram_id}")
            else:
                logger.error(f"✗ Failed to send notification (status={response.status_code}): {response.text}")
                
        except Exception as e:
            logger.error(f"✗ Exception sending notification to user {notif['user_id']}: {e}", exc_info=True)

def _update_channel_comment_count(confession_id: int, channel_message_id: int):
    """Update the comment count in the channel message button."""
    if not channel_message_id:
        return
    
    try:
        import requests
        from threading import Thread
        
        def update_message():
            try:
                # Get comment count
                from database import SessionLocal
                db = SessionLocal()
                comment_count = db.query(Comment).filter(Comment.confession_id == confession_id).count()
                db.close()
                
                # Update button text via Telegram API
                url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/editMessageReplyMarkup"
                
                bot_webapp_url = f"https://t.me/{settings.telegram_bot_username}/webapp?startapp=confession_{confession_id}"
                
                payload = {
                    'chat_id': settings.telegram_channel_id,
                    'message_id': channel_message_id,
                    'reply_markup': {
                        'inline_keyboard': [[{
                            'text': f'💬 View Comments ({comment_count})',
                            'url': bot_webapp_url,
                        }]]
                    }
                }
                
                response = requests.post(url, json=payload, timeout=5)
                if response.status_code == 200:
                    logger.info(f"Updated comment count to {comment_count} for confession {confession_id}")
                else:
                    logger.debug(f"Could not update button (this is normal if message is old): {response.text}")
                    
            except Exception as e:
                logger.debug(f"Could not update comment count: {e}")
        
        # Run in background thread
        Thread(target=update_message, daemon=True).start()
        
    except Exception as e:
        logger.debug(f"Error scheduling comment count update: {e}")

@app.get("/profile")
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user profile with confessions and stats."""
    confessions = db.query(Confession).filter(
        Confession.user_id == current_user.id
    ).order_by(Confession.created_at.desc()).all()
    
    total_comments = db.query(Comment).filter(
        Comment.user_id == current_user.id
    ).count()
    
    return {
        "anonymous_id": str(current_user.anonymous_id),
        "confessions": [
            {
                "id": c.id,
                "confession_number": c.confession_number,
                "text": c.text,
                "tags": c.tags,
                "status": c.status,
                "created_at": c.created_at.isoformat()
            }
            for c in confessions
        ],
        "total_comments": total_comments,
        "created_at": current_user.created_at.isoformat()
    }

@app.get("/notifications")
def get_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user notifications."""
    notifications = db.query(Notification).filter(
        Notification.user_id == current_user.id
    ).order_by(Notification.sent_at.desc()).limit(50).all()
    
    return {
        "notifications": [
            {
                "id": n.id,
                "type": n.type,
                "confession_id": n.confession_id,
                "comment_id": n.comment_id,
                "is_read": n.is_read,
                "sent_at": n.sent_at.isoformat()
            }
            for n in notifications
        ]
    }

@app.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark notification as read."""
    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id
    ).first()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    notification.is_read = True
    db.commit()
    
    return {"status": "ok"}

@app.post("/confessions/{confession_id}/react")
def add_reaction(
    confession_id: int,
    reaction_type: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add or toggle reaction to confession."""
    from models import Reaction
    
    if reaction_type not in VALID_REACTIONS:
        raise HTTPException(status_code=400, detail="Invalid reaction type")
    
    # Check if confession exists
    confession = db.query(Confession).filter(
        Confession.id == confession_id,
        Confession.status == "approved"
    ).first()
    
    if not confession:
        raise HTTPException(status_code=404, detail="Confession not found")
    
    # Check if reaction already exists
    existing = db.query(Reaction).filter(
        Reaction.user_id == current_user.id,
        Reaction.confession_id == confession_id,
        Reaction.reaction_type == reaction_type
    ).first()
    
    if existing:
        # Remove reaction (toggle off)
        db.delete(existing)
        db.commit()
        return {"status": "removed"}
    else:
        # Add reaction
        reaction = Reaction(
            user_id=current_user.id,
            confession_id=confession_id,
            reaction_type=reaction_type
        )
        db.add(reaction)
        db.commit()
        return {"status": "added"}

@app.get("/confessions/{confession_id}/reactions")
def get_reactions(confession_id: int, db: Session = Depends(get_db)):
    """Get reaction counts for confession - Public endpoint."""
    from models import Reaction
    from sqlalchemy import func
    
    reactions = db.query(
        Reaction.reaction_type,
        func.count(Reaction.id).label('count')
    ).filter(
        Reaction.confession_id == confession_id
    ).group_by(Reaction.reaction_type).all()
    
    return {
        "reactions": {r.reaction_type: r.count for r in reactions}
    }

@app.post("/comments/{comment_id}/react")
def add_comment_reaction(
    comment_id: int,
    reaction_type: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add or toggle reaction to comment."""
    from models import Reaction
    
    if reaction_type not in VALID_REACTIONS:
        raise HTTPException(status_code=400, detail="Invalid reaction type")
    
    # Check if comment exists
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    
    # Check if reaction already exists
    existing = db.query(Reaction).filter(
        Reaction.user_id == current_user.id,
        Reaction.comment_id == comment_id,
        Reaction.reaction_type == reaction_type
    ).first()
    
    if existing:
        # Remove reaction (toggle off)
        db.delete(existing)
        db.commit()
        return {"status": "removed"}
    else:
        # Add reaction
        reaction = Reaction(
            user_id=current_user.id,
            comment_id=comment_id,
            reaction_type=reaction_type
        )
        db.add(reaction)
        db.commit()
        return {"status": "added"}

@app.get("/profile/stats")
def get_user_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user statistics."""
    from models import UserStats
    
    stats = db.query(UserStats).filter(UserStats.user_id == current_user.id).first()
    
    if not stats:
        return {
            "total_confessions": 0,
            "approved_confessions": 0,
            "total_comments": 0,
            "total_reactions_received": 0
        }
    
    return {
        "total_confessions": stats.total_confessions,
        "approved_confessions": stats.approved_confessions,
        "total_comments": stats.total_comments,
        "total_reactions_received": stats.total_reactions_received,
        "last_confession_at": stats.last_confession_at.isoformat() if stats.last_confession_at else None,
        "last_comment_at": stats.last_comment_at.isoformat() if stats.last_comment_at else None
    }

@app.get("/admin/stats")
def get_admin_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get admin dashboard statistics."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    from sqlalchemy import func
    
    total_users = db.query(func.count(User.id)).scalar()
    total_confessions = db.query(func.count(Confession.id)).scalar()
    pending_confessions = db.query(func.count(Confession.id)).filter(
        Confession.status == "pending"
    ).scalar()
    approved_confessions = db.query(func.count(Confession.id)).filter(
        Confession.status == "approved"
    ).scalar()
    total_comments = db.query(func.count(Comment.id)).scalar()
    
    return {
        "total_users": total_users,
        "total_confessions": total_confessions,
        "pending_confessions": pending_confessions,
        "approved_confessions": approved_confessions,
        "total_comments": total_comments
    }

@app.post("/admin/broadcast")
def create_broadcast(
    message: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a broadcast message (admin only)."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    from models import Broadcast
    from sqlalchemy import func
    
    total_users = db.query(func.count(User.id)).filter(User.is_banned == False).scalar()
    
    broadcast = Broadcast(
        admin_id=current_user.id,
        message=message,
        total_users=total_users,
        status="pending"
    )
    db.add(broadcast)
    db.commit()
    db.refresh(broadcast)
    
    return {
        "id": broadcast.id,
        "message": broadcast.message,
        "total_users": broadcast.total_users,
        "status": broadcast.status
    }

@app.post("/admin/lock/{confession_id}")
def lock_confession(
    confession_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lock confession for approval (prevent duplicate approval)."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    from sqlalchemy import text
    from datetime import datetime
    
    confession = db.query(Confession).filter(Confession.id == confession_id).first()
    
    if not confession:
        raise HTTPException(status_code=404, detail="Confession not found")
    
    if confession.status != "pending":
        raise HTTPException(status_code=400, detail="Confession already processed")
    
    # Check if locked by another admin
    if confession.locked_by and confession.locked_by != current_user.id:
        # Check if lock is still valid (< 5 minutes)
        if confession.locked_at:
            from datetime import timedelta
            if datetime.now() - confession.locked_at < timedelta(minutes=5):
                raise HTTPException(status_code=409, detail="Confession locked by another admin")
    
    # Lock confession
    confession.locked_by = current_user.id
    confession.locked_at = datetime.now()
    db.commit()
    
    return {"status": "locked"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.api_host, port=settings.api_port)
