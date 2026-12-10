
import os
import sqlite3
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

TOKEN = os.getenv("BOT_TOKEN")
DB_NAME = "mk1_matches.db"


def connect():
    return sqlite3.connect(DB_NAME)


def setup_database():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS matches (
                match_id TEXT PRIMARY KEY,
                level TEXT,
                fighter1 TEXT,
                fighter2 TEXT,
                atv REAL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS rounds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id TEXT,
                round_no INTEGER,
                seconds REAL,
                category TEXT,
                FOREIGN KEY(match_id) REFERENCES matches(match_id)
            )
        """)


def get_category(seconds):
    if seconds < 30.5:
        return "TMM"
    elif seconds < 36.5:
        return "TM"
    elif seconds < 42.5:
        return "TL"
    return "TLL"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ربات ثبت و تحلیل زمان راندهای MK1 فعال است.\n\n"
        "دستورها:\n"
        "/addmatch - ثبت مسابقه\n"
        "/result - ثبت زمان راندها\n"
        "/match - مشاهده مسابقه\n"
        "/stats - آمار کلی\n"
        "/help - راهنما"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ثبت مسابقه:\n"
        "/addmatch N111|L4|LiuKang|Alien|36.5\n\n"
        "ثبت زمان راندها:\n"
        "/result N111|35,29,18,42\n\n"
        "مشاهده مسابقه:\n"
        "/match N111\n\n"
        "آمار کلی:\n"
        "/stats\n\n"
        "زمان‌ها باید بر حسب ثانیه باشند."
    )


async def addmatch(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        parts = " ".join(context.args).split("|")
        if len(parts) != 5:
            raise ValueError

        match_id, level, fighter1, fighter2, atv = [
            x.strip() for x in parts
        ]

        atv = float(atv)

        with connect() as db:
            db.execute(
                """INSERT INTO matches
                (match_id, level, fighter1, fighter2, atv)
                VALUES (?, ?, ?, ?, ?)""",
                (match_id, level, fighter1, fighter2, atv)
            )

        await update.message.reply_text(
            f"مسابقه {match_id} با موفقیت ثبت شد."
        )

    except sqlite3.IntegrityError:
        await update.message.reply_text(
            "این شناسه قبلاً ثبت شده است."
        )
    except (ValueError, TypeError):
        await update.message.reply_text(
            "فرمت اشتباه است.\n"
            "نمونه:\n"
            "/addmatch N111|L4|LiuKang|Alien|36.5"
        )


async def addresult(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        parts = " ".join(context.args).split("|")
        if len(parts) != 2:
            raise ValueError

        match_id = parts[0].strip()
        times = [float(x.strip()) for x in parts[1].split(",")]

        if not times or any(x <= 0 for x in times):
            raise ValueError

        with connect() as db:
            match = db.execute(
                "SELECT match_id FROM matches WHERE match_id = ?",
                (match_id,)
            ).fetchone()

            if not match:
                await update.message.reply_text(
                    "این مسابقه ثبت نشده است."
                )
                return

            db.execute(
                "DELETE FROM rounds WHERE match_id = ?",
                (match_id,)
            )

            for number, seconds in enumerate(times, start=1):
                db.execute(
                    """INSERT INTO rounds
                    (match_id, round_no, seconds, category)
                    VALUES (?, ?, ?, ?)""",
                    (match_id, number, seconds, get_category(seconds))
                )

        await update.message.reply_text(
            f"زمان {len(times)} راند مسابقه {match_id} ذخیره شد."
        )

    except (ValueError, TypeError):
        await update.message.reply_text(
            "فرمت اشتباه است.\n"
            "نمونه:\n"
            "/result N111|35,29,18,42"
        )


async def showmatch(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("شناسه مسابقه را وارد کن.")
        return

    match_id = context.args[0]

    with connect() as db:
        match = db.execute(
            "SELECT * FROM matches WHERE match_id = ?",
            (match_id,)
        ).fetchone()

        rounds = db.execute(
            """SELECT round_no, seconds, category
            FROM rounds WHERE match_id = ?
            ORDER BY round_no""",
            (match_id,)
        ).fetchall()

    if not match:
        await update.message.reply_text("مسابقه پیدا نشد.")
        return

    message = (
        f"مسابقه: {match[0]}\n"
        f"سطح: {match[1]}\n"
        f"بازیکنان: {match[2]} - {match[3]}\n"
        f"ATV: {match[4]}\n\n"
        "زمان راندها:\n"
    )

    if rounds:
        for number, seconds, category in rounds:
            message += f"راند {number}: {seconds} ثانیه ({category})\n"
    else:
        message += "هنوز زمانی ثبت نشده است."

    await update.message.reply_text(message)


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with connect() as db:
        total_matches = db.execute(
            "SELECT COUNT(*) FROM matches"
        ).fetchone()[0]

        total_rounds = db.execute(
            "SELECT COUNT(*) FROM rounds"
        ).fetchone()[0]

        categories = db.execute(
            """SELECT category, COUNT(*)
            FROM rounds GROUP BY category"""
        ).fetchall()

    message = (
        f"تعداد مسابقه‌ها: {total_matches}\n"
        f"تعداد راندهای ثبت‌شده: {total_rounds}\n\n"
        "تعداد راند در هر دسته:\n"
    )

    counts = dict(categories)
    for category in ["TMM", "TM", "TL", "TLL"]:
        message += f"{category}: {counts.get(category, 0)}\n"

    await update.message.reply_text(message)


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN تنظیم نشده است.")

    setup_database()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("addmatch", addmatch))
    app.add_handler(CommandHandler("result", addresult))
    app.add_handler(CommandHandler("match", showmatch))
    app.add_handler(CommandHandler("stats", stats))

    app.run_polling()


if __name__ == "__main__":
    main()
