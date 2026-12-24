
import os
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes
)

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL = "@ElMokheDZ"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🧠 مرحباً بك في El Mokhe!\n\n"
        "قناتنا تقدم محتوى تقنياً وفرصاً وأدوات مفيدة.\n\n"
        "تابع قناتنا:\n"
        "https://t.me/ElMokheDZ"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "أوامر البوت:\n"
        "/start - بدء البوت\n"
        "/help - المساعدة\n"
        "/publish نص المنشور - نشر منشور في القناة"
    )


async def publish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ هذا الأمر مخصص للمدير فقط.")
        return

    message = " ".join(context.args)

    if not message:
        await update.message.reply_text(
            "اكتب المنشور بعد الأمر /publish"
        )
        return

    try:
        await context.bot.send_message(
            chat_id=CHANNEL,
            text=message
        )
        await update.message.reply_text("✅ تم نشر المنشور بنجاح!")
    except Exception as e:
        await update.message.reply_text(f"حدث خطأ: {e}")


def main():
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN is missing")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("publish", publish))

    print("El Mokhe Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()

