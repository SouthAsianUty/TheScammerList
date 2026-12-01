import os
import logging
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
    BotCommand,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)
from dotenv import load_dotenv
import database as db

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
WEB_URL = os.getenv("WEB_URL", "https://thescammerlist.up.railway.app").rstrip("/")
ADMIN_IDS = set()
raw_admins = os.getenv("ADMIN_IDS", "")
if raw_admins:
    for aid in raw_admins.split(","):
        aid = aid.strip()
        if aid.isdigit():
            ADMIN_IDS.add(int(aid))

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def is_group(update: Update) -> bool:
    if not update.effective_chat:
        return False
    return update.effective_chat.type in ["group", "supergroup"]


async def redirect_to_private(update: Update, context: ContextTypes.DEFAULT_TYPE, command_name: str = "this feature"):
    """Politely redirects group members to private DM to keep the group clean"""
    bot_username = context.bot.username or "TheScammerListBot"
    keyboard = [
        [
            InlineKeyboardButton("📩 Open Bot in Private (DM)", url=f"https://t.me/{bot_username}?start=from_group"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        f"🤫 **Group Cleanliness Policy**\n\n"
        f"To avoid disturbing other members, please use `{command_name}` in **Private Chat (DM)** with the bot.\n\n"
        f"Click the button below to message the bot directly 👇",
        reply_markup=reply_markup,
        parse_mode="Markdown",
    )


def get_main_keyboard(is_admin_user: bool = False) -> ReplyKeyboardMarkup:
    """Persistent bottom Menu Bar keyboard for quick access"""
    keyboard = [
        [KeyboardButton("🔍 Check Scammer"), KeyboardButton("📋 Scammer List")],
        [KeyboardButton("🚨 Report Scammer"), KeyboardButton("🌐 Web Portal")],
        [KeyboardButton("📖 Help & Rules")],
    ]
    if is_admin_user:
        keyboard.append([KeyboardButton("📥 Pending Reports"), KeyboardButton("➕ Add Scammer")])
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True, is_persistent=True)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    bot_username = context.bot.username or "TheScammerListBot"
    
    if is_group(update):
        # Clean guide for groups
        guide_text = (
            "🛡️ **ScamGuard Group Guide & Rules**\n\n"
            "To keep this group clean and spam-free, bot commands are handled in **Private Chat (DM)**.\n\n"
            "📌 **How to use:**\n"
            "1️⃣ Click the button below to start the bot in private.\n"
            "2️⃣ Check any username, Binance ID, or crypto wallet (`/check`).\n"
            "3️⃣ Report suspicious users or scammers (`/report`).\n"
            "4️⃣ Upload screenshots & transaction proofs on our Web Portal.\n\n"
            "🚨 **Group Protection:**\n"
            "The bot automatically monitors this group 24/7. If a known blacklisted scammer speaks here, an instant warning will be issued!"
        )
        keyboard = [
            [
                InlineKeyboardButton("🤖 Open Bot in Private (DM)", url=f"https://t.me/{bot_username}?start=help"),
            ]
        ]
        await update.message.reply_text(guide_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        return

    # Private DM guide
    admin_status = is_admin(update.effective_user.id)
    guide_text = (
        "📖 **TheScammerList Bot — Complete User Guide**\n\n"
        "Use the buttons on your bottom **Menu Bar** or type these commands:\n\n"
        "🔍 **Check a User / Address:**\n"
        "`/check <username or wallet or ID>`\n"
        "Check if a Telegram handle, Binance ID, UPI ID, or crypto wallet is blacklisted.\n\n"
        "📋 **View Scammer List:**\n"
        "`/scammers` — View recent registered scammers and amounts.\n\n"
        "🚨 **Report a Scammer:**\n"
        "`/report <username> <reason>`\n"
        "Submit a scam report for admin review.\n\n"
        "🌐 **Web Portal (Recommended for Proofs):**\n"
        "Upload screenshots, transaction receipts, and video proof directly on our website!\n\n"
    )
    if admin_status:
        guide_text += (
            "⚙️ **Admin Commands (Private Chat Only):**\n"
            "➕ `/add <username/id> <reason>` — Add directly to blacklist\n"
            "➖ `/remove <username/id>` — Remove from blacklist\n"
            "📥 `/pending` — Review pending scam reports\n"
            f"🔐 **Web Admin Panel:** {WEB_URL}/admin\n"
        )
    await update.message.reply_text(
        guide_text,
        reply_markup=get_main_keyboard(admin_status),
        parse_mode="Markdown",
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_group(update):
        await redirect_to_private(update, context, "/start")
        return

    admin_status = is_admin(update.effective_user.id)
    menu_bar = get_main_keyboard(admin_status)

    # Handle deep-linking query parameters from group buttons
    if context.args:
        arg = context.args[0].lower()
        if arg == "check":
            await update.message.reply_text(
                "🔍 **Check a User or Wallet:**\n\n"
                "Send: `/check <username or wallet address or phone>`\n"
                "Example: `/check @suspicious_person`",
                reply_markup=menu_bar,
                parse_mode="Markdown",
            )
            return
        elif arg == "report":
            await update.message.reply_text(
                "🚨 **Report a Scammer:**\n\n"
                "Send: `/report <username> <reason>`\n"
                "Example: `/report @badguy Took $100 and blocked`\n\n"
                "🌐 *Or upload full screenshots & transaction proofs at our website portal!*",
                reply_markup=menu_bar,
                parse_mode="Markdown",
            )
            return
        elif arg == "help":
            await help_command(update, context)
            return

    msg = (
        "🛡️ **Welcome to TheScammerList Bot!**\n\n"
        "We protect communities by maintaining a verified blacklist of scammers, fake escrow agents, and fraud accounts.\n\n"
        "👇 **Use the Menu Bar buttons below for quick access!**\n\n"
        "**Available Commands:**\n"
        "🔍 `/check <username/id/wallet>` - Search if someone is on the blacklist\n"
        "📋 `/scammers` - View recent registered scammers\n"
        "🚨 `/report <username/id> <reason>` - Report a scammer\n"
        "📖 `/help` - View complete user guide & rules\n\n"
    )
    if admin_status:
        msg += (
            "⚙️ **Admin Commands (Private Chat Only):**\n"
            "➕ `/add <username/id> <reason>` - Add directly to blacklist\n"
            "➖ `/remove <username/id>` - Remove from blacklist\n"
            "📥 `/pending` - View pending scam reports\n"
            f"🔐 **Web Admin Panel:** {WEB_URL}/admin\n"
        )
    await update.message.reply_text(msg, reply_markup=menu_bar, parse_mode="Markdown")


async def check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_group(update):
        await redirect_to_private(update, context, "/check")
        return

    if not context.args:
        await update.message.reply_text("Usage: `/check <username or ID or wallet or UPI>`", parse_mode="Markdown")
        return

    query = context.args[0]
    result = db.find_scammer(query)

    if result:
        text = (
            f"🚨 **SCAMMER BLACKLIST MATCH FOUND!**\n\n"
            f"👤 **Identifier:** `@{result['identifier']}`\n"
            f"📦 **Deal Item:** {result.get('deal_type', 'General')}\n"
            f"💳 **Payment Method:** {result.get('payment_method', 'N/A')}\n"
            f"💰 **Amount Lost:** {result.get('amount', 'N/A')}\n"
        )
        if result.get("payment_address"):
            text += f"📍 **Payment Info:** `{result['payment_address']}`\n"

        text += (
            f"📝 **Details:** {result['reason']}\n"
            f"📅 **Date Added:** {result['created_at']}\n"
        )

        proofs = result.get("proof_images", [])
        if proofs:
            text += f"\n🖼️ **Proof Screenshots:** {len(proofs)} verified image(s) on file."

        if result.get("proof_video"):
            text += f"\n🎥 **Video Proof:** {result['proof_video']}"

        text += "\n\n⚠️ *DO NOT trade, send funds, or deal with this user under any circumstance.*"
        await update.message.reply_text(text, parse_mode="Markdown")
    else:
        await update.message.reply_text(
            f"✅ No scam record found for `{query}` in our database.\n\n"
            f"*(Note: Always stay cautious, use escrow, and never send money upfront without verification.)*",
            parse_mode="Markdown",
        )


async def scammers_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_group(update):
        await redirect_to_private(update, context, "/scammers")
        return

    limit = 15
    scammers = db.list_scammers(limit=limit, offset=0)
    total = db.count_scammers()

    if not scammers:
        await update.message.reply_text("✅ The scammer list is currently empty!")
        return

    text = f"📋 **Known Scammers Blacklist** (Total: {total})\n\n"
    for idx, s in enumerate(scammers, start=1):
        ident = s["identifier"]
        amt = s.get("amount", "")
        method = s.get("payment_method", "")
        extra = f" [{amt} - {method}]" if amt and amt != "0" else ""
        text += f"{idx}. `@{ident}`{extra}\n   _{s['reason'][:60]}..._\n"

    if total > limit:
        text += f"\n_Showing latest {limit} entries. Use `/check <target>` or view our website for full proofs._"

    await update.message.reply_text(text, parse_mode="Markdown")


async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_group(update):
        await redirect_to_private(update, context, "/report")
        return

    if not context.args or len(context.args) < 2:
        guide_msg = (
            "🚨 **How to Report a Scammer:**\n\n"
            "Format: `/report <username/id/wallet> <reason / details>`\n\n"
            "Example:\n"
            "`/report @badguy Took $200 USDT for Telegram channel and blocked`\n\n"
            f"📸 **Best Way (With Screenshots):**\n"
            f"You can also upload full proof screenshots & receipts on our [Web Portal]({WEB_URL}/report)!"
        )
        try:
            await update.message.reply_text(guide_msg, parse_mode="Markdown")
        except Exception:
            await update.message.reply_text(
                "How to Report a Scammer:\nFormat: /report <username> <reason>\nExample: /report @badguy Took $200 and blocked"
            )
        return

    target = context.args[0]
    reason = " ".join(context.args[1:])
    user = update.effective_user
    norm_target = db.normalize_identifier(target)

    try:
        report_id = db.add_report(
            target=target,
            reason=reason,
            reported_by_id=user.id,
            reported_by_name=user.username or user.full_name,
        )

        resp_text = (
            f"✅ **Report Submitted Successfully!**\n\n"
            f"🆔 **Report ID:** `#{report_id}`\n"
            f"👤 **Target:** `@{norm_target}`\n"
            f"📝 **Details:** {reason}\n\n"
            f"Our admin team will review this report shortly. Thank you for protecting the community!"
        )
        try:
            await update.message.reply_text(resp_text, parse_mode="Markdown")
        except Exception:
            await update.message.reply_text(
                f"✅ Report submitted successfully for @{norm_target} (Report ID: #{report_id}). Admin team will review shortly!"
            )

        # Notify admins with approval buttons
        for admin_id in ADMIN_IDS:
            try:
                keyboard = [
                    [
                        InlineKeyboardButton("✅ Approve & Add", callback_data=f"rep_app_{report_id}"),
                        InlineKeyboardButton("❌ Reject", callback_data=f"rep_rej_{report_id}"),
                    ]
                ]
                admin_text = (
                    f"🚨 **New Scam Report Submitted (Telegram)**\n\n"
                    f"🆔 **Report ID:** #{report_id}\n"
                    f"👤 **Target:** `@{norm_target}`\n"
                    f"📝 **Reason:** {reason}\n"
                    f"👤 **Reported By:** @{user.username or user.full_name} (`{user.id}`)\n"
                )
                try:
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=admin_text,
                        reply_markup=InlineKeyboardMarkup(keyboard),
                        parse_mode="Markdown",
                    )
                except Exception:
                    # Fallback plain text if markdown parse fails
                    plain_text = f"🚨 New Scam Report #{report_id}!\nTarget: @{norm_target}\nReason: {reason}\nReported by: {user.username or user.full_name} ({user.id})"
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=plain_text,
                        reply_markup=InlineKeyboardMarkup(keyboard),
                    )
            except Exception as e:
                logger.warning(f"Could not notify admin {admin_id}: {e}")

    except Exception as e:
        logger.error(f"Error in report_command: {e}", exc_info=True)
        await update.message.reply_text("⚠️ An error occurred while saving your report. Please try again or use the Web Portal.")


async def add_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_group(update):
        await redirect_to_private(update, context, "/add")
        return

    user = update.effective_user
    if not is_admin(user.id):
        await update.message.reply_text("⛔ This command is restricted to administrators.")
        return

    if len(context.args) < 2:
        await update.message.reply_text(
            "Usage: `/add <username/id/wallet> <reason>`\n"
            "Example: `/add @badguy Stole $500 in P2P escrow scam`",
            parse_mode="Markdown",
        )
        return

    target = context.args[0]
    reason = " ".join(context.args[1:])
    added_by = f"@{user.username}" if user.username else user.full_name

    db.add_scammer(identifier=target, reason=reason, added_by=added_by)
    await update.message.reply_text(
        f"✅ Added `@{db.normalize_identifier(target)}` to the scammer blacklist.",
        parse_mode="Markdown",
    )


async def remove_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_group(update):
        await redirect_to_private(update, context, "/remove")
        return

    user = update.effective_user
    if not is_admin(user.id):
        await update.message.reply_text("⛔ This command is restricted to administrators.")
        return

    if not context.args:
        await update.message.reply_text("Usage: `/remove <username/id/wallet>`", parse_mode="Markdown")
        return

    target = context.args[0]
    if db.remove_scammer(target):
        await update.message.reply_text(f"✅ Removed `@{db.normalize_identifier(target)}` from the blacklist.")
    else:
        await update.message.reply_text(f"❓ Target `@{db.normalize_identifier(target)}` was not found in the blacklist.")


async def pending_reports_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_group(update):
        await redirect_to_private(update, context, "/pending")
        return

    user = update.effective_user
    if not is_admin(user.id):
        await update.message.reply_text("⛔ This command is restricted to administrators.")
        return

    reports = db.get_pending_reports()
    if not reports:
        await update.message.reply_text("✅ No pending reports!")
        return

    for rep in reports:
        keyboard = [
            [
                InlineKeyboardButton("✅ Approve & Add", callback_data=f"rep_app_{rep['id']}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"rep_rej_{rep['id']}"),
            ]
        ]
        text = (
            f"🆔 **Report #{rep['id']}**\n"
            f"👤 **Target:** `@{rep['target']}`\n"
            f"📦 **Deal:** {rep.get('deal_type', 'General')}\n"
            f"💰 **Amount:** {rep.get('amount', 'N/A')}\n"
            f"💳 **Payment:** {rep.get('payment_method', 'N/A')}\n"
            f"📝 **Reason:** {rep['reason']}\n"
            f"👤 **Reported by:** {rep['reported_by_name']}\n"
            f"📅 **Date:** {rep['created_at']}"
        )
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user

    if not is_admin(user.id):
        await query.edit_message_text("⛔ You are not authorized to perform this action.")
        return

    data = query.data
    if data.startswith("rep_app_"):
        report_id = int(data.replace("rep_app_", ""))
        rep = db.resolve_report(report_id, status="approved", reviewed_by=f"Admin @{user.username or user.first_name}")
        if rep:
            added_by = f"Admin @{user.username or user.first_name} (Report #{report_id})"
            db.add_scammer(
                identifier=rep["target"],
                reason=rep["reason"],
                added_by=added_by,
                deal_type=rep.get("deal_type", "General"),
                payment_method=rep.get("payment_method", "Unknown"),
                payment_address=rep.get("payment_address", ""),
                amount=rep.get("amount", "0"),
                proof_images=rep.get("proof_images", []),
                proof_video=rep.get("proof_video", ""),
            )
            await query.edit_message_text(
                f"✅ **Report #{report_id} APPROVED**\n"
                f"`@{rep['target']}` has been added to the database & website blacklist.",
                parse_mode="Markdown",
            )
    elif data.startswith("rep_rej_"):
        report_id = int(data.replace("rep_rej_", ""))
        rep = db.resolve_report(report_id, status="rejected", reviewed_by=f"Admin @{user.username or user.first_name}")
        if rep:
            await query.edit_message_text(
                f"❌ **Report #{report_id} REJECTED** for `@{rep['target']}`.",
                parse_mode="Markdown",
            )


async def group_monitor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Automatically tracks username/name changes and warns if a scammer posts"""
    if not update.effective_message or not update.effective_user:
        return

    # Only monitor messages in groups
    if not is_group(update):
        return

    user = update.effective_user
    username = user.username or ""
    user_id = str(user.id)
    full_name = user.full_name or "Unknown"

    # 1. Track username & display name changes
    change = db.check_and_update_user_history(
        user_id=user.id,
        username=username if username else None,
        full_name=full_name,
    )

    if change:
        alert_lines = ["🔄 **USER IDENTITY CHANGE DETECTED!**", f"👤 **Member:** {user.mention_markdown()} (`ID: {user.id}`)"]
        
        if change.get("username_changed"):
            old_u = f"@{change['old_username']}" if change['old_username'] else "None"
            new_u = f"@{change['new_username']}" if change['new_username'] else "None"
            alert_lines.append(f"• **Username Changed:** `{old_u}` ➔ `{new_u}`")

        if change.get("name_changed"):
            alert_lines.append(f"• **Name Changed:** `{change['old_name']}` ➔ `{change['new_name']}`")

        # Check if the OLD username was blacklisted!
        old_user_scam = None
        if change.get("old_username"):
            old_user_scam = db.find_scammer(change["old_username"])

        if old_user_scam:
            alert_lines.append(
                f"\n🚨 **CRITICAL WARNING:** This user's previous username `@{change['old_username']}` was found on our **SCAMMER BLACKLIST**!"
            )
        else:
            alert_lines.append("\n⚠️ *Note: Scammers often change handles or names to disguise themselves or impersonate admins.*")

        change_msg = "\n".join(alert_lines)
        await update.effective_message.reply_text(change_msg, parse_mode="Markdown")

    # 2. Check if the current user is a known scammer
    scammer_record = None
    if username:
        scammer_record = db.find_scammer(username)
    if not scammer_record:
        scammer_record = db.find_scammer(user_id)

    if scammer_record:
        warning_msg = (
            f"🚨🚨 **WARNING TO ALL MEMBERS** 🚨🚨\n\n"
            f"The user {user.mention_markdown()} is on our **SCAMMER BLACKLIST**!\n"
            f"📦 **Scam Deal:** {scammer_record.get('deal_type', 'General Fraud')}\n"
            f"💰 **Amount Lost:** {scammer_record.get('amount', 'N/A')}\n"
            f"📝 **Reason:** {scammer_record['reason']}\n\n"
            f"⚠️ DO NOT trade, communicate, or send money to this user!"
        )
        await update.effective_message.reply_text(warning_msg, parse_mode="Markdown")


async def private_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles text clicks from the persistent Menu Bar in private chat"""
    if is_group(update) or not update.effective_message or not update.effective_message.text:
        return

    text = update.effective_message.text.strip()
    admin_status = is_admin(update.effective_user.id)
    menu_bar = get_main_keyboard(admin_status)

    if text == "🔍 Check Scammer":
        await update.message.reply_text(
            "🔍 **Check a User or Wallet:**\n\n"
            "Send the command:\n"
            "`/check <username or wallet address or phone>`\n\n"
            "Example: `/check @suspicious_person` or `/check 12345678`",
            reply_markup=menu_bar,
            parse_mode="Markdown",
        )
    elif text == "📋 Scammer List":
        await scammers_list(update, context)
    elif text == "🚨 Report Scammer":
        keyboard = [
            [InlineKeyboardButton("🌐 Upload Proofs on Web Portal", url=f"{WEB_URL}/report")]
        ]
        await update.message.reply_text(
            "🚨 **Report a Scammer:**\n\n"
            "You can submit a quick report here:\n"
            "`/report <username> <reason>`\n\n"
            "📸 **Recommended (With Proofs):**\n"
            "Upload screenshots, transaction receipts, and video proof directly on our Web Portal!",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )
    elif text == "🌐 Web Portal":
        keyboard = [
            [InlineKeyboardButton("🌐 Open TheScammerList Website", url=f"{WEB_URL}")]
        ]
        await update.message.reply_text(
            "🌐 **TheScammerList Web Portal:**\n\n"
            "• Search verified scammers\n"
            "• View evidence screenshots & payment details\n"
            "• Submit new scam reports with proofs\n\n"
            "Click below to open the website 👇",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )
    elif text == "📖 Help & Rules":
        await help_command(update, context)
    elif text == "📥 Pending Reports":
        await pending_reports_command(update, context)
    elif text == "➕ Add Scammer":
        if admin_status:
            await update.message.reply_text(
                "➕ **Add Scammer Directly (Admin):**\n\n"
                "Send: `/add <username/id/wallet> <reason>`\n"
                "Example: `/add @badguy Stole $500 in P2P escrow`",
                reply_markup=menu_bar,
                parse_mode="Markdown",
            )
        else:
            await update.message.reply_text("⛔ This feature is restricted to administrators.", reply_markup=menu_bar)


async def post_init(application):
    """Sets the official Telegram Command Menu button (next to attachment icon)"""
    commands = [
        BotCommand("start", "🛡️ Open Main Menu"),
        BotCommand("check", "🔍 Check if user/wallet is blacklisted"),
        BotCommand("scammers", "📋 View recent scammer blacklist"),
        BotCommand("report", "🚨 Report a scammer"),
        BotCommand("help", "📖 View complete guide & rules"),
    ]
    try:
        await application.bot.set_my_commands(commands)
    except Exception as e:
        logger.warning(f"Could not set Telegram bot commands menu: {e}")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log the error and send a friendly message to the user if possible"""
    logger.error("Exception while handling an update:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "⚠️ An error occurred while processing your request. Please try again or use our Web Portal."
            )
        except Exception:
            pass


def main():
    if not TOKEN or TOKEN == "your_telegram_bot_token_here":
        print("ERROR: BOT_TOKEN is not set in .env! Please set it before running.")
        return

    db.init_db()

    app = (
        ApplicationBuilder()
        .token(TOKEN)
        .post_init(post_init)
        .read_timeout(30)
        .write_timeout(30)
        .connect_timeout(30)
        .pool_timeout(30)
        .build()
    )

    # Global error handler
    app.add_error_handler(error_handler)

    # User commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("check", check_command))
    app.add_handler(CommandHandler(["scammers", "list"], scammers_list))
    app.add_handler(CommandHandler("report", report_command))

    # Admin commands
    app.add_handler(CommandHandler("add", add_command))
    app.add_handler(CommandHandler("remove", remove_command))
    app.add_handler(CommandHandler("pending", pending_reports_command))

    # Inline button callbacks
    app.add_handler(CallbackQueryHandler(button_callback))

    # Private chat Menu Bar button handler
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, private_text_handler))

    # Group message listener
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, group_monitor), group=1)

    print("🤖 TheScammerListBot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
