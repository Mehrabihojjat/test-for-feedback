import sqlite3
from datetime import datetime
from typing import Optional
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "feedback.db")


def get_connection():
    """ایجاد اتصال به دیتابیس"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    """ایجاد جداول دیتابیس"""
    conn = get_connection()
    cursor = conn.cursor()

    # جدول مخاطبین
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE,
            username TEXT,
            name TEXT,
            role TEXT,
            team TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # جدول دوره‌های فیدبک
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS periods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            start_date TIMESTAMP,
            end_date TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # جدول فیدبک‌ها
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS feedbacks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            period_id INTEGER,
            contact_id INTEGER,
            is_anonymous INTEGER DEFAULT 0,
            team TEXT,
            q1_score INTEGER,
            q2_score INTEGER,
            q3_score INTEGER,
            q4_score INTEGER,
            q5_score INTEGER,
            q6_score INTEGER,
            free_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (period_id) REFERENCES periods(id),
            FOREIGN KEY (contact_id) REFERENCES contacts(id)
        )
    """)

    conn.commit()
    conn.close()


# ==================== مدیریت مخاطبین ====================

def add_contact(telegram_id: int, username: str, name: str, role: str, team: str = None) -> bool:
    """افزودن مخاطب جدید"""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO contacts (telegram_id, username, name, role, team)
            VALUES (?, ?, ?, ?, ?)
        """, (telegram_id, username, name, role, team))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def add_contact_by_username(username: str, name: str, role: str) -> bool:
    """افزودن مخاطب با username (بدون telegram_id)"""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO contacts (username, name, role)
            VALUES (?, ?, ?)
        """, (username, name, role))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def update_contact_telegram_id(username: str, telegram_id: int) -> bool:
    """آپدیت telegram_id مخاطب"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE contacts SET telegram_id = ? WHERE username = ?
    """, (telegram_id, username))
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0


def get_contact_by_username(username: str) -> Optional[dict]:
    """دریافت مخاطب با username"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM contacts WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_contact_by_telegram_id(telegram_id: int) -> Optional[dict]:
    """دریافت مخاطب با telegram_id"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM contacts WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_contacts() -> list:
    """دریافت همه مخاطبین"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM contacts ORDER BY created_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def remove_contact(username: str) -> bool:
    """حذف مخاطب"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM contacts WHERE username = ?", (username,))
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0


# ==================== مدیریت دوره‌ها ====================

def create_period(name: str = None) -> int:
    """ایجاد دوره جدید فیدبک"""
    conn = get_connection()
    cursor = conn.cursor()

    # غیرفعال کردن دوره قبلی
    cursor.execute("UPDATE periods SET is_active = 0, end_date = ? WHERE is_active = 1",
                   (datetime.now(),))

    # ایجاد دوره جدید
    if not name:
        name = datetime.now().strftime("%Y-%m")

    cursor.execute("""
        INSERT INTO periods (name, start_date, is_active)
        VALUES (?, ?, 1)
    """, (name, datetime.now()))

    period_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return period_id


def get_active_period() -> Optional[dict]:
    """دریافت دوره فعال"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM periods WHERE is_active = 1")
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_periods() -> list:
    """دریافت همه دوره‌ها"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM periods ORDER BY created_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


# ==================== مدیریت فیدبک‌ها ====================

def save_feedback(period_id: int, contact_id: Optional[int], is_anonymous: bool,
                  team: str, scores: list, free_text: str) -> int:
    """ذخیره فیدبک"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO feedbacks
        (period_id, contact_id, is_anonymous, team, q1_score, q2_score, q3_score,
         q4_score, q5_score, q6_score, free_text)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        period_id,
        contact_id if not is_anonymous else None,
        1 if is_anonymous else 0,
        team,
        scores[0], scores[1], scores[2], scores[3], scores[4], scores[5],
        free_text
    ))

    feedback_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return feedback_id


def get_feedbacks_by_period(period_id: int) -> list:
    """دریافت فیدبک‌های یک دوره"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT f.*, c.name, c.role
        FROM feedbacks f
        LEFT JOIN contacts c ON f.contact_id = c.id
        WHERE f.period_id = ?
        ORDER BY f.created_at DESC
    """, (period_id,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_all_feedbacks() -> list:
    """دریافت همه فیدبک‌ها"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT f.*, c.name, c.role, p.name as period_name
        FROM feedbacks f
        LEFT JOIN contacts c ON f.contact_id = c.id
        LEFT JOIN periods p ON f.period_id = p.id
        ORDER BY f.created_at DESC
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def has_submitted_feedback(period_id: int, telegram_id: int) -> bool:
    """بررسی آیا کاربر در این دوره فیدبک داده"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM feedbacks f
        JOIN contacts c ON f.contact_id = c.id
        WHERE f.period_id = ? AND c.telegram_id = ?
    """, (period_id, telegram_id))
    count = cursor.fetchone()[0]
    conn.close()
    return count > 0


def get_period_stats(period_id: int) -> dict:
    """آمار یک دوره"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            COUNT(*) as total_feedbacks,
            AVG(q1_score) as avg_q1,
            AVG(q2_score) as avg_q2,
            AVG(q3_score) as avg_q3,
            AVG(q4_score) as avg_q4,
            AVG(q5_score) as avg_q5,
            AVG(q6_score) as avg_q6,
            AVG((q1_score + q2_score + q3_score + q4_score + q5_score + q6_score) / 6.0) as avg_total
        FROM feedbacks
        WHERE period_id = ?
    """, (period_id,))

    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else {}


def get_all_periods_stats() -> list:
    """آمار همه دوره‌ها برای مقایسه"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            p.id,
            p.name,
            p.start_date,
            COUNT(f.id) as total_feedbacks,
            AVG((f.q1_score + f.q2_score + f.q3_score + f.q4_score + f.q5_score + f.q6_score) / 6.0) as avg_total
        FROM periods p
        LEFT JOIN feedbacks f ON p.id = f.period_id
        GROUP BY p.id
        ORDER BY p.start_date ASC
    """)

    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


# راه‌اندازی دیتابیس هنگام import
init_database()
