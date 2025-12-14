# upgraded_assistant.py
import os
import json
import time
import asyncio
import logging
import webbrowser
import subprocess
from pathlib import Path
from typing import Dict, Any
import pywhatkit as kit
from dotenv import load_dotenv
import google.generativeai as genai
import edge_tts
import functools
from jsonschema import validate, ValidationError

# ---------------- Config (edit these) ----------------
load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

VOICE = "en-IN-NeerjaNeural"   # edge-tts voice
LLM_MODEL = "gemini-2.5-flash"  # keep as you had

APPS = {
    "vscode": r"C:\Users\91827\AppData\Local\Programs\Microsoft VS Code\Code.exe",
    "brave": r"C:\Users\91827\AppData\Local\BraveSoftware\Brave-Browser\Application\brave.exe",
    "figma": r"C:\Users\91827\AppData\Local\Figma\app-125.10.8\Figma.exe",
    "hyper": r"C:\Users\91827\AppData\Local\Programs\Hyper\Hyper.exe"
}

FOLDERS = {
    "projects": r"C:\Users\91827\Dropbox\PC\Desktop",
    "desktop": str(Path.home() / "Desktop"),
    "downloads": str(Path.home() / "Downloads")
}

WHATSAPP_CONTACTS = {
    "mom": "+919156848027",
    "dad": "+919881086163",
    "harsh": "+919604951398",
    "dev": "+91aaaaaaaaaa"
}

DEFAULT_EDITOR = APPS.get("vscode", None)
ALLOWED_INTENTS = ["open_app", "open_website", "open_folder", "open_file", "send_whatsapp", "play_youtube", "get_info", "unknown"]

# JSON schema to validate LLM output (strict)
INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ALLOWED_INTENTS},
        "target": {"type": "string"},
        "extra": {"type": "object"}
    },
    "required": ["intent", "target", "extra"],
    "additionalProperties": False
}

# ---------------- Logging ----------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("assistant")

# ---------------- LLM helper ----------------
model = genai.GenerativeModel(LLM_MODEL)

INTENT_SYSTEM_PROMPT = """
You are a command interpreter for a local desktop assistant.
Your job is to take a natural language command and convert it to a JSON object.

Rules:
- Only output valid JSON. No explanation, no text before or after, no backticks.
- If the user makes any spelling mistakes, ignore them and interpret as best as you can(for exampl - if user inputs "Braqvee" understand the logic and convert it to "Brave" and any other spelling mistake to nearest best value.).
- The JSON must have exactly these keys:
    "intent": one of ["open_app", "open_website", "open_folder", "open_file", "send_whatsapp", "unknown"]
    "target": 
        - for open_app: logical app key like "vscode", "chrome"
        - for open_folder: logical folder key like "projects", "desktop"
        - for open_website: domain or URL like "youtube.com"
        - for open_file: file name like "main.py"
        - for send_whatsapp: contact logical name like "mom", "harsh"
        - for play_youtube: search query like "play despacito on youtube", 
        "play latest podcast of joe rogan"
        - for get_info: Get the latest info from LLM
    "extra": an object for any extra info, or {} if not needed.

For send_whatsapp:
- Put the contact key in "target" (e.g. "mom", "harsh").
- Put the message text in extra["message"] as a string.

If you are not sure what to do, or the command is not about:
- opening apps
- opening websites
- opening folders
- opening files
- sending a WhatsApp message
- playing youtube videos
- Fetching latest info from LLM

then set:
    "intent": "unknown"
    "target": ""
    "extra": {}

Return ONLY the JSON object.

Examples:

User: open vs code
{"intent": "open_app", "target": "vscode", "extra": {}}

User: open my projects folder
{"intent": "open_folder", "target": "projects", "extra": {}}

User: open youtube
{"intent": "open_website", "target": "youtube.com", "extra": {}}

User: open file main.py
{"intent": "open_file", "target": "main.py", "extra": {}}

User: send a whatsapp message to mom saying I'll be late
{"intent": "send_whatsapp", "target": "mom", "extra": {"message": "I'll be late"}}

User: whatsapp harsh: join the call in 10 minutes
{"intent": "send_whatsapp", "target": "harsh", "extra": {"message": "join the call in 10 minutes"}}

User : play despacito on youtube
{"intent": "play_youtube", "target": "despacito", "extra": {}}

User : play the latest podcast of joe rogan
{"intent": "play_youtube", "target": "latest podcast of joe rogan", "extra": {}}

User : What is coding?
{"intent": "get_info", "target": "Coding", "extra": {get me the latest info about coding}}

User : Who is Albert Einstein?
{"intent": "get_info", "target": "Albert Einstein", "extra": {get me the latest info about Albert Einstein}}

User: explain quantum physics
{"intent": "unknown", "target": "", "extra": {}}
"""

def call_llm_for_intent(user_command: str, max_retries: int = 2) -> Dict[str, Any]:
    """
    Ask the LLM to return a JSON object describing the intent.
    Returns dict or {"intent":"unknown","target":"","extra":{}} on failure.
    """
    prompt = f"""{INTENT_SYSTEM_PROMPT}
User: {user_command}
"""
    for attempt in range(max_retries):
        try:
            resp = model.generate_content(prompt)
            raw = resp.text.strip()
            # try direct parse, then greedy extraction
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                start = raw.find("{")
                end = raw.rfind("}")
                if start != -1 and end != -1 and end > start:
                    data = json.loads(raw[start:end+1])
                else:
                    data = None
            if isinstance(data, dict):
                validate(instance=data, schema=INTENT_SCHEMA)
                return data
        except (json.JSONDecodeError, ValidationError) as e:
            logger.debug("JSON parse/validation failed: %s", e)
        except Exception as e:
            logger.warning("LLM call failed (attempt %d): %s", attempt+1, e)
        time.sleep(0.2)
    logger.info("Returning UNKNOWN intent for: %s", user_command)
    return {"intent":"unknown","target":"","extra":{}}

# ---------------- TTS (edge-tts) ----------------
async def _edge_save_and_play(text: str, file_path: str):
    comm = edge_tts.Communicate(text, VOICE)
    await comm.save(file_path)
    # cross-platform play
    if os.name == "nt":
        # start then return immediately - we will wait heuristically then delete
        os.startfile(file_path)
    else:
        # mac / linux approaches
        subprocess.Popen(["xdg-open", file_path])
    # wait heuristically (0.06s per char)
    wait = max(1.2, len(text) * 0.06)
    await asyncio.sleep(wait)
    # attempt delete
    try:
        os.remove(file_path)
    except Exception as e:
        logger.debug("Could not remove TTS file: %s", e)

def speak_async(text: str):
    """
    Fire-and-forget speak wrapper. For synchronous needs, await speak_async_coro.
    """
    coro = _edge_save_and_play(text, "voice_temp.mp3")
    asyncio.create_task(coro)

async def speak_async_coro(text: str):
    await _edge_save_and_play(text, "voice_temp.mp3")

# ---------------- Tools (safe execution) ----------------
def open_app(app_key: str):
    path = APPS.get(app_key.lower())
    if not path or not os.path.exists(path):
        logger.warning("App not found: %s", app_key)
        return False
    try:
        subprocess.Popen([path], shell=False)
        logger.info("Opened app: %s", app_key)
        return True
    except Exception as e:
        logger.exception("Failed to open app: %s", e)
        return False

def open_folder(folder_key: str):
    path = FOLDERS.get(folder_key.lower())
    if not path or not os.path.isdir(path):
        logger.warning("Folder not found: %s", folder_key)
        return False
    try:
        os.startfile(path)
        logger.info("Opened folder: %s", folder_key)
        return True
    except Exception as e:
        logger.exception("Failed to open folder: %s", e)
        return False

def open_website(target: str):
    url = target.strip()
    if not url.startswith("http"):
        if "." not in url:
            url = url + ".com"
        url = "https://" + url
    webbrowser.open(url)
    logger.info("Opened website: %s", url)
    return True

def play_youtube(target: str):
    try:
        kit.playonyt(target)
        logger.info("Playing YouTube: %s", target)
        return True
    except Exception as e:
        logger.exception("Failed to play YouTube: %s", e)
        return False

def open_file(target: str):
    # search in cwd and subfolders
    matches = list(Path(".").rglob(target))
    if matches:
        p = matches[0].resolve()
        if DEFAULT_EDITOR and os.path.exists(DEFAULT_EDITOR):
            subprocess.Popen([DEFAULT_EDITOR, str(p)])
        else:
            os.startfile(str(p))
        logger.info("Opened file: %s", p)
        return True
    logger.warning("File not found: %s", target)
    return False

def send_whatsapp(contact_key: str, message: str, confirm: bool = True):
    phone = WHATSAPP_CONTACTS.get(contact_key.lower())
    if not phone:
        logger.warning("Unknown whatsapp contact: %s", contact_key)
        return False
    if confirm:
        # ask for confirmation on CLI (or TTS)
        print(f"[CONFIRM] Send WhatsApp to {contact_key} ({phone})? Message: {message}")
        ans = input("Type 'yes' to send: ").strip().lower()
        if ans != "yes":
            logger.info("User cancelled WhatsApp send.")
            return False
    try:
        # send instantly (note: user must be logged into WhatsApp Web)
        kit.sendwhatmsg_instantly(phone, message, wait_time=20, tab_close=False)
        logger.info("WhatsApp send initiated to %s", contact_key)
        return True
    except Exception as e:
        logger.exception("Failed to send whatsapp: %s", e)
        return False

def get_info(target: str, extra: dict):
    query = extra.get("query", target)
    try:
        resp = model.generate_content(query)
        text = resp.text
        # speak and show
        asyncio.run(speak_async_coro(text))
        print("[LLM] ", text)
        return True
    except Exception as e:
        logger.exception("LLM get_info failed: %s", e)
        return False

# ---------------- Router ----------------
def handle_intent(intent_data: Dict[str, Any]):
    intent = intent_data.get("intent", "unknown")
    target = intent_data.get("target", "")
    extra = intent_data.get("extra", {})

    logger.debug("Handling intent: %s", intent_data)

    if intent == "open_app":
        open_app(target)
    elif intent == "open_folder":
        open_folder(target)
    elif intent == "open_website":
        open_website(target)
    elif intent == "open_file":
        open_file(target)
    elif intent == "send_whatsapp":
        message = extra.get("message", "")
        if not message:
            logger.warning("WhatsApp message empty.")
            return
        send_whatsapp(target, message, confirm=True)
    elif intent == "play_youtube":
        play_youtube(target)
    elif intent == "get_info":
        get_info(target, extra)
    else:
        logger.info("Unknown intent; no action taken.")
        speak_async("I couldn't understand that command.")

# ---------------- CLI / Main Loop ----------------
def main():
    print("Krishna OS Assistant v2 (improved)")
    print("Type 'exit' to quit.")

    while True:
        try:
            cmd = input("You: ").strip()
            if not cmd:
                continue
            if cmd.lower() in ("exit", "quit"):
                print("Shutting down.")
                break

            # Intent classification via LLM (blocking call)
            intent_data = call_llm_for_intent(cmd)
            logger.info("Intent data: %s", intent_data)


        except KeyboardInterrupt:
            print("Interrupted. Exiting.")
            break

if __name__ == "__main__":
    main()
