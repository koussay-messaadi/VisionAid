# memory/store.py
"""
Persistent storage using TinyDB (flat JSON files).
Holds: user profile, contacts, notes, reminders.
"""
from tinydb import TinyDB, Query
from tinydb.storages import JSONStorage
from tinydb.middlewares import CachingMiddleware
from datetime import datetime
import os, pathlib

DATA_DIR = pathlib.Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

_db = TinyDB(
    DATA_DIR / "visionaid.json",
    storage=CachingMiddleware(JSONStorage),
    indent=2,
)

contacts_table  = _db.table("contacts")
notes_table     = _db.table("notes")
reminders_table = _db.table("reminders")
profile_table   = _db.table("profile")
places_table    = _db.table("saved_places")

Q = Query()


# ─── Seed demo data if empty ─────────────────────────────────────────────────

def _seed():
    if not contacts_table.all():
        contacts_table.insert_multiple([
            {"name": "Janet",    "phone": "+213 555 0001", "relation": "friend"},
            {"name": "Rania",    "phone": "+213 555 0002", "relation": "friend"},
            {"name": "Hiba", "phone": "+213 555 0003", "relation": "friend"},
            {"name": "Aymen",     "phone": "+213 555 0004", "relation": "friend"},
            {"name": "Aziz",     "phone": "+213 555 0005", "relation": "friend"},
        ])

    if not profile_table.all():
        profile_table.insert({
            "name": "koussay",
            "home": "Aouina, Tunis",
            "lat": 36.7372,
            "lng": 3.0865,
            "preferred_language": "en",
        })

    if not places_table.all():
        places_table.insert_multiple([
            {"label": "home",     "address": "Tunis, Aouina", "lat": 36.7372, "lng": 3.0865},
            {"label": "pharmacy", "address": "Tunis",      "lat": 36.7401, "lng": 3.0812},
            {"label": "hospital", "address": "Tunis",            "lat": 36.7440, "lng": 3.0590},
        ])

_seed()


# ─── Contacts ─────────────────────────────────────────────────────────────────

def get_all_contacts() -> list[dict]:
    return contacts_table.all()

def find_contact(name: str) -> dict | None:
    """Fuzzy-ish search: find first contact whose name contains the query."""
    name_lower = name.lower()
    for c in contacts_table.all():
        if name_lower in c["name"].lower():
            return c
    return None

def add_contact(name: str, phone: str, relation: str = "other") -> dict:
    contacts_table.insert({"name": name, "phone": phone, "relation": relation})
    return {"name": name, "phone": phone, "relation": relation}


# ─── Notes ────────────────────────────────────────────────────────────────────

def save_note(title: str, content: str) -> dict:
    ts = datetime.now().isoformat(timespec="seconds")
    entry = {"title": title, "content": content, "created_at": ts}
    notes_table.insert(entry)
    return entry

def get_notes(limit: int = 10) -> list[dict]:
    all_notes = notes_table.all()
    return sorted(all_notes, key=lambda n: n.get("created_at", ""), reverse=True)[:limit]

def search_notes(keyword: str) -> list[dict]:
    kw = keyword.lower()
    return [
        n for n in notes_table.all()
        if kw in n.get("title", "").lower() or kw in n.get("content", "").lower()
    ]

def delete_note(title: str) -> bool:
    removed = notes_table.remove(Q.title == title)
    return len(removed) > 0


# ─── Reminders ────────────────────────────────────────────────────────────────

def add_reminder(text: str, remind_at: str) -> dict:
    entry = {"text": text, "remind_at": remind_at, "done": False,
             "created_at": datetime.now().isoformat(timespec="seconds")}
    reminders_table.insert(entry)
    return entry

def get_pending_reminders() -> list[dict]:
    return reminders_table.search(Q.done == False)


# ─── Profile ──────────────────────────────────────────────────────────────────

def get_profile() -> dict:
    rows = profile_table.all()
    return rows[0] if rows else {}

def update_profile(**kwargs) -> dict:
    profile_table.update(kwargs)
    return get_profile()


# ─── Saved places ─────────────────────────────────────────────────────────────

def get_saved_places() -> list[dict]:
    return places_table.all()

def find_place(label: str) -> dict | None:
    label_lower = label.lower()
    for p in places_table.all():
        if label_lower in p["label"].lower():
            return p
    return None
