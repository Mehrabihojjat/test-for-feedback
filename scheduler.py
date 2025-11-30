"""
زمان‌بندی خودکار ارسال درخواست فیدبک

این فایل برای اجرای مستقل زمان‌بندی است.
می‌توانید آن را به bot.py اضافه کنید یا جداگانه اجرا کنید.
"""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime
import asyncio
import logging

from telegram import Bot

import config
import database as db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def send_scheduled_feedback_request():
    """ارسال خودکار درخواست فیدبک"""
    logger.info("شروع ارسال خودکار درخواست فیدبک...")

    bot = Bot(token=config.TELEGRAM_BOT_TOKEN)

    # ایجاد دوره جدید
    period_id = db.create_period()
    period = db.get_active_period()

    contacts = db.get_all_contacts()
    if not contacts:
        logger.warning("هیچ مخاطبی ثبت نشده.")
        return

    sent = 0
    failed = 0

    for contact in contacts:
        if contact.get("telegram_id"):
            try:
                await bot.send_message(
                    chat_id=contact["telegram_id"],
                    text=config.MESSAGES["feedback_request"]
                )
                sent += 1
                logger.info(f"ارسال به {contact['username']} - موفق")
            except Exception as e:
                logger.error(f"خطا در ارسال به {contact['username']}: {e}")
                failed += 1
        else:
            failed += 1

    # اطلاع به ادمین
    try:
        await bot.send_message(
            chat_id=config.ADMIN_CHAT_ID,
            text=f"🔔 ارسال خودکار دوره‌ای فیدبک!\n\n"
                 f"📅 دوره: {period['name']}\n"
                 f"✅ ارسال شده: {sent}\n"
                 f"❌ ارسال نشده: {failed}"
        )
    except Exception as e:
        logger.error(f"خطا در اطلاع به ادمین: {e}")

    logger.info(f"ارسال خودکار تمام شد. موفق: {sent}, ناموفق: {failed}")


def setup_scheduler(application=None):
    """تنظیم زمان‌بندی"""
    scheduler = AsyncIOScheduler()

    # تنظیم برای هر X ماه
    # برای تست می‌توانید به days یا hours تغییر دهید
    months = config.FEEDBACK_INTERVAL_MONTHS

    # APScheduler از ماه پشتیبانی مستقیم نمی‌کند
    # بنابراین به روز تبدیل می‌کنیم (تقریبی)
    days = months * 30

    scheduler.add_job(
        send_scheduled_feedback_request,
        trigger=IntervalTrigger(days=days),
        id="feedback_request",
        name="ارسال درخواست فیدبک",
        replace_existing=True,
    )

    return scheduler


async def main():
    """اجرای مستقل scheduler"""
    if config.TELEGRAM_BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("❌ لطفاً ابتدا config.py را تنظیم کنید!")
        return

    scheduler = setup_scheduler()
    scheduler.start()

    print(f"⏰ زمان‌بندی شروع شد.")
    print(f"   ارسال هر {config.FEEDBACK_INTERVAL_MONTHS} ماه یکبار")
    print(f"   برای توقف Ctrl+C بزنید")

    # نگه داشتن برنامه در حال اجرا
    try:
        while True:
            await asyncio.sleep(3600)  # یک ساعت صبر
    except KeyboardInterrupt:
        scheduler.shutdown()
        print("\n⏹️ زمان‌بندی متوقف شد.")


if __name__ == "__main__":
    asyncio.run(main())
