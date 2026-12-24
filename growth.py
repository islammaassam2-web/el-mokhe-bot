
import sqlite3
from datetime import datetime, timezone

DB_NAME = "elmokhe_ai.db"


def now():
    return datetime.now(timezone.utc).isoformat()


def init_growth_db():
    """Create growth tables without modifying existing tables."""
    with sqlite3.connect(DB_NAME) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS growth_campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                platform TEXT NOT NULL,
                source TEXT NOT NULL,
                invite_link TEXT UNIQUE,
                created_at TEXT NOT NULL,
                created_by INTEGER
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS growth_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                joined_at TEXT NOT NULL,
                UNIQUE(campaign_id, user_id),
                FOREIGN KEY(campaign_id)
                    REFERENCES growth_campaigns(id)
            )
        """)


async def create_campaign(bot, chat_id, name, source, created_by=None):
    """Create a unique Telegram invite link for a campaign."""

    invite = await bot.create_chat_invite_link(
        chat_id=chat_id,
        name=name[:32],
        creates_join_request=False
    )

    with sqlite3.connect(DB_NAME) as db:
        cursor = db.execute("""
            INSERT INTO growth_campaigns
            (name, platform, source, invite_link, created_at, created_by)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            name,
            "Telegram",
            source,
            invite.invite_link,
            now(),
            created_by
        ))

        campaign_id = cursor.lastrowid

    return {
        "campaign_id": campaign_id,
        "name": name,
        "source": source,
        "invite_link": invite.invite_link
    }


def record_join(invite_link, user_id):
    """Record a new member attributed to a campaign."""

    if not invite_link or not user_id:
        return False

    with sqlite3.connect(DB_NAME) as db:
        campaign = db.execute("""
            SELECT id FROM growth_campaigns
            WHERE invite_link = ?
        """, (invite_link,)).fetchone()

        if not campaign:
            return False

        cursor = db.execute("""
            INSERT OR IGNORE INTO growth_events
            (campaign_id, user_id, joined_at)
            VALUES (?, ?, ?)
        """, (campaign[0], user_id, now()))

        return cursor.rowcount > 0


def get_campaign_stats():
    """Return campaign performance."""

    with sqlite3.connect(DB_NAME) as db:
        rows = db.execute("""
            SELECT
                c.id,
                c.name,
                c.platform,
                c.source,
                c.invite_link,
                COUNT(e.id) AS members
            FROM growth_campaigns c
            LEFT JOIN growth_events e
                ON c.id = e.campaign_id
            GROUP BY c.id
            ORDER BY members DESC
        """).fetchall()

    return rows
