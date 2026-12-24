
import os
import json
import logging
import sqlite3
from datetime import datetime, timezone

import httpx
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# =====================================
# CONFIGURATION
# =====================================

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
CHANNEL = "@ElMokheDZ"
DB_NAME = "elmokhe_ai.db"

SEARCH_INTERVAL = 3 * 60 * 60
MAX_RESULTS = 5

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

if not all([BOT_TOKEN, ADMIN_ID, GEMINI_API_KEY, TAVILY_API_KEY]):
    raise RuntimeError("Missing environment variables!")


# =====================================
# SEARCH CATEGORIES
# =====================================

CATEGORIES = [
    {
        "name": "فرص الربح والهدايا",
        "query": "latest legitimate free giveaways rewards referral bonuses paid tasks airdrops opportunities"
    },
    {
        "name": "أدوات الذكاء الاصطناعي",
        "query": "new free AI tools websites applications launches free plans"
    },
    {
        "name": "التطبيقات والمواقع الجديدة",
        "query": "new useful mobile applications websites and digital services launches"
    },
    {
        "name": "أخبار التقنية والإنترنت",
        "query": "latest technology internet cybersecurity software and digital news"
    },
    {
        "name": "العروض والاشتراكات المجانية",
        "query": "legitimate free software subscriptions free trials promotions offers"
    },
    {
        "name": "Canva Pro والأدوات الرقمية",
        "query": "Canva design tools free official offers graphic design resources"
    },
    {
        "name": "العمل الحر والربح من الإنترنت",
        "query": "new freelance platforms remote work opportunities online jobs"
    }
]


# =====================================
# DATABASE
# =====================================

def db():
    return sqlite3.connect(DB_NAME)


def init_db():
    with db() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT,
                title TEXT,
                url TEXT UNIQUE,
                source_content TEXT,
                published_date TEXT,
                post_text TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                name TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        conn.execute("""
            INSERT OR IGNORE INTO settings (name, value)
            VALUES ('category_index', '0')
        """)

        conn.commit()


def next_categories():
    with db() as conn:

        row = conn.execute(
            "SELECT value FROM settings WHERE name='category_index'"
        ).fetchone()

        index = int(row[0]) if row else 0

        selected = [
            CATEGORIES[index % len(CATEGORIES)],
            CATEGORIES[(index + 1) % len(CATEGORIES)]
        ]

        new_index = (index + 2) % len(CATEGORIES)

        conn.execute(
            "UPDATE settings SET value=? WHERE name='category_index'",
            (str(new_index),)
        )

        conn.commit()

        return selected


def exists_url(url):
    with db() as conn:
        row = conn.execute(
            "SELECT id FROM candidates WHERE url=?",
            (url,)
        ).fetchone()

        return row is not None


def save_candidate(category, title, url, source, date, post):
    with db() as conn:
        try:
            cursor = conn.execute("""
                INSERT INTO candidates
                (category, title, url, source_content,
                 published_date, post_text, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
            """, (
                category,
                title,
                url,
                source,
                date,
                post,
                datetime.now(timezone.utc).isoformat()
            ))

            conn.commit()
            return cursor.lastrowid

        except sqlite3.IntegrityError:
            return None


def get_candidate(post_id):
    with db() as conn:
        return conn.execute("""
            SELECT category, title, url, source_content,
                   published_date, post_text, status
            FROM candidates WHERE id=?
        """, (post_id,)).fetchone()


def update_post(post_id, post_text):
    with db() as conn:
        conn.execute("""
            UPDATE candidates
            SET post_text=?, status='pending'
            WHERE id=?
        """, (post_text, post_id))
        conn.commit()


def update_status(post_id, status):
    with db() as conn:
        conn.execute(
            "UPDATE candidates SET status=? WHERE id=?",
            (status, post_id)
        )
        conn.commit()


def pending_candidates():
    with db() as conn:
        return conn.execute("""
            SELECT id FROM candidates
            WHERE status='pending'
            ORDER BY id DESC LIMIT 10
        """).fetchall()


# =====================================
# TAVILY SEARCH
# =====================================

async def tavily_search(query):

    url = "https://api.tavily.com/search"

    headers = {
        "Authorization": f"Bearer {TAVILY_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "query": query,
        "topic": "general",
        "search_depth": "basic",
        "max_results": MAX_RESULTS,
        "include_answer": False,
        "include_raw_content": False,
        "include_published_date": True
    }

    async with httpx.AsyncClient(timeout=45) as client:

        response = await client.post(
            url,
            headers=headers,
            json=payload
        )

        response.raise_for_status()

        return response.json().get("results", [])


# =====================================
# GEMINI AI
# =====================================

async def gemini_generate(category, title, url, source, date):

    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/"
        f"models/{GEMINI_MODEL}:generateContent"
    )

    prompt = f"""
أنت محرر محتوى تقني لقناة Telegram اسمها El Mokhe.

اكتب منشوراً عربياً احترافياً وجذاباً اعتماداً فقط
على المعلومات الموجودة في المصدر.

مجال المحتوى: {category}

عنوان المصدر: {title}
تاريخ النشر أو التحديث: {date or "غير معروف"}
رابط المصدر: {url}

معلومات المصدر:
{source[:7000]}

قواعد مهمة:

1. لا تخترع معلومات أو أسعاراً أو مكافآت.
2. لا تدّع أن العرض متاح في الجزائر إلا إذا أكد المصدر ذلك.
3. إذا لم تتأكد من توفر العرض في الجزائر، وضح ذلك.
4. لا تصف فرصة بأنها مضمونة الربح.
5. لا تخترع روابط التسجيل أو أكواد الخصم.
6. إذا كانت المعلومات غير كافية، اذكر ذلك بوضوح.
7. اكتب بالعربية البسيطة المناسبة للجمهور الجزائري.
8. اجعل المنشور مختصراً ومنظماً.
9. استخدم رموزاً تعبيرية باعتدال.
10. لا تنسخ النص الأصلي حرفياً.
11. لا تضع رابط المصدر داخل المنشور، سيضاف تلقائياً.
12. أخرج نص المنشور فقط دون مقدمات أو شرح.

اكتب المنشور الآن.
"""

    payload = {
        "contents": [{
            "parts": [{"text": prompt}]
        }],
        "generationConfig": {
            "temperature": 0.4,
            "maxOutputTokens": 900
        }
    }

    async with httpx.AsyncClient(timeout=90) as client:

        response = await client.post(
            endpoint,
            params={"key": GEMINI_API_KEY},
            json=payload
        )

        response.raise_for_status()

        data = response.json()

        return (
            data["candidates"][0]["content"]["parts"][0]["text"]
            .strip()
        )


# =====================================
# SEND PREVIEW TO ADMIN
# =====================================

def review_keyboard(post_id):

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ موافقة ونشر",
                callback_data=f"approve:{post_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "✏️ تعديل",
                callback_data=f"edit:{post_id}"
            ),
            InlineKeyboardButton(
                "🔄 إعادة صياغة",
                callback_data=f"rewrite:{post_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ رفض",
                callback_data=f"reject:{post_id}"
            )
        ]
    ])


async def send_preview(bot, post_id):

    item = get_candidate(post_id)

    if not item:
        return

    category, title, url, source, date, post_text, status = item

    message = (
        f"🧠 اقتراح جديد من El Mokhe AI\n\n"
        f"📂 المجال: {category}\n"
        f"📰 المصدر: {title}\n"
        f"📅 التاريخ: {date or 'غير معروف'}\n\n"
        f"━━━━━━━━━━━━━━\n\n"
        f"{post_text}\n\n"
        f"━━━━━━━━━━━━━━\n"
        f"🔗 رابط المصدر:\n{url}\n\n"
        f"🆔 رقم الاقتراح: {post_id}"
    )

    await bot.send_message(
        chat_id=ADMIN_ID,
        text=message[:4000],
        reply_markup=review_keyboard(post_id),
        disable_web_page_preview=False
    )


# =====================================
# SEARCH ENGINE
# =====================================

async def run_search(bot):

    logger.info("Starting El Mokhe AI search")

    categories = next_categories()

    found = 0

    for category in categories:

        try:

            results = await tavily_search(category["query"])

            for result in results:

                title = result.get("title", "").strip()
                url = result.get("url", "").strip()
                source = result.get("content", "").strip()
                date = result.get("published_date") or ""

                if not title or not url or not source:
                    continue

                if not url.startswith(("https://", "http://")):
                    continue

                if exists_url(url):
                    continue

                post = await gemini_generate(
                    category["name"],
                    title,
                    url,
                    source,
                    date
                )

                if not post or len(post) < 40:
                    continue

                post_id = save_candidate(
                    category["name"],
                    title,
                    url,
                    source,
                    date,
                    post
                )

                if post_id:

                    await send_preview(bot, post_id)

                    found += 1

        except Exception:

            logger.exception(
                "Search failed for category: %s",
                category["name"]
            )

    logger.info("Search completed. New suggestions: %s", found)

    return found


# =====================================
# TELEGRAM COMMANDS
# =====================================

def is_admin(update):

    return (
        update.effective_user
        and update.effective_user.id == ADMIN_ID
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not is_admin(update):
        return

    await update.message.reply_text(
        "🧠 مرحباً بك في El Mokhe AI!\n\n"
        "أنا مساعدك الذكي للبحث عن المحتوى التقني "
        "وفرص الربح والأدوات الرقمية.\n\n"
        "سأبحث وأكتب المنشورات وأرسلها إليك للمراجعة.\n"
        "لن أنشر أي شيء دون موافقتك.\n\n"
        "الأوامر:\n"
        "/search - البحث الآن\n"
        "/queue - الاقتراحات المنتظرة\n"
        "/stats - إحصائيات البوت\n"
        "/help - المساعدة"
    )


async def help_command(update, context):

    if not is_admin(update):
        return

    await update.message.reply_text(
        "📌 أوامر El Mokhe AI:\n\n"
        "/search - بدء البحث الآن\n"
        "/queue - عرض الاقتراحات المنتظرة\n"
        "/stats - إحصائيات المحتوى\n"
        "/start - القائمة الرئيسية\n\n"
        "يمكنك الموافقة أو تعديل أو رفض كل منشور."
    )


async def search_command(update, context):

    if not is_admin(update):
        return

    await update.message.reply_text(
        "🔎 بدأت عملية البحث...\n"
        "سأرسل إليك الاقتراحات عند تجهيزها."
    )

    count = await run_search(context.bot)

    await update.message.reply_text(
        f"✅ انتهى البحث.\n"
        f"عدد الاقتراحات الجديدة: {count}"
    )


async def queue_command(update, context):

    if not is_admin(update):
        return

    posts = pending_candidates()

    if not posts:

        await update.message.reply_text(
            "📭 لا توجد اقتراحات تنتظر المراجعة."
        )

        return

    await update.message.reply_text(
        f"📋 الاقتراحات المنتظرة: {len(posts)}"
    )

    for row in posts:
        await send_preview(context.bot, row[0])


async def stats_command(update, context):

    if not is_admin(update):
        return

    with db() as conn:

        total = conn.execute(
            "SELECT COUNT(*) FROM candidates"
        ).fetchone()[0]

        pending = conn.execute(
            "SELECT COUNT(*) FROM candidates WHERE status='pending'"
        ).fetchone()[0]

        published = conn.execute(
            "SELECT COUNT(*) FROM candidates WHERE status='published'"
        ).fetchone()[0]

        rejected = conn.execute(
            "SELECT COUNT(*) FROM candidates WHERE status='rejected'"
        ).fetchone()[0]

    await update.message.reply_text(
        "📊 إحصائيات El Mokhe AI\n\n"
        f"📥 إجمالي الاقتراحات: {total}\n"
        f"⏳ تنتظر المراجعة: {pending}\n"
        f"✅ منشورة: {published}\n"
        f"❌ مرفوضة: {rejected}"
    )


# =====================================
# APPROVAL / EDIT / REWRITE / REJECT
# =====================================

async def review_callback(update, context):

    query = update.callback_query

    if query.from_user.id != ADMIN_ID:

        await query.answer(
            "غير مسموح لك!",
            show_alert=True
        )

        return

    await query.answer()

    action, post_id_text = query.data.split(":")
    post_id = int(post_id_text)

    item = get_candidate(post_id)

    if not item:
        await query.edit_message_text("الاقتراح غير موجود.")
        return

    category, title, url, source, date, post_text, status = item

    if status != "pending":
        await query.edit_message_text(
            "تمت معالجة هذا الاقتراح مسبقاً."
        )
        return

    if action == "approve":

        try:

            final_text = (
                post_text
                + "\n\n🔗 المصدر:\n"
                + url
                + "\n\n📡 El Mokhe"
            )

            await context.bot.send_message(
                chat_id=CHANNEL,
                text=final_text[:4000],
                disable_web_page_preview=False
            )

            update_status(post_id, "published")

            await query.edit_message_text(
                "✅ تمت الموافقة ونشر المنشور بنجاح."
            )

        except Exception:

            logger.exception("Publishing failed")

            await query.edit_message_text(
                "❌ فشل النشر.\n"
                "تأكد أن البوت مشرف في القناة ولديه صلاحية نشر."
            )

    elif action == "reject":

        update_status(post_id, "rejected")

        await query.edit_message_text(
            "❌ تم رفض الاقتراح."
        )

    elif action == "edit":

        context.user_data["editing_post_id"] = post_id

        await query.message.reply_text(
            f"✏️ أرسل النص الجديد للمنشور رقم {post_id}.\n"
            "سيتم حفظ التعديل وعرضه عليك مجدداً."
        )

    elif action == "rewrite":

        await query.edit_message_text(
            "🔄 جارٍ إعادة صياغة المنشور..."
        )

        try:

            new_text = await gemini_generate(
                category,
                title,
                url,
                source,
                date
            )

            update_post(post_id, new_text)

            await send_preview(context.bot, post_id)

        except Exception:

            logger.exception("Rewrite failed")

            await query.message.reply_text(
                "تعذرت إعادة الصياغة. حاول مرة أخرى لاحقاً."
            )


# =====================================
# EDIT MESSAGE
# =====================================

async def edit_message(update, context):

    if not is_admin(update):
        return

    post_id = context.user_data.get("editing_post_id")

    if not post_id:
        return

    new_text = update.message.text.strip()

    if len(new_text) < 20:

        await update.message.reply_text(
            "النص قصير جداً. أرسل منشوراً أطول."
        )

        return

    update_post(post_id, new_text)

    context.user_data.pop("editing_post_id", None)

    await update.message.reply_text(
        "✅ تم حفظ التعديل. إليك النسخة الجديدة للمراجعة:"
    )

    await send_preview(context.bot, post_id)


# =====================================
# AUTOMATIC SEARCH
# =====================================

async def scheduled_search(context):

    try:

        await run_search(context.bot)

    except Exception:

        logger.exception("Automatic search failed")

        try:

            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text="⚠️ حدث خطأ أثناء البحث التلقائي. راجع سجل التشغيل."
            )

        except Exception:
            logger.exception("Could not notify admin")


# =====================================
# MAIN
# =====================================

async def post_init(application):

    application.job_queue.run_repeating(
        scheduled_search,
        interval=SEARCH_INTERVAL,
        first=60
    )

    logger.info("Automatic search scheduled every 3 hours")


def main():

    init_db()

    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("help", help_command)
    )

    application.add_handler(
        CommandHandler("search", search_command)
    )

    application.add_handler(
        CommandHandler("queue", queue_command)
    )

    application.add_handler(
        CommandHandler("stats", stats_command)
    )

    application.add_handler(
        CallbackQueryHandler(review_callback)
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            edit_message
        )
    )

    logger.info("El Mokhe AI Bot is running")

    application.run_polling()


if __name__ == "__main__":
    main()
