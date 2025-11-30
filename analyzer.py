import google.generativeai as genai
import config

# تنظیم Gemini
if config.GEMINI_API_KEY != "YOUR_GEMINI_API_KEY_HERE":
    genai.configure(api_key=config.GEMINI_API_KEY)


async def analyze_feedbacks(period: dict, feedbacks: list, stats: dict) -> str:
    """تحلیل فیدبک‌ها با Gemini"""

    # ساخت گزارش آماری اولیه
    report = f"""📊 گزارش فیدبک - دوره {period['name']}

👥 تعداد پاسخ‌دهندگان: {stats.get('total_feedbacks', 0)} نفر
📈 میانگین کلی: {stats.get('avg_total', 0):.1f} از ۱۰

امتیاز هر سوال:
• راحت‌تر کردن کار: {stats.get('avg_q1', 0):.1f} ⭐
• مرجع درست: {stats.get('avg_q2', 0):.1f} ⭐
• پاسخ‌های درست: {stats.get('avg_q3', 0):.1f} ⭐
• راحتی ارتباط: {stats.get('avg_q4', 0):.1f} ⭐
• قابل تکیه: {stats.get('avg_q5', 0):.1f} ⭐
• دانش تخصصی: {stats.get('avg_q6', 0):.1f} ⭐

"""

    # جمع‌آوری نظرات آزاد
    free_texts = []
    for f in feedbacks:
        if f.get("free_text"):
            team = f.get("team", "نامشخص")
            free_texts.append(f"- {team}: {f['free_text']}")

    # تحلیل با Gemini اگر API Key موجود است
    if config.GEMINI_API_KEY != "YOUR_GEMINI_API_KEY_HERE" and free_texts:
        try:
            model = genai.GenerativeModel("gemini-1.5-flash")

            prompt = f"""
شما یک تحلیلگر فیدبک حرفه‌ای هستید. این فیدبک‌ها درباره عملکرد یک Product Owner (مدیر محصول) از همکارانش جمع‌آوری شده.

آمار امتیازها (از ۱۰):
- راحت‌تر کردن کار: {stats.get('avg_q1', 0):.1f}
- مرجع درست بودن: {stats.get('avg_q2', 0):.1f}
- درستی پاسخ‌ها: {stats.get('avg_q3', 0):.1f}
- راحتی ارتباط: {stats.get('avg_q4', 0):.1f}
- قابل اتکا بودن: {stats.get('avg_q5', 0):.1f}
- دانش تخصصی: {stats.get('avg_q6', 0):.1f}

نظرات آزاد همکاران:
{chr(10).join(free_texts)}

لطفاً یک تحلیل کوتاه و کاربردی ارائه دهید شامل:
1. نقاط قوت (۲-۳ مورد)
2. نقاط بهبود (۲-۳ مورد)
3. یک توصیه عملی برای بهبود

پاسخ به فارسی و خلاصه باشد.
"""

            response = model.generate_content(prompt)
            ai_analysis = response.text

            report += f"""
🤖 تحلیل هوش مصنوعی:

{ai_analysis}
"""
        except Exception as e:
            report += f"""
⚠️ خطا در تحلیل AI: {str(e)}

نظرات آزاد:
{chr(10).join(free_texts)}
"""
    else:
        if free_texts:
            report += f"""
📝 نظرات آزاد:
{chr(10).join(free_texts)}
"""
        else:
            report += "\n📝 نظر آزادی ثبت نشده."

    return report


def compare_periods(periods_stats: list) -> str:
    """مقایسه دوره‌ها و تولید گزارش پیشرفت"""

    if not periods_stats:
        return "هیچ دوره‌ای ثبت نشده."

    report = "📈 روند پیشرفت شما:\n\n"

    # فیلتر دوره‌هایی که فیدبک دارند
    valid_periods = [p for p in periods_stats if p.get("avg_total") is not None]

    if not valid_periods:
        return "هنوز فیدبکی ثبت نشده."

    max_avg = max(p.get("avg_total", 0) or 0 for p in valid_periods)
    if max_avg == 0:
        max_avg = 10

    for i, period in enumerate(valid_periods):
        avg = period.get("avg_total") or 0
        name = period.get("name", "نامشخص")
        count = period.get("total_feedbacks", 0)

        # ساخت نمودار بار
        bar_length = int((avg / 10) * 10)
        bar = "█" * bar_length + "░" * (10 - bar_length)

        report += f"دوره {i + 1} ({name}): {avg:.1f} {bar} ({count} نفر)\n"

    # محاسبه تغییرات
    if len(valid_periods) >= 2:
        first = valid_periods[0].get("avg_total") or 0
        last = valid_periods[-1].get("avg_total") or 0

        if first > 0:
            change = last - first
            percent = (change / first) * 100

            if change > 0:
                report += f"\n✅ بهبود کلی: +{change:.1f} امتیاز (+{percent:.1f}٪)"
            elif change < 0:
                report += f"\n⚠️ کاهش: {change:.1f} امتیاز ({percent:.1f}٪)"
            else:
                report += f"\n➖ بدون تغییر"

    return report


def generate_detailed_report(period: dict, feedbacks: list, stats: dict) -> str:
    """تولید گزارش جزئی برای ذخیره"""

    report = {
        "period": period,
        "stats": stats,
        "feedbacks_count": len(feedbacks),
        "anonymous_count": sum(1 for f in feedbacks if f.get("is_anonymous")),
        "by_team": {},
    }

    # تفکیک بر اساس تیم
    for f in feedbacks:
        team = f.get("team", "نامشخص")
        if team not in report["by_team"]:
            report["by_team"][team] = {"count": 0, "avg": 0, "scores": []}

        avg = (f["q1_score"] + f["q2_score"] + f["q3_score"] +
               f["q4_score"] + f["q5_score"] + f["q6_score"]) / 6
        report["by_team"][team]["count"] += 1
        report["by_team"][team]["scores"].append(avg)

    # محاسبه میانگین هر تیم
    for team in report["by_team"]:
        scores = report["by_team"][team]["scores"]
        if scores:
            report["by_team"][team]["avg"] = sum(scores) / len(scores)

    return report
