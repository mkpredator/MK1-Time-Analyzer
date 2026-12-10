
import os
import sqlite3
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.getenv("BOT_TOKEN")
DB_NAME = "mk1_matches.db"

CATEGORIES = ["TMM", "TM", "TL", "TLL"]


def connect():
    return sqlite3.connect(DB_NAME)


def setup_database():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS matches (
                match_id TEXT PRIMARY KEY,
                fighter1 TEXT NOT NULL,
                fighter2 TEXT NOT NULL,
                level TEXT
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS rounds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id TEXT NOT NULL,
                round_no INTEGER NOT NULL,
                seconds REAL NOT NULL,
                category TEXT NOT NULL,
                FOREIGN KEY(match_id) REFERENCES matches(match_id)
            )
        """)


def get_category(seconds):
    if seconds < 30.5:
        return "TMM"
    if seconds < 36.5:
        return "TM"
    if seconds < 42.5:
        return "TL"
    return "TLL"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ثبت‌کننده آمار زمان راندهای MK1\n\n"
        "/addmatch ID|Fighter1|Fighter2|Level\n"
        "/result ID|35,29,18,42\n"
        "/match ID\n"
        "/fighter NAME\n"
        "/stats\n"
        "/delete ID\n"
        "/help"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


async def addmatch(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        parts = " ".join(context.args).split("|")
        if len(parts) != 4:
            raise ValueError

        match_id, f1, f2, level = [x.strip() for x in parts]
        if not all([match_id, f1, f2, level]):
            raise ValueError

        with connect() as db:
            db.execute(
                "INSERT INTO matches VALUES (?, ?, ?, ?)",
                (match_id, f1, f2, level)
            )

        await update.message.reply_text(f"مسابقه {match_id} ثبت شد.")

    except sqlite3.IntegrityError:
        await update.message.reply_text("این شناسه قبلاً ثبت شده است.")
    except ValueError:
        await update.message.reply_text(
            "فرمت:\n/addmatch N111|LiuKang|Alien|L4"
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
            exists = db.execute(
                "SELECT 1 FROM matches WHERE match_id = ?",
                (match_id,)
            ).fetchone()

            if not exists:
                await update.message.reply_text("مسابقه پیدا نشد.")
                return

            db.execute("DELETE FROM rounds WHERE match_id = ?", (match_id,))

            for number, seconds in enumerate(times, 1):
                db.execute(
                    """INSERT INTO rounds
                    (match_id, round_no, seconds, category)
                    VALUES (?, ?, ?, ?)""",
                    (match_id, number, seconds, get_category(seconds))
                )

        await update.message.reply_text(
            f"زمان {len(times)} راند برای {match_id} ثبت شد."
        )

    except ValueError:
        await update.message.reply_text(
            "فرمت:\n/result N111|35,29,18,42"
        )


async def showmatch(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("شناسه مسابقه را وارد کن.")
        return

    match_id = context.args[0]

    with connect() as db:
        match = db.execute(
            "SELECT * FROM matches WHERE match_id = ?", (match_id,)
        ).fetchone()

        rounds = db.execute(
            """SELECT round_no, seconds, category FROM rounds
            WHERE match_id = ? ORDER BY round_no""",
            (match_id,)
        ).fetchall()

    if not match:
        await update.message.reply_text("مسابقه پیدا نشد.")
        return

    message = (
        f"شناسه: {match[0]}\n"
        f"مبارزها: {match[1]} - {match[2]}\n"
        f"سطح: {match[3]}\n\n"
        "زمان راندها:\n"
    )

    if rounds:
        for number, seconds, category in rounds:
            message += f"راند {number}: {seconds:g} ثانیه | {category}\n"
    else:
        message += "هنوز زمانی ثبت نشده است."

    await update.message.reply_text(message)


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with connect() as db:
        total_matches = db.execute(
            "SELECT COUNT(*) FROM matches"
        ).fetchone()[0]

        values = db.execute(
            "SELECT seconds, category FROM rounds"
        ).fetchall()

    total = len(values)
    message = (
        f"تعداد مسابقه‌ها: {total_matches}\n"
        f"تعداد راندها: {total}\n"
    )

    if total:
        average = sum(x[0] for x in values) / total
        message += f"میانگین زمان راندها: {average:.2f} ثانیه\n\n"

    message += "توزیع دسته‌ها:\n"

    for category in CATEGORIES:
        count = sum(1 for x in values if x[1] == category)
        percent = count / total * 100 if total else 0
        message += f"{category}: {count} ({percent:.1f}%)\n"

    await update.message.reply_text(message)


async def fighter_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("نام مبارز را وارد کن.")
        return

    name = " ".join(context.args).strip()

    with connect() as db:
        matches = db.execute(
            """SELECT match_id, fighter1, fighter2
            FROM matches
            WHERE LOWER(fighter1) = LOWER(?) OR LOWER(fighter2) = LOWER(?)
            ORDER BY match_id""",
            (name, name)
        ).fetchall()

    if not matches:
        await update.message.reply_text("سابقه‌ای پیدا نشد.")
        return

    message = f"مسابقات ثبت‌شده برای {name}:\n\n"

    for match_id, f1, f2 in matches:
        message += f"{match_id}: {f1} - {f2}\n"

    await update.message.reply_text(message)


async def delete_match(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("شناسه مسابقه را وارد کن.")
        return

    match_id = context.args[0]

    with connect() as db:
        db.execute("DELETE FROM rounds WHERE match_id = ?", (match_id,))
        cursor = db.execute(
            "DELETE FROM matches WHERE match_id = ?", (match_id,)
        )

    if cursor.rowcount:
        await update.message.reply_text(f"مسابقه {match_id} حذف شد.")
    else:
        await update.message.reply_text("مسابقه پیدا نشد.")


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
    app.add_handler(CommandHandler("fighter", fighter_history))
    app.add_handler(CommandHandler("delete", delete_match))

    app.run_polling()


if __name__ == "__main__":
    main()
