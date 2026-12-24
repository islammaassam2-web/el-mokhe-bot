
import os
import sqlite3

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL = "@ElMokheDZ"
DB_FILE = "elmokhe.db"


def db():
    return sqlite3.connect(DB_FILE)


def setup_database():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                status TEXT DEFAULT 'pending'
            )
        """)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🧠 مرحباً بك في نظام إدارة El Mokhe!\n\n"
        "أرسل لي منشوراً أو صورة لإضافتها إلى قائمة المراجعة.\n\n"
        "/queue - عرض المنشورات المنتظرة\n"
        "/help - المساعدة"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📌 طريقة الاستخدام:\n\n"
        "1. أرسل نصاً أو صورة إلى البوت.\n"
        "2. سيضيفها إلى قائمة الانتظار.\n"
        "3. راجع المنشور واضغط موافقة أو رفض.\n\n"
        "/queue - المنشورات المنتظرة"
    )


async def receive_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not user or user.id != ADMIN_ID:
        await update.message.reply_text("⛔ هذا النظام خاص بالمدير.")
        return

    with db() as conn:
        cursor = conn.execute(
            "INSERT INTO posts (chat_id, message_id) VALUES (?, ?)",
            (update.effective_chat.id, update.message.message_id)
        )
        post_id = cursor.lastrowid

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ موافقة ونشر",
                callback_data=f"approve:{post_id}"
            ),
            InlineKeyboardButton(
                "❌ رفض",
                callback_data=f"reject:{post_id}"
            )
        ]
    ])

    await update.message.reply_text(
        f"📥 تم استلام المنشور رقم #{post_id}.\n"
        "راجعه واختر الإجراء المناسب:",
        reply_markup=keyboard
    )


async def queue_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    with db() as conn:
        rows = conn.execute(
            "SELECT id FROM posts WHERE status='pending' ORDER BY id"
        ).fetchall()

    if not rows:
        await update.message.reply_text("📭 لا توجد منشورات تنتظر المراجعة.")
        return

    numbers = "\n".join(f"• #{row[0]}" for row in rows)

    await update.message.reply_text(
        f"📋 المنشورات المنتظرة:\n\n{numbers}\n\n"
        "افتح رسائل الاستلام السابقة للموافقة أو الرفض."
    )


async def review_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.from_user.id != ADMIN_ID:
        await query.answer("غير مسموح لك بهذا الإجراء.", show_alert=True)
        return

    action, post_id = query.data.split(":")
    post_id = int(post_id)

    with db() as conn:
        row = conn.execute(
            "SELECT chat_id, message_id, status FROM posts WHERE id=?",
            (post_id,)
        ).fetchone()

    if not row or row[2] != "pending":
        await query.edit_message_text("هذا المنشور تمت معالجته سابقاً.")
        return

    if action == "approve":
        try:
            await context.bot.copy_message(
                chat_id=CHANNEL,
                from_chat_id=row[0],
                message_id=row[1]
            )

            with db() as conn:
                conn.execute(
                    "UPDATE posts SET status='published' WHERE id=?",
                    (post_id,)
                )

            await query.edit_message_text(
                f"✅ تمت الموافقة ونشر المنشور #{post_id} في القناة."
            )

        except Exception as error:
            await query.edit_message_text(
                f"⚠️ تعذر النشر. تحقق من صلاحيات البوت في القناة.\n"
                f"الخطأ: {error}"
            )

    elif action == "reject":
        with db() as conn:
            conn.execute(
                "UPDATE posts SET status='rejected' WHERE id=?",
                (post_id,)
            )

        await query.edit_message_text(
            f"❌ تم رفض المنشور #{post_id}."
        )


def main():
    if not BOT_TOKEN or not ADMIN_ID:
        raise ValueError("BOT_TOKEN or ADMIN_ID is missing")

    setup_database()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("queue", queue_command))

    app.add_handler(CallbackQueryHandler(review_post))
    app.add_handler(
        MessageHandler(
            filters.ALL & ~filters.COMMAND,
            receive_post
        )
    )

    print("El Mokhe Review System is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
