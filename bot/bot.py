import html
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
from sqlalchemy.orm import Session
import sys
import os

# Add backend directory to path
backend_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backend')
sys.path.insert(0, backend_path)

from database import SessionLocal
from models import User, Confession, AdminAction
from config import settings
from utils import parse_tags, format_confession_text

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Bot state
AWAITING_CONFESSION = "awaiting_confession"

def get_db():
    return SessionLocal()

def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids_list

async def start_menu(query_or_update, context: ContextTypes.DEFAULT_TYPE):
    """Show the main menu."""
    if isinstance(query_or_update, Update):
        user = query_or_update.effective_user
        send_func = query_or_update.message.reply_text
    else:
        user = query_or_update.from_user
        send_func = query_or_update.edit_message_text
    
    keyboard = [
        [InlineKeyboardButton("💻 Submit Tech Confession", callback_data="submit_confession")],
        [InlineKeyboardButton("👨‍💻 My Developer Profile", callback_data="my_profile")],
    ]
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await send_func(
        "Welcome to Tech Confessions! 💻🚀\n\n"
        "Share your coding struggles, career thoughts, and tech experiences anonymously.\n"
        "Your identity is protected by encryption.\n\n"
        "What would you like to do?",
        reply_markup=reply_markup
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    user = update.effective_user
    db = get_db()
    
    try:
        # Get or create user
        db_user = db.query(User).filter(User.telegram_id == user.id).first()
        if not db_user:
            db_user = User(telegram_id=user.id)
            db.add(db_user)
            db.commit()
            db.refresh(db_user)
        
        await start_menu(update, context)
    except Exception as e:
        logger.error(f"Error in start command: {e}")
        await update.message.reply_text(
            "Sorry, there was an error. Please try again later."
        )
    finally:
        db.close()

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle button callbacks."""
    query = update.callback_query
    await query.answer()
    
    if query.data == "submit_confession":
        context.user_data['state'] = AWAITING_CONFESSION
        await query.edit_message_text(
            "💻 Share your tech confession!\n\n"
            "Tell us about:\n"
            "• 🐛 Bugs that haunted you\n"
            "• 🚀 Deployment disasters\n"
            "• 💼 Career struggles\n"
            "• 🎓 Learning challenges\n"
            "• 🔥 Hot takes on tech\n\n"
            "Add hashtags like #javascript #python #career #debugging\n\n"
            "Your identity remains anonymous and secure."
        )
    
    elif query.data == "my_profile":
        await show_profile(query, context)
    
    elif query.data.startswith("approve_"):
        confession_id = int(query.data.split("_")[1])
        await approve_confession(query, context, confession_id)
    
    elif query.data.startswith("decline_"):
        confession_id = int(query.data.split("_")[1])
        await decline_confession(query, context, confession_id)
    
    elif query.data == "back_to_menu":
        await start_menu(query, context)

async def show_profile(query, context):
    """Show user profile."""
    db = get_db()
    try:
        user = db.query(User).filter(User.telegram_id == query.from_user.id).first()
        
        if not user:
            await query.edit_message_text("❌ User not found")
            return
        
        confessions = db.query(Confession).filter(Confession.user_id == user.id).all()
        
        pending = sum(1 for c in confessions if c.status == "pending")
        approved = sum(1 for c in confessions if c.status == "approved")
        declined = sum(1 for c in confessions if c.status == "declined")
        
        text = (
            f"👨‍💻 Your Developer Profile\n\n"
            f"🆔 Anonymous Dev ID: <code>{user.anonymous_id}</code>\n\n"
            f"📊 Tech Confession Stats:\n"
            f"• Total Confessions: {len(confessions)}\n"
            f"• ⏳ Under Review: {pending}\n"
            f"• ✅ Published: {approved}\n"
            f"• ❌ Rejected: {declined}\n\n"
            f"Recent tech confessions:\n"
        )
        
        for confession in confessions[:5]:
            status_emoji = {"pending": "⏳", "approved": "✅", "declined": "❌"}[confession.status]
            number = f"#{confession.confession_number}" if confession.confession_number else "N/A"
            preview = html.escape(confession.text[:50])
            text += f"\n{status_emoji} {number}: {preview}..."
        
        keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="back_to_menu")]]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
    finally:
        db.close()

async def approve_confession(query, context, confession_id: int):
    """Approve and post confession to channel."""
    if not is_admin(query.from_user.id):
        await query.answer("❌ Unauthorized", show_alert=True)
        return
    
    db = get_db()
    try:
        confession = db.query(Confession).filter(Confession.id == confession_id).first()
        
        if not confession:
            await query.answer("❌ Confession not found", show_alert=True)
            return
        
        if confession.status != "pending":
            await query.answer("❌ Confession already processed", show_alert=True)
            return
        
        # Assign confession number
        from sqlalchemy import text
        result = db.execute(text("SELECT nextval('confession_number_seq')"))
        confession_number = result.scalar()
        
        confession.confession_number = confession_number
        confession.status = "approved"
        admin_user = db.query(User).filter(User.telegram_id == query.from_user.id).first()
        if admin_user:
            confession.approved_by = admin_user.id
        
        # Post to channel
        text_content = format_confession_text(confession_number, confession.text, confession.tags)
        
        # Use regular URL button for now (WebApp has issues with button type)
        webapp_url = f"{settings.webapp_url}?confession={confession.id}"
        logger.info(f"Creating button with URL: {webapp_url}")
        
        keyboard = [[InlineKeyboardButton(
            text="💬 View Comments",
            url=webapp_url
        )]]
        
        message = await context.bot.send_message(
            chat_id=settings.telegram_channel_id,
            text=text_content,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        confession.channel_message_id = message.message_id
        
        # Log admin action
        if admin_user:
            db.add(AdminAction(
                admin_id=admin_user.id,
                action_type="approve",
                target_type="confession",
                target_id=confession.id
            ))
        
        db.commit()
        
        await query.edit_message_text(
            f"✅ Tech Confession #{confession_number} approved and posted to channel!"
        )
        
        # Notify the user
        try:
            confession_user = db.query(User).filter(User.id == confession.user_id).first()
            if confession_user:
                await context.bot.send_message(
                    chat_id=confession_user.telegram_id,
                    text=f"🚀 Your tech confession has been approved and posted as Tech Confession #{confession_number}!"
                )
        except Exception as e:
            logger.error(f"Failed to notify user: {e}")
            
    except Exception as e:
        logger.error(f"Error approving confession: {e}")
        await query.answer("❌ Error approving confession", show_alert=True)
    finally:
        db.close()

async def decline_confession(query, context, confession_id: int):
    """Decline confession."""
    if not is_admin(query.from_user.id):
        await query.answer("❌ Unauthorized", show_alert=True)
        return
    
    db = get_db()
    try:
        confession = db.query(Confession).filter(Confession.id == confession_id).first()
        
        if not confession:
            await query.answer("❌ Confession not found", show_alert=True)
            return
        
        if confession.status != "pending":
            await query.answer("❌ Confession already processed", show_alert=True)
            return
        
        confession.status = "declined"
        
        # Log admin action
        admin_user = db.query(User).filter(User.telegram_id == query.from_user.id).first()
        if admin_user:
            db.add(AdminAction(
                admin_id=admin_user.id,
                action_type="decline",
                target_type="confession",
                target_id=confession.id
            ))
        
        db.commit()
        
        await query.edit_message_text(
            f"❌ Tech Confession #{confession_id} declined"
        )
        
        # Notify the user
        try:
            confession_user = db.query(User).filter(User.id == confession.user_id).first()
            if confession_user:
                await context.bot.send_message(
                    chat_id=confession_user.telegram_id,
                    text="Your tech confession was not approved. Please ensure it follows our community guidelines and is tech-related."
                )
        except Exception as e:
            logger.error(f"Failed to notify user: {e}")
            
    except Exception as e:
        logger.error(f"Error declining confession: {e}")
        await query.answer("❌ Error declining confession", show_alert=True)
    finally:
        db.close()

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text messages."""
    if context.user_data.get('state') == AWAITING_CONFESSION:
        db = get_db()
        try:
            user = db.query(User).filter(User.telegram_id == update.effective_user.id).first()
            
            if not user:
                user = User(telegram_id=update.effective_user.id)
                db.add(user)
                db.commit()
            if user.is_banned:
                context.user_data.pop('state', None)
                await update.message.reply_text("You are banned from submitting confessions.")
                return
                db.refresh(user)
            
            # Parse tags
            tags = parse_tags(update.message.text)
            
            # Create confession
            confession = Confession(
                user_id=user.id,
                text=update.message.text,
                tags=tags,
                status="pending"
            )
            db.add(confession)
            db.commit()
            db.refresh(confession)
            
            context.user_data['state'] = None
            
            await update.message.reply_text(
                "✅ Your tech confession has been submitted!\n\n"
                "It will be reviewed by our tech moderators and posted if approved.\n"
                "You'll be notified once it's processed."
            )
            
            # Notify all admins
            await notify_admins_new_confession(context, confession, db)
            
        finally:
            db.close()
    else:
        # Any other text message - show start menu
        await start_menu(update, context)

async def notify_admins_new_confession(context, confession: Confession, db):
    """Send confession to all admins for review."""
    tags_str = ' '.join(f'#{tag}' for tag in confession.tags) if confession.tags else 'No tags'
    
    text = (
        f"💻 New Tech Confession #{confession.id}\n\n"
        f"{confession.text}\n\n"
        f"Tags: {tags_str}\n"
        f"Submitted: {confession.created_at.strftime('%Y-%m-%d %H:%M')}"
    )
    
    keyboard = [
        [
            InlineKeyboardButton("✅ Approve", callback_data=f"approve_{confession.id}"),
            InlineKeyboardButton("❌ Decline", callback_data=f"decline_{confession.id}")
        ]
    ]
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    for admin_id in settings.admin_ids_list:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=text,
                reply_markup=reply_markup
            )
        except Exception as e:
            logger.error(f"Failed to notify admin {admin_id}: {e}")

def main():
    """Start the bot."""
    application = Application.builder().token(settings.telegram_bot_token).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    logger.info("Bot started")
    application.run_polling()

if __name__ == "__main__":
    main()
