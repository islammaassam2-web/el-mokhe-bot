
import sqlite3
import logging
from datetime import datetime, timezone

DB_NAME = "elmokhe_ai.db"

logger = logging.getLogger(__name__)


# =====================================
# TIME
# =====================================

def now():
    return datetime.now(timezone.utc).isoformat()


# =====================================
# DATABASE
# =====================================

def init_growth_db():
    """Create growth tables without deleting existing data."""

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

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_growth_campaign_events
            ON growth_events(campaign_id)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_growth_joined_at
            ON growth_events(joined_at)
        """)

    logger.info("Growth database initialized.")


# =====================================
# CREATE CAMPAIGN
# =====================================

async def create_campaign(
    bot,
    chat_id,
    name,
    source,
    created_by=None
):
    """
    Create a unique Telegram invite link
    for a growth campaign.
    """

    if not name or not source:
        raise ValueError("Campaign name and source are required.")

    invite = await bot.create_chat_invite_link(
        chat_id=chat_id,
        name=name[:32],
        creates_join_request=False
    )

    with sqlite3.connect(DB_NAME) as db:

        cursor = db.execute("""
            INSERT INTO growth_campaigns (
                name,
                platform,
                source,
                invite_link,
                created_at,
                created_by
            )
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

    logger.info(
        "Growth campaign created: %s",
        campaign_id
    )

    return {
        "campaign_id": campaign_id,
        "name": name,
        "platform": "Telegram",
        "source": source,
        "invite_link": invite.invite_link
    }


# =====================================
# RECORD NEW MEMBER
# =====================================

def record_join(invite_link, user_id):
    """
    Record a member who joined using
    a campaign invite link.
    """

    if not invite_link or not user_id:
        return False

    try:

        with sqlite3.connect(DB_NAME) as db:

            campaign = db.execute("""
                SELECT id
                FROM growth_campaigns
                WHERE invite_link = ?
            """, (invite_link,)).fetchone()

            if not campaign:
                return False

            cursor = db.execute("""
                INSERT OR IGNORE INTO growth_events (
                    campaign_id,
                    user_id,
                    joined_at
                )
                VALUES (?, ?, ?)
            """, (
                campaign[0],
                user_id,
                now()
            ))

            return cursor.rowcount > 0

    except sqlite3.Error:
        logger.exception("Could not record campaign join.")
        return False


# =====================================
# CAMPAIGN STATISTICS
# =====================================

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


# =====================================
# TOTAL GROWTH
# =====================================

def get_total_growth():
    """Return total tracked campaign joins."""

    with sqlite3.connect(DB_NAME) as db:

        result = db.execute("""
            SELECT COUNT(DISTINCT user_id)
            FROM growth_events
        """).fetchone()

    return result[0] if result else 0


# =====================================
# CAMPAIGN COUNT
# =====================================

def get_campaign_count():

    with sqlite3.connect(DB_NAME) as db:

        result = db.execute("""
            SELECT COUNT(*)
            FROM growth_campaigns
        """).fetchone()

    return result[0] if result else 0


# =====================================
# DELETE CAMPAIGN
# =====================================

def delete_campaign(campaign_id):

    with sqlite3.connect(DB_NAME) as db:

        db.execute("""
            DELETE FROM growth_events
            WHERE campaign_id = ?
        """, (campaign_id,))

        cursor = db.execute("""
            DELETE FROM growth_campaigns
            WHERE id = ?
        """, (campaign_id,))

        return cursor.rowcount > 0


# =====================================
# GROWTH REPORT
# =====================================

def get_growth_report():

    total = get_total_growth()
    campaigns = get_campaign_count()
    stats = get_campaign_stats()

    return {
        "total_members": total,
        "total_campaigns": campaigns,
        "campaigns": stats,
        "target": 10000,
        "remaining": max(0, 10000 - total)
    }


# =====================================
# INITIALIZATION
# =====================================

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )

    init_growth_db()

    print("El Mokhe Growth Engine")
    print("Database initialized successfully.")
    print("Campaigns:", get_campaign_count())
    print("Tracked members:", get_total_growth())
