import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    filters,
    ContextTypes,
)

import config
import database as db
from analyzer import analyze_feedbacks, compare_periods

# تنظیم لاگ
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# حالت‌های مکالمه
(
    WAITING_ANONYMOUS,
    WAITING_TEAM,
    WAITING_SCORE,
    WAITING_FREE_TEXT,
) = range(4)


def is_admin(user_id: int) -> bool:
    """بررسی ادمین بودن"""
    return user_id == config.ADMIN_CHAT_ID


# ==================== دستورات ادمین ====================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """شروع بات"""
    user_id = update.effective_user.id
    username = update.effective_user.username

    if is_admin(user_id):
        await update.message.reply_text(config.MESSAGES["welcome_admin"])
        return ConversationHandler.END

    # بررسی اینکه کاربر در لیست مخاطبین هست
    contact = db.get_contact_by_username(f"@{username}") if username else None

    if not contact:
        await update.message.reply_text(
            "متأسفانه شما در لیست مخاطبین نیستید. ❌"
        )
        return ConversationHandler.END

    # آپدیت telegram_id اگر نداره
    if not contact.get("telegram_id"):
        db.update_contact_telegram_id(f"@{username}", user_id)

    # بررسی دوره فعال
    period = db.get_active_period()
    if not period:
        await update.message.reply_text(
            "در حال حاضر دوره فیدبکی فعال نیست. ❌"
        )
        return ConversationHandler.END

    # بررسی اینکه قبلاً فیدبک داده
    if db.has_submitted_feedback(period["id"], user_id):
        await update.message.reply_text(
            "شما قبلاً در این دوره فیدبک داده‌اید. ممنون! 🙏"
        )
        return ConversationHandler.END

    # ذخیره اطلاعات در context
    context.user_data["contact"] = contact
    context.user_data["period_id"] = period["id"]
    context.user_data["scores"] = []

    # نمایش پیام خوش‌آمدگویی و سوال ناشناس
    keyboard = [
        [
            InlineKeyboardButton("✅ بله، ناشناس", callback_data="anon_yes"),
            InlineKeyboardButton("👤 با نام من", callback_data="anon_no"),
        ]
    ]
    await update.message.reply_text(
        config.MESSAGES["welcome_user"] + "\n\n" + config.MESSAGES["anonymous_question"],
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return WAITING_ANONYMOUS


async def add_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """افزودن مخاطب: /add @username نام نقش"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("فقط ادمین می‌تواند این دستور را اجرا کند. ❌")
        return

    args = context.args
    if len(args) < 3:
        await update.message.reply_text(
            "فرمت صحیح: /add @username نام نقش\n"
            "مثال: /add @ali_dev علی احمدی تک‌لید"
        )
        return

    username = args[0]
    name = args[1]
    role = " ".join(args[2:])

    if not username.startswith("@"):
        await update.message.reply_text("username باید با @ شروع شود.")
        return

    if db.add_contact_by_username(username, name, role):
        await update.message.reply_text(f"✅ مخاطب {name} ({username}) با نقش {role} اضافه شد.")
    else:
        await update.message.reply_text(f"❌ این username قبلاً ثبت شده است.")


async def list_contacts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """نمایش لیست مخاطبین"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("فقط ادمین می‌تواند این دستور را اجرا کند. ❌")
        return

    contacts = db.get_all_contacts()
    if not contacts:
        await update.message.reply_text("هیچ مخاطبی ثبت نشده است.")
        return

    text = "📋 لیست مخاطبین:\n\n"
    for i, c in enumerate(contacts, 1):
        status = "✅" if c.get("telegram_id") else "⏳"
        text += f"{i}. {status} {c['name']} ({c['username']}) - {c['role']}\n"

    text += "\n✅ = شروع کرده، ⏳ = هنوز شروع نکرده"
    await update.message.reply_text(text)


async def remove_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """حذف مخاطب: /remove @username"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("فقط ادمین می‌تواند این دستور را اجرا کند. ❌")
        return

    args = context.args
    if len(args) < 1:
        await update.message.reply_text("فرمت صحیح: /remove @username")
        return

    username = args[0]
    if db.remove_contact(username):
        await update.message.reply_text(f"✅ مخاطب {username} حذف شد.")
    else:
        await update.message.reply_text(f"❌ مخاطب {username} یافت نشد.")


async def send_feedback_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ارسال درخواست فیدبک به همه مخاطبین"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("فقط ادمین می‌تواند این دستور را اجرا کند. ❌")
        return

    # ایجاد دوره جدید
    period_id = db.create_period()
    period = db.get_active_period()

    contacts = db.get_all_contacts()
    if not contacts:
        await update.message.reply_text("هیچ مخاطبی ثبت نشده است.")
        return

    sent = 0
    failed = 0

    for contact in contacts:
        if contact.get("telegram_id"):
            try:
                await context.bot.send_message(
                    chat_id=contact["telegram_id"],
                    text=config.MESSAGES["feedback_request"]
                )
                sent += 1
            except Exception as e:
                logger.error(f"Error sending to {contact['username']}: {e}")
                failed += 1
        else:
            failed += 1

    # ساخت لینک دعوت برای کسانی که هنوز استارت نکردن
    bot_info = await context.bot.get_me()
    invite_link = f"https://t.me/{bot_info.username}?start=feedback"

    await update.message.reply_text(
        f"📤 دوره جدید فیدبک ({period['name']}) شروع شد!\n\n"
        f"✅ ارسال شده: {sent}\n"
        f"⏳ منتظر استارت: {failed}\n\n"
        f"🔗 لینک دعوت برای همکارانی که هنوز بات رو استارت نکردن:\n"
        f"{invite_link}\n\n"
        f"این لینک رو برای همکارانتون بفرستید تا بتونن فیدبک بدن."
    )


async def get_invite_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دریافت لینک دعوت"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("فقط ادمین می‌تواند این دستور را اجرا کند. ❌")
        return

    bot_info = await context.bot.get_me()
    invite_link = f"https://t.me/{bot_info.username}?start=feedback"

    await update.message.reply_text(
        f"🔗 لینک دعوت فیدبک:\n\n"
        f"{invite_link}\n\n"
        f"این لینک رو برای همکارانتون بفرستید.\n"
        f"وقتی روی لینک کلیک کنن، خودکار وارد فرآیند فیدبک میشن."
    )


async def view_feedbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مشاهده فیدبک‌های دریافتی"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("فقط ادمین می‌تواند این دستور را اجرا کند. ❌")
        return

    period = db.get_active_period()
    if not period:
        await update.message.reply_text("دوره فعالی وجود ندارد.")
        return

    feedbacks = db.get_feedbacks_by_period(period["id"])
    if not feedbacks:
        await update.message.reply_text("هنوز فیدبکی دریافت نشده.")
        return

    text = f"📊 فیدبک‌های دوره {period['name']}:\n\n"

    for i, f in enumerate(feedbacks, 1):
        if f["is_anonymous"]:
            sender = f"ناشناس ({f['team']})"
        else:
            sender = f"{f['name']} ({f['role']})"

        avg = (f["q1_score"] + f["q2_score"] + f["q3_score"] +
               f["q4_score"] + f["q5_score"] + f["q6_score"]) / 6

        text += f"{i}. {sender}\n"
        text += f"   میانگین: {avg:.1f}/10\n"
        text += f"   نظر: {f['free_text'][:50]}...\n\n"

    await update.message.reply_text(text)


async def analyze_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """تحلیل AI از فیدبک‌ها"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("فقط ادمین می‌تواند این دستور را اجرا کند. ❌")
        return

    await update.message.reply_text("⏳ در حال تحلیل فیدبک‌ها...")

    period = db.get_active_period()
    if not period:
        await update.message.reply_text("دوره فعالی وجود ندارد.")
        return

    feedbacks = db.get_feedbacks_by_period(period["id"])
    if not feedbacks:
        await update.message.reply_text("هنوز فیدبکی دریافت نشده.")
        return

    stats = db.get_period_stats(period["id"])
    report = await analyze_feedbacks(period, feedbacks, stats)

    # ارسال گزارش (اگر طولانی باشد، تقسیم می‌کنیم)
    if len(report) > 4000:
        for i in range(0, len(report), 4000):
            await update.message.reply_text(report[i:i+4000])
    else:
        await update.message.reply_text(report)


async def compare_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مقایسه دوره‌ها"""
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("فقط ادمین می‌تواند این دستور را اجرا کند. ❌")
        return

    periods_stats = db.get_all_periods_stats()
    if len(periods_stats) < 1:
        await update.message.reply_text("هنوز دوره‌ای ثبت نشده.")
        return

    report = compare_periods(periods_stats)
    await update.message.reply_text(report)


# ==================== فلوی فیدبک کاربر ====================

async def handle_anonymous_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """پردازش انتخاب ناشناس/با نام"""
    query = update.callback_query
    await query.answer()

    choice = query.data
    context.user_data["is_anonymous"] = (choice == "anon_yes")

    if choice == "anon_yes":
        # نمایش دکمه‌های انتخاب تیم
        keyboard = []
        row = []
        for team_id, team_name in config.TEAMS:
            row.append(InlineKeyboardButton(team_name, callback_data=f"team_{team_id}"))
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)

        await query.edit_message_text(
            config.MESSAGES["select_team"],
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return WAITING_TEAM
    else:
        # با نام - مستقیم به سوالات
        contact = context.user_data["contact"]
        context.user_data["team"] = contact.get("role", "نامشخص")
        return await show_next_question(query, context)


async def handle_team_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """پردازش انتخاب تیم"""
    query = update.callback_query
    await query.answer()

    team_id = query.data.replace("team_", "")

    # پیدا کردن نام فارسی تیم
    team_name = team_id
    for tid, tname in config.TEAMS:
        if tid == team_id:
            team_name = tname.split(" ", 1)[1] if " " in tname else tname
            break

    context.user_data["team"] = team_name
    return await show_next_question(query, context)


async def show_next_question(query_or_update, context: ContextTypes.DEFAULT_TYPE):
    """نمایش سوال بعدی"""
    scores = context.user_data.get("scores", [])
    question_index = len(scores)

    if question_index < len(config.QUESTIONS):
        # نمایش سوال امتیازی
        question = config.QUESTIONS[question_index]

        # دکمه‌های ۱ تا ۱۰
        keyboard = []
        row = []
        for i in range(1, 11):
            row.append(InlineKeyboardButton(str(i), callback_data=f"score_{i}"))
            if len(row) == 5:
                keyboard.append(row)
                row = []

        text = f"❓ سوال {question_index + 1} از {len(config.QUESTIONS)}:\n\n{question}\n\n{config.MESSAGES['rate_instruction']}"

        if hasattr(query_or_update, 'edit_message_text'):
            await query_or_update.edit_message_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            await query_or_update.message.reply_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        return WAITING_SCORE
    else:
        # همه سوالات امتیازی تمام شد، سوال آزاد
        if hasattr(query_or_update, 'edit_message_text'):
            await query_or_update.edit_message_text(
                f"❓ سوال آخر:\n\n{config.FREE_QUESTION}\n\n{config.MESSAGES['free_question_instruction']}"
            )
        else:
            await query_or_update.message.reply_text(
                f"❓ سوال آخر:\n\n{config.FREE_QUESTION}\n\n{config.MESSAGES['free_question_instruction']}"
            )
        return WAITING_FREE_TEXT


async def handle_score(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """پردازش امتیاز"""
    query = update.callback_query
    await query.answer()

    score = int(query.data.replace("score_", ""))
    context.user_data["scores"].append(score)

    return await show_next_question(query, context)


async def handle_free_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """پردازش متن آزاد و ذخیره فیدبک"""
    free_text = update.message.text

    # ذخیره فیدبک
    period_id = context.user_data["period_id"]
    contact = context.user_data["contact"]
    is_anonymous = context.user_data["is_anonymous"]
    team = context.user_data["team"]
    scores = context.user_data["scores"]

    db.save_feedback(
        period_id=period_id,
        contact_id=contact["id"] if not is_anonymous else None,
        is_anonymous=is_anonymous,
        team=team,
        scores=scores,
        free_text=free_text
    )

    await update.message.reply_text(config.MESSAGES["thank_you"])

    # اطلاع به ادمین
    try:
        sender = f"ناشناس ({team})" if is_anonymous else f"{contact['name']}"
        avg = sum(scores) / len(scores)
        await context.bot.send_message(
            chat_id=config.ADMIN_CHAT_ID,
            text=f"🔔 فیدبک جدید!\n\nاز: {sender}\nمیانگین: {avg:.1f}/10"
        )
    except Exception as e:
        logger.error(f"Error notifying admin: {e}")

    # پاک کردن داده‌های کاربر
    context.user_data.clear()
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """لغو مکالمه"""
    context.user_data.clear()
    await update.message.reply_text("عملیات لغو شد.")
    return ConversationHandler.END


def main():
    """راه‌اندازی بات"""
    if config.TELEGRAM_BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("❌ لطفاً ابتدا config.py را تنظیم کنید!")
        print("   - TELEGRAM_BOT_TOKEN را از @BotFather بگیرید")
        print("   - ADMIN_CHAT_ID را از @userinfobot بگیرید")
        print("   - GEMINI_API_KEY را از Google AI Studio بگیرید")
        return

    # ساخت اپلیکیشن
    application = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    # هندلر مکالمه فیدبک
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            WAITING_ANONYMOUS: [
                CallbackQueryHandler(handle_anonymous_choice, pattern="^anon_")
            ],
            WAITING_TEAM: [
                CallbackQueryHandler(handle_team_choice, pattern="^team_")
            ],
            WAITING_SCORE: [
                CallbackQueryHandler(handle_score, pattern="^score_")
            ],
            WAITING_FREE_TEXT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_free_text)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # اضافه کردن هندلرها
    application.add_handler(conv_handler)
    application.add_handler(CommandHandler("add", add_contact))
    application.add_handler(CommandHandler("list", list_contacts))
    application.add_handler(CommandHandler("remove", remove_contact))
    application.add_handler(CommandHandler("send_request", send_feedback_request))
    application.add_handler(CommandHandler("link", get_invite_link))
    application.add_handler(CommandHandler("feedbacks", view_feedbacks))
    application.add_handler(CommandHandler("analyze", analyze_command))
    application.add_handler(CommandHandler("compare", compare_command))

    # شروع بات
    print("🤖 بات شروع شد...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
