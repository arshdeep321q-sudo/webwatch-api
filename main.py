from fastapi import FastAPI
from pydantic import BaseModel
from bs4 import BeautifulSoup
from apscheduler.schedulers.background import BackgroundScheduler
import requests
import hashlib
import sqlite3

# DATABASE

conn = sqlite3.connect("webwatch.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS websites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT,
    page_hash TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    website_id INTEGER,
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

conn.commit()


# BACKGROUND CHECKER

def check_all_websites():

    cursor.execute(
        "SELECT id, url, page_hash FROM websites"
    )

    websites = cursor.fetchall()

    for website in websites:

        website_id, url, old_hash = website

        try:

            response = requests.get(
                url,
                timeout=10
            )

            soup = BeautifulSoup(
                response.text,
                "lxml"
            )

            text = soup.get_text()

            new_hash = hashlib.sha256(
                text.encode("utf-8")
            ).hexdigest()

            if old_hash != new_hash:

                print(f"Website changed: {url}")

                cursor.execute(
                    """
                    INSERT INTO changes (website_id)
                    VALUES (?)
                    """,
                    (website_id,)
                )

                cursor.execute(
                    """
                    UPDATE websites
                    SET page_hash = ?
                    WHERE id = ?
                    """,
                    (new_hash, website_id)
                )

                conn.commit()

        except Exception as e:

            print(f"Error checking {url}: {e}")


# SCHEDULER

scheduler = BackgroundScheduler()

scheduler.add_job(
    check_all_websites,
    "interval",
    minutes=1
)

scheduler.start()


# FASTAPI

app = FastAPI(
    title="WebWatch API",
    version="1.0.0"
)


class Website(BaseModel):
    url: str


@app.get("/")
def home():
    return {
        "message": "WebWatch API is running"
    }


@app.post("/watch")
def watch_website(website: Website):

    response = requests.get(
        website.url,
        timeout=10
    )

    soup = BeautifulSoup(
        response.text,
        "lxml"
    )

    text = soup.get_text()

    page_hash = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    cursor.execute(
        "INSERT INTO websites (url, page_hash) VALUES (?, ?)",
        (website.url, page_hash)
    )

    conn.commit()

    return {
        "status": "saved",
        "url": website.url,
        "hash": page_hash
    }


@app.get("/websites")
def get_websites():

    cursor.execute(
        "SELECT id, url FROM websites"
    )

    rows = cursor.fetchall()

    websites = []

    for row in rows:
        websites.append({
            "id": row[0],
            "url": row[1]
        })

    return websites


@app.get("/check/{website_id}")
def check_website(website_id: int):

    cursor.execute(
        "SELECT url, page_hash FROM websites WHERE id = ?",
        (website_id,)
    )

    website = cursor.fetchone()

    if not website:
        return {
            "error": "Website not found"
        }

    url, old_hash = website

    response = requests.get(
        url,
        timeout=10
    )

    soup = BeautifulSoup(
        response.text,
        "lxml"
    )

    text = soup.get_text()

    new_hash = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    changed = old_hash != new_hash

    if changed:

        cursor.execute(
            """
            INSERT INTO changes (website_id)
            VALUES (?)
            """,
            (website_id,)
        )

        cursor.execute(
            """
            UPDATE websites
            SET page_hash = ?
            WHERE id = ?
            """,
            (new_hash, website_id)
        )

        conn.commit()

    return {
        "url": url,
        "changed": changed,
        "old_hash": old_hash,
        "new_hash": new_hash
    }


@app.get("/changes")
def get_changes():

    cursor.execute("""
    SELECT * FROM changes
    """)

    return cursor.fetchall()