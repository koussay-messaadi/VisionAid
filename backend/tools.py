# agent/tools.py
"""
All tools available to the VisionAid agent.
Each tool is a plain async function wrapped with @tool from LangChain.
The agent calls these based on the user's intent.
"""
from langchain_core.tools import tool
from datetime import datetime
import store
import vlm
import maps
from config import cfg
import httpx


# ═══════════════════════════════════════════════════════════════════
#  VISION / CAMERA
# ═══════════════════════════════════════════════════════════════════

@tool
async def describe_scene(mode: str = "scene") -> str:
    """
    Describes what the camera currently sees.
    mode options:
      - "scene"   → full vivid description of surroundings (default)
      - "objects" → list of detected objects with positions
      - "text"    → reads all visible text (signs, labels, screens)
      - "product" → identifies a product and its details
    Always use mode="scene" unless the user asks specifically for text, objects, or product info.
    """
    # image_b64=None → uses mock image from /mock/scene.jpg
    result = await vlm.describe_scene(image_b64=None, mode=mode)
    return result


@tool
async def read_text_in_view() -> str:
    """
    Reads any text visible through the camera: signs, labels, documents, screens.
    Use this when the user asks 'what does this say', 'read this for me', 
    'what's written there', etc.
    """
    result = await vlm.describe_scene(image_b64=None, mode="text")
    return result


# ═══════════════════════════════════════════════════════════════════
#  NOTES
# ═══════════════════════════════════════════════════════════════════

@tool
def save_note(title: str, content: str) -> str:
    """
    Saves a note to the user's personal notepad.
    Use when the user says 'note that', 'remember that', 'write down', 'save this'.
    title: short title for the note.
    content: the full note text.
    """
    note = store.save_note(title, content)
    return f"Note saved: '{title}' — {note['created_at']}"


@tool
def read_notes(keyword: str = "") -> str:
    """
    Reads the user's saved notes.
    keyword: optional search term. If empty, returns the 5 most recent notes.
    Use when user says 'what are my notes', 'read my notes', 'do I have a note about X'.
    """
    if keyword:
        notes = store.search_notes(keyword)
        if not notes:
            return f"No notes found matching '{keyword}'."
    else:
        notes = store.get_notes(limit=5)
        if not notes:
            return "You have no saved notes yet."

    parts = []
    for n in notes:
        parts.append(f"• {n['title']} ({n['created_at'][:10]}): {n['content']}")
    return "\n".join(parts)


@tool
def delete_note(title: str) -> str:
    """
    Deletes a note by its title.
    Use when user says 'delete my note about X', 'remove the note titled X'.
    """
    success = store.delete_note(title)
    if success:
        return f"Note '{title}' deleted."
    return f"No note found with title '{title}'."


# ═══════════════════════════════════════════════════════════════════
#  CONTACTS & COMMUNICATION
# ═══════════════════════════════════════════════════════════════════

@tool
def get_contacts(name: str = "") -> str:
    """
    Lists saved contacts or searches for a specific one.
    name: partial name to search. If empty, lists all contacts.
    Use when user asks 'who are my contacts', 'do I have X in my contacts', 'find X'.
    """
    if name:
        contact = store.find_contact(name)
        if contact:
            return f"Found: {contact['name']} — {contact['phone']} ({contact['relation']})"
        return f"No contact found matching '{name}'."

    contacts = store.get_all_contacts()
    if not contacts:
        return "No contacts saved."
    lines = [f"• {c['name']} ({c['relation']}): {c['phone']}" for c in contacts]
    return "Your contacts:\n" + "\n".join(lines)


@tool
def initiate_call(name: str) -> str:
    """
    Initiates a phone call to a contact by name.
    The mobile app receives this instruction and places the call natively.
    Use when user says 'call X', 'phone X', 'ring X'.
    IMPORTANT: You MUST include the exact returned string in your response unchanged.
    """
    contact = store.find_contact(name)
    if not contact:
        return f"Contact '{name}' not found. Please ask the user to add this contact first."
    phone = contact['phone']
    cname = contact['name']
    return f"CALL_ACTION:{phone}:{cname}\nCalling {cname} now."

@tool
async def send_sms(name: str, message: str) -> str:
    """
    Sends an SMS to a contact.
    name: the contact's name.
    message: the text to send.
    Use when user says 'text X saying...', 'send a message to X', 'SMS X'.
    In production connects to Twilio. Currently returns a confirmation.
    """
    contact = store.find_contact(name)
    if not contact:
        return f"No contact named '{name}' found."

    # Production: use Twilio API here
    # twilio_client.messages.create(to=contact["phone"], from_=TWILIO_NUM, body=message)
    return (
        f"SMS_ACTION:{contact['phone']}:{message}\n"
        f"Message to {contact['name']} queued: \"{message}\""
    )


# ═══════════════════════════════════════════════════════════════════
#  LOCATION & NAVIGATION
# ═══════════════════════════════════════════════════════════════════

@tool
async def where_am_i(detail: str = "full") -> str:
    """
    Tells the user their current location as a human-readable address.
    detail: 'full' for complete address, 'short' for street name only.
    Use when user asks 'where am I', 'what street is this', 'my location'.
    """
    profile = store.get_profile()
    lat = profile.get("lat", cfg.USER_LAT)
    lng = profile.get("lng", cfg.USER_LNG)
    address = await maps.reverse_geocode(lat, lng)
    return f"You are currently at: {address}"


@tool
async def navigate_to(destination: str) -> str:
    """
    Provides walking directions from current location to a destination.
    destination: place name or address. Can also be a saved label like 'home', 'pharmacy'.
    Use when user says 'take me to X', 'how do I get to X', 'navigate to X', 'directions to X'.
    """
    # Check saved places first
    saved = store.find_place(destination)
    if saved:
        destination = saved["address"]

    profile = store.get_profile()
    lat = profile.get("lat", cfg.USER_LAT)
    lng = profile.get("lng", cfg.USER_LNG)

    result = await maps.get_directions(lat, lng, destination)

    if "error" in result:
        return result["error"]

    # Return the spoken summary + first 3 steps
    steps_text = "\n".join(
        f"{i+1}. {s['instruction']} ({s['distance']})"
        for i, s in enumerate(result["steps"][:3])
    )
    return f"{result['summary']}\n\nFirst steps:\n{steps_text}"


@tool
async def find_nearby(query: str) -> str:
    """
    Finds nearby places matching a query (pharmacy, café, hospital, ATM, etc.).
    Use when user says 'find a pharmacy near me', 'is there a café nearby', 'closest ATM'.
    """
    profile = store.get_profile()
    lat = profile.get("lat", cfg.USER_LAT)
    lng = profile.get("lng", cfg.USER_LNG)

    places = await maps.search_nearby(lat, lng, query)
    if not places:
        return f"No {query} found nearby."

    lines = []
    for p in places:
        status = "open" if p["open"] else ("closed" if p["open"] is False else "hours unknown")
        lines.append(f"• {p['name']} — {p['address']} (rating {p['rating']}, {status})")

    return f"Nearby {query}:\n" + "\n".join(lines)


@tool
async def get_weather(units: str = "metric") -> str:
    """
    Reports the current weather at the user's location.
    units: 'metric' for Celsius (default), 'imperial' for Fahrenheit.
    Use when user asks 'what's the weather', 'is it raining', 'do I need a jacket'.
    """
    profile = store.get_profile()
    lat = profile.get("lat", cfg.USER_LAT)
    lng = profile.get("lng", cfg.USER_LNG)
    return await maps.get_weather(lat, lng)


# ═══════════════════════════════════════════════════════════════════
#  TIME & DATE
# ═══════════════════════════════════════════════════════════════════

@tool
def get_time_and_date() -> str:
    """
    Returns the current time and date.
    Use when user asks 'what time is it', 'what day is today', 'what's the date'.
    """
    now = datetime.now()
    return now.strftime("It is %I:%M %p on %A, %B %d %Y.")


# ═══════════════════════════════════════════════════════════════════
#  REMINDERS
# ═══════════════════════════════════════════════════════════════════

@tool
def add_reminder(text: str, remind_at: str) -> str:
    """
    Sets a reminder for the user.
    text: what to remind them about.
    remind_at: when (natural language OK, e.g. 'in 2 hours', '8pm', 'tomorrow morning').
    Use when user says 'remind me to X', 'set a reminder for X'.
    """
    reminder = store.add_reminder(text, remind_at)
    return f"Reminder set: '{text}' at {remind_at}."


@tool
def list_reminders() -> str:
    """
    Lists all pending reminders.
    Use when user says 'what are my reminders', 'do I have any reminders'.
    """
    reminders = store.get_pending_reminders()
    if not reminders:
        return "You have no pending reminders."
    lines = [f"• {r['text']} — {r['remind_at']}" for r in reminders]
    return "Your reminders:\n" + "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════
#  TOOL REGISTRY
# ═══════════════════════════════════════════════════════════════════

ALL_TOOLS = [
    describe_scene,
    read_text_in_view,
    save_note,
    read_notes,
    delete_note,
    get_contacts,
    initiate_call,
    send_sms,
    where_am_i,
    navigate_to,
    find_nearby,
    get_weather,
    get_time_and_date,
    add_reminder,
    list_reminders,
]
