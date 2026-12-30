import logging
from pyrogram import Client, filters , enums
from pyrogram.types import (
    InlineKeyboardMarkup, 
    InlineKeyboardButton,
    WebAppInfo,
    CallbackQuery,
    Message
)
from sqlalchemy.orm import Session
import sys
import os

# Add backend directory to path
backend_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backend')
sys.path.insert(0, backend_path)

from database import SessionLocal
from models import User, Confession, AdminAction, Notification, Comment
from config import settings
from utils import parse_tags, format_confession_text

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Bot state storage (in production, use Redis)
user_states = {}
broadcast_states = {}  # For broadcast message composition

# Initialize Pyrogram client
app = Client(
    "confession_bot",
    api_id=settings.telegram_api_id if settings.telegram_api_id else None,
    api_hash=settings.telegram_api_hash if settings.telegram_api_hash else None,
    bot_token=settings.telegram_bot_token
)

def get_db():
    return SessionLocal()

def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids_list

# Start command
@app.on_message(filters.command("start") & filters.private)
async def start_command(client: Client, message: Message):
    user_id = message.from_user.id
    db = get_db()
    
    try:
        # Get or create user
        db_user = db.query(User).filter(User.telegram_id == user_id).first()
        if not db_user:
            db_user = User(telegram_id=user_id)
            db.add(db_user)
            db.commit()
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📝 Submit Confession", callback_data="submit_confession",style=enums.ButtonStyle.PRIMARY)],
            [
                InlineKeyboardButton("� My Confessions", callback_data="my_confessions"),
                InlineKeyboardButton("� My Comments", callback_data="my_comments")
            ],
            [InlineKeyboardButton("� My Profile", callback_data="my_profile")],
            [InlineKeyboardButton("📊 My Stats", callback_data="my_stats")],
            [InlineKeyboardButton("🔔 Notifications", callback_data="notifications",style=enums.ButtonStyle.PRIMARY)]
        ])
        
        if is_admin(user_id):
            keyboard.inline_keyboard.append([InlineKeyboardButton("⚙️ Admin Panel", callback_data="admin_panel",style=enums.ButtonStyle.DANGER)])
        
        await message.reply_text(
            "Welcome to Anonymous Confessions! 🎭\n\n"
            "Share your thoughts anonymously and read other @mtusecrets.\n\n"
            "What would you like to do?",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in start command: {e}")
        await message.reply_text("Sorry, there was an error. Please try again later.")
    finally:
        db.close()

# Broadcast command (admin only)
@app.on_message(filters.command("broadcast") & filters.private)
async def broadcast_command(client: Client, message: Message):
    user_id = message.from_user.id
    
    if not is_admin(user_id):
        await message.reply_text("❌ This command is for admins only")
        return
    
    broadcast_states[user_id] = "awaiting_broadcast"
    await message.reply_text(
        "📢 Broadcast Mode\n\n"
        "Send me the message you want to broadcast to all users.\n\n"
        "This will be sent to all non-banned users."
    )

# Handle callback queries
@app.on_callback_query()
async def handle_callback(client: Client, callback_query: CallbackQuery):
    data = callback_query.data
    user_id = callback_query.from_user.id
    
    if data == "submit_confession":
        user_states[user_id] = "awaiting_confession"
        await callback_query.message.edit_text(
            "📝 Send me your confession.\n\n"
            "You can:\n"
            "• Write text with hashtags (#love #career)\n"
            "• Send a photo with caption\n"
            "• Send a video with caption\n\n"
            "Your identity will remain anonymous."
        )
    
    elif data == "my_profile":
        await show_profile(client, callback_query)
    
    elif data == "my_confessions":
        await show_my_confessions(client, callback_query, page=0)
    
    elif data.startswith("confessions_page_"):
        page = int(data.split("_")[-1])
        await show_my_confessions(client, callback_query, page=page)
    
    elif data == "my_comments":
        await show_my_comments(client, callback_query, page=0)
    
    elif data.startswith("comments_page_"):
        page = int(data.split("_")[-1])
        await show_my_comments(client, callback_query, page=page)
    
    elif data == "my_stats":
        await show_user_stats(client, callback_query)
    
    elif data == "notifications":
        await show_notifications(client, callback_query)
    
    elif data == "admin_panel":
        if is_admin(user_id):
            await show_admin_panel(client, callback_query)
        else:
            await callback_query.answer("❌ Unauthorized", show_alert=True)
    
    elif data == "back_to_menu":
        await show_menu(client, callback_query.message, edit=True)
        
    elif data.startswith("approve_"):
        confession_id = int(data.split("_")[1])
        await approve_confession(client, callback_query, confession_id)
    
    elif data.startswith("decline_"):
        confession_id = int(data.split("_")[1])
        await decline_confession(client, callback_query, confession_id)
    
    await callback_query.answer()

# Handle text messages
@app.on_message(filters.text & filters.private & ~filters.command("start") & ~filters.command("broadcast") & ~filters.me)
async def handle_text(client: Client, message: Message):
    user_id = message.from_user.id
    
    if user_states.get(user_id) == "awaiting_confession":
        await process_confession(client, message, text=message.text)
    elif broadcast_states.get(user_id) == "awaiting_broadcast":
        await process_broadcast(client, message)
    else:
        # Show menu for any other text
        await show_menu(client, message, edit=False)

# Handle photos
@app.on_message(filters.photo & filters.private & ~filters.me)
async def handle_photo(client: Client, message: Message):
    user_id = message.from_user.id
    
    if user_states.get(user_id) == "awaiting_confession":
        caption = message.caption or ""
        await process_confession(
            client, message, 
            text=caption, 
            media_type="photo",
            media_file_id=message.photo.file_id
        )
    else:
        await message.reply_text("Please use /start to submit a confession")

# Handle videos
@app.on_message(filters.video & filters.private & ~filters.me)
async def handle_video(client: Client, message: Message):
    user_id = message.from_user.id
    
    if user_states.get(user_id) == "awaiting_confession":
        caption = message.caption or ""
        await process_confession(
            client, message,
            text=caption,
            media_type="video",
            media_file_id=message.video.file_id
        )
    else:
        await message.reply_text("Please use /start to submit a confession")

async def process_confession(client: Client, message: Message, text: str, media_type: str = None, media_file_id: str = None):
    """Process confession submission."""
    user_id = message.from_user.id
    db = get_db()
    
    try:
        user = db.query(User).filter(User.telegram_id == user_id).first()
        
        if not user:
            user = User(telegram_id=user_id)
            db.add(user)
            db.commit()
            db.refresh(user)
        
        # Parse tags
        tags = parse_tags(text)
        
        # Create confession
        confession = Confession(
            user_id=user.id,
            text=text,
            tags=tags,
            status="pending",
            media_type=media_type,
            media_file_id=media_file_id
        )
        db.add(confession)
        db.commit()
        db.refresh(confession)
        
        user_states[user_id] = None
        
        media_info = f"\n📷 Media: {media_type}" if media_type else ""
        await message.reply_text(
            f"✅ Your confession has been submitted!{media_info}\n\n"
            "It will be reviewed by admins and posted if approved.\n"
            "You'll be notified once it's processed."
        )
        
        # Notify all admins
        await notify_admins_new_confession(client, confession, db)
        
    finally:
        db.close()

async def process_broadcast(client: Client, message: Message):
    """Process broadcast message."""
    user_id = message.from_user.id
    
    if not is_admin(user_id):
        return
    
    db = get_db()
    try:
        from models import Broadcast
        
        # Create broadcast
        total_users = db.query(User).filter(User.is_banned == False).count()
        
        broadcast = Broadcast(
            admin_id=db.query(User).filter(User.telegram_id == user_id).first().id,
            message=message.text,
            total_users=total_users,
            status="sending"
        )
        db.add(broadcast)
        db.commit()
        db.refresh(broadcast)
        
        broadcast_states[user_id] = None
        
        await message.reply_text(f"📢 Broadcasting to {total_users} users...")
        
        # Send to all users
        users = db.query(User).filter(User.is_banned == False).all()
        sent = 0
        failed = 0
        
        for user in users:
            try:
                await client.send_message(
                    chat_id=user.telegram_id,
                    text=f"📢 Announcement from Admin:\n\n{message.text}"
                )
                sent += 1
            except Exception as e:
                logger.error(f"Failed to send broadcast to {user.telegram_id}: {e}")
                failed += 1
        
        # Update broadcast status
        broadcast.sent_count = sent
        broadcast.failed_count = failed
        broadcast.status = "completed"
        from datetime import datetime
        broadcast.completed_at = datetime.now()
        db.commit()
        
        await message.reply_text(
            f"✅ Broadcast completed!\n\n"
            f"Sent: {sent}\n"
            f"Failed: {failed}"
        )
        
    finally:
        db.close()

async def show_menu(client: Client, message: Message, edit: bool = False):
    """Show the main menu."""
    user_id = message.from_user.id if hasattr(message, 'from_user') else message.chat.id
    
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Submit Confession", callback_data="submit_confession")],
        [
            InlineKeyboardButton("� My Confessions", callback_data="my_confessions"),
            InlineKeyboardButton("� My Comments", callback_data="my_comments")
        ],
        [InlineKeyboardButton("👤 My Profile", callback_data="my_profile")],
        [InlineKeyboardButton("📊 My Stats", callback_data="my_stats")],
        [InlineKeyboardButton("🔔 Notifications", callback_data="notifications")]
    ])
    
    if is_admin(user_id):
        keyboard.inline_keyboard.append([InlineKeyboardButton("⚙️ Admin Panel", callback_data="admin_panel")])
    
    text = (
        "Welcome to Anonymous Confessions! 🎭\n\n"
        "Share your thoughts anonymously. Your identity is protected.\n\n"
        "What would you like to do?"
    )
    
    if edit:
        await message.edit_text(text, reply_markup=keyboard)
    else:
        await message.reply_text(text, reply_markup=keyboard)

async def show_my_confessions(client: Client, callback_query: CallbackQuery, page: int = 0):
    """Show user's confessions with links and pagination."""
    db = get_db()
    try:
        user = db.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
        if not user:
            await callback_query.message.edit_text("User not found")
            return
        
        per_page = 10
        offset = page * per_page
        
        # Get total count
        total = db.query(Confession).filter(Confession.user_id == user.id).count()
        
        confessions = db.query(Confession).filter(
            Confession.user_id == user.id
        ).order_by(Confession.created_at.desc()).limit(per_page).offset(offset).all()
        
        if not confessions and page == 0:
            text = "My Confessions\n\nYou haven't submitted any confessions yet."
        else:
            text = f"My Confessions (Page {page + 1})\n"
            text += f"Total: {total}\n\n"
            
            for confession in confessions:
                status_emoji = {
                    "pending": "Pending",
                    "approved": "Approved",
                    "declined": "Declined"
                }[confession.status]
                
                # Truncate text
                preview = confession.text[:40] + "..." if len(confession.text) > 40 else confession.text
                
                if confession.status == "approved" and confession.confession_number:
                    # Create link to web app
                    webapp_url = f"https://t.me/{settings.telegram_bot_username}/webapp?startapp=confession_{confession.id}"
                    text += f"[{status_emoji}] #{confession.confession_number}\n{preview}\n{webapp_url}\n\n"
                else:
                    text += f"[{status_emoji}] {preview}\n\n"
        
        # Pagination buttons
        buttons = []
        nav_buttons = []
        
        if page > 0:
            nav_buttons.append(InlineKeyboardButton("Previous", callback_data=f"confessions_page_{page-1}",style=enums.ButtonStyle.DEFAULT))
        
        if (page + 1) * per_page < total:
            nav_buttons.append(InlineKeyboardButton("Next", callback_data=f"confessions_page_{page+1}",style=enums.ButtonStyle.PRIMARY))
        
        if nav_buttons:
            buttons.append(nav_buttons)
        
        buttons.append([InlineKeyboardButton("Back", callback_data="back_to_menu")])
        keyboard = InlineKeyboardMarkup(buttons)
        
        await callback_query.message.edit_text(text, reply_markup=keyboard)
    finally:
        db.close()

async def show_my_comments(client: Client, callback_query: CallbackQuery, page: int = 0):
    """Show user's comments with confession links and pagination."""
    db = get_db()
    try:
        user = db.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
        if not user:
            await callback_query.message.edit_text("User not found")
            return
        
        per_page = 10
        offset = page * per_page
        
        # Get total count
        total = db.query(Comment).join(
            Confession, Comment.confession_id == Confession.id
        ).filter(
            Comment.user_id == user.id,
            Confession.status == "approved"
        ).count()
        
        # Get comments with confession info
        comments = db.query(Comment, Confession).join(
            Confession, Comment.confession_id == Confession.id
        ).filter(
            Comment.user_id == user.id,
            Confession.status == "approved"
        ).order_by(Comment.created_at.desc()).limit(per_page).offset(offset).all()
        
        if not comments and page == 0:
            text = "My Comments\n\nYou haven't posted any comments yet."
        else:
            text = f"My Comments (Page {page + 1})\n"
            text += f"Total: {total}\n\n"
            
            for comment, confession in comments:
                # Truncate comment text
                preview = comment.text[:40] + "..." if len(comment.text) > 40 else comment.text
                
                # Create link to web app
                webapp_url = f"https://t.me/{settings.telegram_bot_username}/webapp?startapp=confession_{confession.id}"
                
                text += f"On #{confession.confession_number}:\n{preview}\n{webapp_url}\n\n"
        
        # Pagination buttons
        buttons = []
        nav_buttons = []
        
        if page > 0:
            nav_buttons.append(InlineKeyboardButton("Previous", callback_data=f"comments_page_{page-1}",style=enums.ButtonStyle.DEFAULT))
        
        if (page + 1) * per_page < total:
            nav_buttons.append(InlineKeyboardButton("Next", callback_data=f"comments_page_{page+1}",style=enums.ButtonStyle.PRIMARY))
        
        if nav_buttons:
            buttons.append(nav_buttons)
        
        buttons.append([InlineKeyboardButton("Back", callback_data="back_to_menu")])
        keyboard = InlineKeyboardMarkup(buttons)
        
        await callback_query.message.edit_text(text, reply_markup=keyboard)
    finally:
        db.close()

async def show_user_stats(client: Client, callback_query: CallbackQuery):
    """Show user statistics."""
    db = get_db()
    try:
        from models import UserStats
        
        user = db.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
        if not user:
            await callback_query.message.edit_text("❌ User not found")
            return
        
        stats = db.query(UserStats).filter(UserStats.user_id == user.id).first()
        
        if not stats:
            text = (
                "📊 Your Statistics\n\n"
                "No activity yet. Start by submitting a confession!"
            )
        else:
            text = (
                f"📊 Your Statistics\n\n"
                f"📝 Total Confessions: {stats.total_confessions}\n"
                f"✅ Approved: {stats.approved_confessions}\n"
                f"💬 Total Comments: {stats.total_comments}\n"
                f"❤️ Reactions Received: {stats.total_reactions_received}\n\n"
            )
            
            if stats.last_confession_at:
                text += f"Last confession: {stats.last_confession_at.strftime('%Y-%m-%d %H:%M')}\n"
            if stats.last_comment_at:
                text += f"Last comment: {stats.last_comment_at.strftime('%Y-%m-%d %H:%M')}"
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Back", callback_data="back_to_menu")]
        ])
        
        await callback_query.message.edit_text(text, reply_markup=keyboard)
    finally:
        db.close()

async def show_notifications(client: Client, callback_query: CallbackQuery):
    """Show user notifications."""
    db = get_db()
    try:
        user = db.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
        if not user:
            await callback_query.message.edit_text("❌ User not found")
            return
        
        notifications = db.query(Notification).filter(
            Notification.user_id == user.id
        ).order_by(Notification.sent_at.desc()).limit(10).all()
        
        if not notifications:
            text = "🔔 No notifications yet"
        else:
            text = "🔔 Recent Notifications:\n\n"
            
            for notif in notifications:
                status = "✅" if notif.is_read else "🔵"
                
                if notif.type == "confession_comment":
                    text += f"{status} New comment on your confession #{notif.confession_id}\n"
                elif notif.type == "reply":
                    text += f"{status} Reply to your comment on confession #{notif.confession_id}\n"
                elif notif.type == "mention":
                    text += f"{status} You were mentioned in confession #{notif.confession_id}\n"
                
                text += f"   {notif.sent_at.strftime('%Y-%m-%d %H:%M')}\n\n"
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Back", callback_data="back_to_menu")]
        ])
        
        await callback_query.message.edit_text(text, reply_markup=keyboard)
    finally:
        db.close()

async def show_admin_panel(client: Client, callback_query: CallbackQuery):
    """Show admin panel."""
    db = get_db()
    try:
        from sqlalchemy import func
        
        total_users = db.query(func.count(User.id)).scalar()
        pending = db.query(func.count(Confession.id)).filter(Confession.status == "pending").scalar()
        approved = db.query(func.count(Confession.id)).filter(Confession.status == "approved").scalar()
        total_comments = db.query(func.count(Comment.id)).scalar()
        
        text = (
            "⚙️ Admin Panel\n\n"
            f"👥 Total Users: {total_users}\n"
            f"⏳ Pending Confessions: {pending}\n"
            f"✅ Approved Confessions: {approved}\n"
            f"💬 Total Comments: {total_comments}\n\n"
            "Use /broadcast to send a message to all users"
        )
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Back", callback_data="back_to_menu")]
        ])
        
        await callback_query.message.edit_text(text, reply_markup=keyboard)
    finally:
        db.close()

async def show_profile(client: Client, callback_query: CallbackQuery):
    """Show user profile."""
    db = get_db()
    try:
        user = db.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
        
        if not user:
            await callback_query.message.edit_text("❌ User not found")
            return
        
        confessions = db.query(Confession).filter(Confession.user_id == user.id).all()
        
        pending = sum(1 for c in confessions if c.status == "pending")
        approved = sum(1 for c in confessions if c.status == "approved")
        declined = sum(1 for c in confessions if c.status == "declined")
        
        text = (
            f"👤 Your Profile\n\n"
            f"🆔 Anonymous ID: `{user.anonymous_id}`\n\n"
            f"📊 Statistics:\n"
            f"• Total Confessions: {len(confessions)}\n"
            f"• ⏳ Pending: {pending}\n"
            f"• ✅ Approved: {approved}\n"
            f"• ❌ Declined: {declined}\n\n"
            f"Recent confessions:\n"
        )
        
        for confession in confessions[:5]:
            status_emoji = {"pending": "⏳", "approved": "✅", "declined": "❌"}[confession.status]
            number = f"#{confession.confession_number}" if confession.confession_number else "N/A"
            text += f"\n{status_emoji} {number}: {confession.text[:50]}..."
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Back", callback_data="back_to_menu")]
        ])
        
        await callback_query.message.edit_text(text, reply_markup=keyboard)
    finally:
        db.close()

async def notify_admins_new_confession(client: Client, confession: Confession, db):
    """Send confession to all admins for review."""
    tags_str = ' '.join(f'#{tag}' for tag in confession.tags) if confession.tags else 'No tags'
    media_info = f"\n📷 Media: {confession.media_type}" if confession.media_type else ""
    
    text = (
        f"📝 New Confession #{confession.id}\n\n"
        f"{confession.text}\n\n"
        f"Tags: {tags_str}{media_info}\n"
        f"Submitted: {confession.created_at.strftime('%Y-%m-%d %H:%M')}"
    )
    
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Approve", callback_data=f"approve_{confession.id}",style=enums.ButtonStyle.SUCCESS),
            InlineKeyboardButton("❌ Decline", callback_data=f"decline_{confession.id}",style=enums.ButtonStyle.DANGER)
        ]
    ])
    
    for admin_id in settings.admin_ids_list:
        try:
            # Send with media preview if available
            if confession.media_type == "photo" and confession.media_file_id:
                await client.send_photo(
                    chat_id=admin_id,
                    photo=confession.media_file_id,
                    caption=text,
                    reply_markup=keyboard
                )
            elif confession.media_type == "video" and confession.media_file_id:
                await client.send_video(
                    chat_id=admin_id,
                    video=confession.media_file_id,
                    caption=text,
                    reply_markup=keyboard
                )
            else:
                await client.send_message(
                    chat_id=admin_id,
                    text=text,
                    reply_markup=keyboard
                )
        except Exception as e:
            logger.error(f"Failed to notify admin {admin_id}: {e}")

async def approve_confession(client: Client, callback_query: CallbackQuery, confession_id: int):
    """Approve and post confession to channel."""
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("❌ Unauthorized", show_alert=True)
        return
    
    db = get_db()
    try:
        confession = db.query(Confession).filter(Confession.id == confession_id).first()
        
        if not confession:
            await callback_query.answer("❌ Confession not found", show_alert=True)
            return
        
        if confession.status != "pending":
            await callback_query.answer("❌ Confession already processed", show_alert=True)
            return
        
        # Check if locked by another admin
        if confession.locked_by:
            admin_user = db.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
            if admin_user and confession.locked_by != admin_user.id:
                from datetime import datetime, timedelta
                if confession.locked_at and datetime.now() - confession.locked_at < timedelta(minutes=5):
                    await callback_query.answer("❌ Another admin is processing this", show_alert=True)
                    return
        
        # Lock confession
        admin_user = db.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
        if admin_user:
            from datetime import datetime
            confession.locked_by = admin_user.id
            confession.locked_at = datetime.now()
            db.commit()
        
        # Assign confession number
        from sqlalchemy import text
        result = db.execute(text("SELECT nextval('confession_number_seq')"))
        confession_number = result.scalar()
        
        confession.confession_number = confession_number
        confession.status = "approved"
        if admin_user:
            confession.approved_by = admin_user.id
        
        # Post to channel
        text_content = format_confession_text(confession_number, confession.text, confession.tags)
        
        # Use bot web app link with start parameter
        bot_webapp_url = f"https://t.me/{settings.telegram_bot_username}/webapp?startapp=confession_{confession.id}"
        logger.info(f"Creating button with bot webapp URL: {bot_webapp_url}")
       
        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        text='💬 View Comments (0)',
                        url=bot_webapp_url,
                        style=enums.ButtonStyle.PRIMARY
                    )
                ]
            ]
        )
        
        # Send with media if available
        if confession.media_type == "photo" and confession.media_file_id:
            message = await client.send_photo(
                chat_id=settings.telegram_channel_id,
                photo=confession.media_file_id,
                caption=text_content,
                reply_markup=keyboard
            )
        elif confession.media_type == "video" and confession.media_file_id:
            message = await client.send_video(
                chat_id=settings.telegram_channel_id,
                video=confession.media_file_id,
                caption=text_content,
                reply_markup=keyboard
            )
        else:
            message = await client.send_message(
                chat_id=settings.telegram_channel_id,
                text=text_content,
                reply_markup=keyboard
            )
        
        confession.channel_message_id = message.id
        
        # Log admin action
        if admin_user:
            db.add(AdminAction(
                admin_id=admin_user.id,
                action_type="approve",
                target_type="confession",
                target_id=confession.id
            ))
        
        db.commit()
        
        await callback_query.message.edit_text(
            f"✅ Confession #{confession_number} approved and posted to channel!"
        )
        
        # Notify the user
        try:
            confession_user = db.query(User).filter(User.id == confession.user_id).first()
            if confession_user:
                await client.send_message(
                    chat_id=confession_user.telegram_id,
                    text=f"🎉 Your confession has been approved and posted as Confession #{confession_number}!"
                )
        except Exception as e:
            logger.error(f"Failed to notify user: {e}")
            
    except Exception as e:
        logger.error(f"Error approving confession: {e}")
        await callback_query.answer("❌ Error approving confession", show_alert=True)
    finally:
        db.close()

async def decline_confession(client: Client, callback_query: CallbackQuery, confession_id: int):
    """Decline confession."""
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("❌ Unauthorized", show_alert=True)
        return
    
    db = get_db()
    try:
        confession = db.query(Confession).filter(Confession.id == confession_id).first()
        
        if not confession:
            await callback_query.answer("❌ Confession not found", show_alert=True)
            return
        
        if confession.status != "pending":
            await callback_query.answer("❌ Confession already processed", show_alert=True)
            return
        
        confession.status = "declined"
        
        # Log admin action
        admin_user = db.query(User).filter(User.telegram_id == callback_query.from_user.id).first()
        if admin_user:
            db.add(AdminAction(
                admin_id=admin_user.id,
                action_type="decline",
                target_type="confession",
                target_id=confession.id
            ))
        
        db.commit()
        
        await callback_query.message.edit_text(
            f"❌ Confession #{confession_id} declined"
        )
        
        # Notify the user
        try:
            confession_user = db.query(User).filter(User.id == confession.user_id).first()
            if confession_user:
                await client.send_message(
                    chat_id=confession_user.telegram_id,
                    text="Your confession was not approved. Please ensure it follows community guidelines."
                )
        except Exception as e:
            logger.error(f"Failed to notify user: {e}")
            
    except Exception as e:
        logger.error(f"Error declining confession: {e}")
        await callback_query.answer("❌ Error declining confession", show_alert=True)
    finally:
        db.close()

if __name__ == "__main__":
    logger.info("Bot started with Pyrogram")
    app.run()
