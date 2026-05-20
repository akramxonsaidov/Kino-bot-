"""
╔══════════════════════════════════════════════════════════════════╗
║           BUILDER BOT - KINO BOT - DASTURLAR BOT                 ║
║           Railway hosting uchun tayyor | aiogram 3.x             ║
╚══════════════════════════════════════════════════════════════════╝

O'rnatish:
  pip install aiogram==3.13.0 aiofiles python-dotenv

Muhit o'zgaruvchilari (Railway Variables):
  BUILDER_TOKEN  - Builder botning tokeni
  ADMIN_IDS      - Admin IDlar vergul bilan: 123456,789012

Ishga tushirish:
  python builder_bot.py
"""

import asyncio
import json
import os
import logging
import hashlib
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode, ChatMemberStatus
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    BotCommand, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════
#                    MA'LUMOTLAR BAZASI (JSON)
# ═══════════════════════════════════════════════════════════════

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

BUILDER_DB_FILE = DATA_DIR / "builder_data.json"
KINO_DB_PREFIX = DATA_DIR / "kino_"
DASTUR_DB_PREFIX = DATA_DIR / "dastur_"


def load_json(filepath: Path) -> dict:
    if filepath.exists():
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_json(filepath: Path, data: dict):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_builder_db() -> dict:
    db = load_json(BUILDER_DB_FILE)
    if "users" not in db:
        db["users"] = {}
    if "bots" not in db:
        db["bots"] = {}
    if "admins" not in db:
        raw = os.getenv("ADMIN_IDS", "")
        db["admins"] = [int(x.strip()) for x in raw.split(",") if x.strip().isdigit()]
    if "blocked" not in db:
        db["blocked"] = []
    return db


def save_builder_db(db: dict):
    save_json(BUILDER_DB_FILE, db)


def get_child_db(token_hash: str, bot_type: str) -> dict:
    prefix = KINO_DB_PREFIX if bot_type == "kino" else DASTUR_DB_PREFIX
    fpath = Path(str(prefix) + token_hash + ".json")
    db = load_json(fpath)
    defaults = {
        "users": {},
        "admins": [],
        "blocked": [],
        "movies": {},
        "channels": [],
        "bot_type": bot_type
    }
    for k, v in defaults.items():
        if k not in db:
            db[k] = v
    return db, fpath


def save_child_db(db: dict, fpath: Path):
    save_json(fpath, db)


def hash_token(token: str) -> str:
    return hashlib.md5(token.encode()).hexdigest()[:12]


# ═══════════════════════════════════════════════════════════════
#                    ASOSIY BOT KODI (KINO/DASTURLAR)
# ═══════════════════════════════════════════════════════════════

CHILD_BOT_CODE_TEMPLATE = '''"""
╔═══════════════════════════════════════════════════╗
║         {BOT_TYPE_UPPER} BOT - AUTO GENERATED               ║
║         Builder Bot tomonidan yaratildi            ║
╚═══════════════════════════════════════════════════╝
"""

import asyncio
import json
import os
import logging
from pathlib import Path
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode, ChatMemberStatus
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    BotCommand, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = "{TOKEN}"
BOT_TYPE = "{BOT_TYPE}"
DATA_FILE = Path("{DATA_FILE}")

def load_db():
    if DATA_FILE.exists():
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {{"users": {{}}, "admins": [], "blocked": [], "movies": {{}}, "channels": [], "bot_type": BOT_TYPE}}

def save_db(db):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

def is_admin(user_id: int, db: dict) -> bool:
    return user_id in db.get("admins", [])

def is_blocked(user_id: int, db: dict) -> bool:
    return user_id in db.get("blocked", [])

def register_user(user_id: int, username: str, db: dict):
    uid = str(user_id)
    if uid not in db["users"]:
        db["users"][uid] = {{"id": user_id, "username": username, "joined": str(datetime.now())}}
        save_db(db)

from datetime import datetime

class AdminStates(StatesGroup):
    wait_movie_code = State()
    wait_movie_file = State()
    wait_delete_code = State()
    wait_block_id = State()
    wait_unblock_id = State()
    wait_add_admin = State()
    wait_broadcast = State()
    wait_channel = State()

router = Router()

async def check_subscription(bot: Bot, user_id: int, channels: list) -> list:
    not_subscribed = []
    for ch in channels:
        try:
            member = await bot.get_chat_member(ch, user_id)
            if member.status in [ChatMemberStatus.LEFT, ChatMemberStatus.KICKED]:
                not_subscribed.append(ch)
        except Exception:
            pass
    return not_subscribed

def subscription_keyboard(channels: list) -> InlineKeyboardMarkup:
    buttons = []
    for ch in channels:
        name = ch if not ch.startswith("-100") else f"Kanal"
        buttons.append([InlineKeyboardButton(text=f"✅ {name} ga obuna bo\'l", url=f"https://t.me/{ch.lstrip('@')}")])
    buttons.append([InlineKeyboardButton(text="🔄 Tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@router.message(CommandStart())
async def cmd_start(message: Message):
    db = load_db()
    uid = message.from_user.id
    if is_blocked(uid, db):
        await message.answer("❌ Siz botdan bloklangansiz.")
        return
    register_user(uid, message.from_user.username or "", db)
    
    channels = db.get("channels", [])
    if channels:
        not_sub = await check_subscription(message.bot, uid, channels)
        if not_sub:
            await message.answer(
                "╔══════════════════════════╗\\n"
                "║  🔐 MAJBURIY OBUNA       ║\\n"
                "╚══════════════════════════╝\\n\\n"
                "⚠️ Botdan foydalanish uchun\\n"
                "quyidagi kanallarga obuna bo\'ling:",
                reply_markup=subscription_keyboard(not_sub)
            )
            return

    type_name = "🎬 Kino" if BOT_TYPE == "kino" else "💻 Dasturlar"
    await message.answer(
        f"╔══════════════════════════════╗\\n"
        f"║   {type_name} Bot ga xush kelibsiz!  ║\\n"
        f"╚══════════════════════════════╝\\n\\n"
        f"🔎 Menga {'kino' if BOT_TYPE == 'kino' else 'dastur'} kodini yuboring\\n"
        f"va men sizga {'kinoni' if BOT_TYPE == 'kino' else 'dasturni'} jo\'nataman!\\n\\n"
        f"{'🎥 Masalan: 7' if BOT_TYPE == 'kino' else '💾 Masalan: 15'}\\n\\n"
        f"{'📽 Minglab kinolar kutmoqda!' if BOT_TYPE == 'kino' else '📦 Yuzlab dasturlar tayyorlangan!'}"
    )

@router.callback_query(F.data == "check_sub")
async def check_sub_callback(callback: CallbackQuery):
    db = load_db()
    uid = callback.from_user.id
    if is_blocked(uid, db):
        await callback.answer("❌ Bloklangansiz", show_alert=True)
        return
    channels = db.get("channels", [])
    not_sub = await check_subscription(callback.bot, uid, channels)
    if not_sub:
        await callback.answer("⚠️ Hali obuna bo\'lmagansiz!", show_alert=True)
    else:
        await callback.message.edit_text(
            "✅ Rahmat! Endi botdan to\'liq foydalanishingiz mumkin!\\n\\n"
            "{'🎬' if BOT_TYPE == 'kino' else '💻'} Kod yuboring va {'kino' if BOT_TYPE == 'kino' else 'dastur'}ni oling!"
        )

@router.message(Command("admin"))
async def cmd_admin(message: Message):
    db = load_db()
    uid = message.from_user.id
    if not is_admin(uid, db):
        await message.answer("❌ Sizda admin huquqi yo\'q!")
        return
    
    type_icon = "🎬" if BOT_TYPE == "kino" else "💻"
    item_name = "Kino" if BOT_TYPE == "kino" else "Dastur"
    
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=f"➕ {item_name} qo\'shish"), KeyboardButton(text=f"❌ {item_name} o\'chirish")],
        [KeyboardButton(text="🚫 Foydalanuvchi bloklash"), KeyboardButton(text="✅ Blokdan chiqarish")],
        [KeyboardButton(text="👑 Admin qo\'shish"), KeyboardButton(text="📢 Reklama yuborish")],
        [KeyboardButton(text="📡 Kanal qo\'shish"), KeyboardButton(text="📊 Statistika")],
        [KeyboardButton(text="🔙 Yopish")]
    ], resize_keyboard=True)
    
    movies_count = len(db.get("movies", {{}}))
    users_count = len(db.get("users", {{}}))
    
    await message.answer(
        f"╔══════════════════════════════╗\\n"
        f"║  {type_icon}  ADMIN PANEL              ║\\n"
        f"╚══════════════════════════════╝\\n\\n"
        f"📊 Statistika:\\n"
        f"👥 Jami foydalanuvchilar: {users_count}\\n"
        f"🎞 Jami {item_name.lower()}lar: {movies_count}\\n"
        f"📡 Kanallar: {len(db.get(\'channels\', []))}\\n\\n"
        f"⚙️ Kerakli bo\'limni tanlang:",
        reply_markup=keyboard
    )

@router.message(F.text == f"➕ {'Kino' if True else 'Dastur'} qo\'shish")
@router.message(F.text.in_(["➕ Kino qo'shish", "➕ Dastur qo'shish"]))
async def add_movie_start(message: Message, state: FSMContext):
    db = load_db()
    if not is_admin(message.from_user.id, db):
        return
    item = "kino" if BOT_TYPE == "kino" else "dastur"
    await state.set_state(AdminStates.wait_movie_code)
    await message.answer(
        f"🔢 {item.capitalize()} uchun KOD kiriting:\\n\\n"
        f"Masalan: 7 yoki 42 yoki 100\\n"
        f"(Bu kod foydalanuvchilar {'kinoni' if BOT_TYPE == 'kino' else 'dasturni'} topish uchun ishlatadi)",
        reply_markup=ReplyKeyboardRemove()
    )

@router.message(AdminStates.wait_movie_code)
async def add_movie_code(message: Message, state: FSMContext):
    code = message.text.strip()
    if not code.isdigit():
        await message.answer("❌ Faqat raqam kiriting!")
        return
    await state.update_data(movie_code=code)
    await state.set_state(AdminStates.wait_movie_file)
    item = "kino" if BOT_TYPE == "kino" else "dastur"
    await message.answer(
        f"📤 Endi {item}ni yuboring:\\n\\n"
        f"🎬 Video, hujjat, yoki rasm yuborishingiz mumkin"
    )

@router.message(AdminStates.wait_movie_file)
async def add_movie_file(message: Message, state: FSMContext):
    db = load_db()
    data = await state.get_data()
    code = data.get("movie_code")
    
    file_id = None
    file_type = None
    caption = message.caption or ""
    
    if message.video:
        file_id = message.video.file_id
        file_type = "video"
    elif message.document:
        file_id = message.document.file_id
        file_type = "document"
    elif message.photo:
        file_id = message.photo[-1].file_id
        file_type = "photo"
    elif message.audio:
        file_id = message.audio.file_id
        file_type = "audio"
    else:
        await message.answer("❌ Fayl yuboring! (Video, rasm yoki hujjat)")
        return
    
    if "movies" not in db:
        db["movies"] = {{}}
    
    item = "Kino" if BOT_TYPE == "kino" else "Dastur"
    db["movies"][code] = {{
        "file_id": file_id,
        "file_type": file_type,
        "caption": caption,
        "added_by": message.from_user.id,
        "added_at": str(datetime.now()),
        "message_id": message.message_id,
        "chat_id": message.chat.id
    }}
    save_db(db)
    await state.clear()
    
    await message.answer(
        f"✅ {item} muvaffaqiyatli qo\'shildi!\\n\\n"
        f"🔑 Kod: {code}\\n"
        f"📁 Tur: {file_type}\\n\\n"
        f"Foydalanuvchilar endi {code} kodini yozib, bu {item.lower()}ni olishadi!",
        reply_markup=await admin_keyboard()
    )

async def admin_keyboard():
    item_name = "Kino" if BOT_TYPE == "kino" else "Dastur"
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=f"➕ {item_name} qo\'shish"), KeyboardButton(text=f"❌ {item_name} o\'chirish")],
        [KeyboardButton(text="🚫 Foydalanuvchi bloklash"), KeyboardButton(text="✅ Blokdan chiqarish")],
        [KeyboardButton(text="👑 Admin qo\'shish"), KeyboardButton(text="📢 Reklama yuborish")],
        [KeyboardButton(text="📡 Kanal qo\'shish"), KeyboardButton(text="📊 Statistika")],
        [KeyboardButton(text="🔙 Yopish")]
    ], resize_keyboard=True)

@router.message(F.text.in_(["❌ Kino o'chirish", "❌ Dastur o'chirish"]))
async def delete_movie_start(message: Message, state: FSMContext):
    db = load_db()
    if not is_admin(message.from_user.id, db):
        return
    await state.set_state(AdminStates.wait_delete_code)
    item = "kino" if BOT_TYPE == "kino" else "dastur"
    await message.answer(
        f"🗑 O\'chirmoqchi bo\'lgan {item} kodini kiriting:",
        reply_markup=ReplyKeyboardRemove()
    )

@router.message(AdminStates.wait_delete_code)
async def delete_movie_confirm(message: Message, state: FSMContext):
    db = load_db()
    code = message.text.strip()
    item = "Kino" if BOT_TYPE == "kino" else "Dastur"
    
    if code in db.get("movies", {{}}):
        del db["movies"][code]
        save_db(db)
        await message.answer(f"✅ {code} kodli {item.lower()} o\'chirildi!", reply_markup=await admin_keyboard())
    else:
        await message.answer(f"❌ {code} kodli {item.lower()} topilmadi!", reply_markup=await admin_keyboard())
    await state.clear()

@router.message(F.text == "🚫 Foydalanuvchi bloklash")
async def block_user_start(message: Message, state: FSMContext):
    db = load_db()
    if not is_admin(message.from_user.id, db):
        return
    await state.set_state(AdminStates.wait_block_id)
    await message.answer("👤 Bloklash uchun foydalanuvchi ID sini kiriting:", reply_markup=ReplyKeyboardRemove())

@router.message(AdminStates.wait_block_id)
async def block_user(message: Message, state: FSMContext):
    db = load_db()
    try:
        uid = int(message.text.strip())
        if uid not in db["blocked"]:
            db["blocked"].append(uid)
            save_db(db)
            await message.answer(f"✅ {uid} ID li foydalanuvchi bloklandi!", reply_markup=await admin_keyboard())
        else:
            await message.answer(f"⚠️ Bu foydalanuvchi allaqachon bloklangan!", reply_markup=await admin_keyboard())
    except ValueError:
        await message.answer("❌ Noto\'g\'ri ID!", reply_markup=await admin_keyboard())
    await state.clear()

@router.message(F.text == "✅ Blokdan chiqarish")
async def unblock_user_start(message: Message, state: FSMContext):
    db = load_db()
    if not is_admin(message.from_user.id, db):
        return
    await state.set_state(AdminStates.wait_unblock_id)
    await message.answer("👤 Blokdan chiqarish uchun foydalanuvchi ID sini kiriting:", reply_markup=ReplyKeyboardRemove())

@router.message(AdminStates.wait_unblock_id)
async def unblock_user(message: Message, state: FSMContext):
    db = load_db()
    try:
        uid = int(message.text.strip())
        if uid in db["blocked"]:
            db["blocked"].remove(uid)
            save_db(db)
            await message.answer(f"✅ {uid} ID li foydalanuvchi blokdan chiqarildi!", reply_markup=await admin_keyboard())
        else:
            await message.answer(f"⚠️ Bu foydalanuvchi bloklangan emas!", reply_markup=await admin_keyboard())
    except ValueError:
        await message.answer("❌ Noto\'g\'ri ID!", reply_markup=await admin_keyboard())
    await state.clear()

@router.message(F.text == "👑 Admin qo'shish")
async def add_admin_start(message: Message, state: FSMContext):
    db = load_db()
    if not is_admin(message.from_user.id, db):
        return
    await state.set_state(AdminStates.wait_add_admin)
    await message.answer("👤 Yangi admin ID sini kiriting:", reply_markup=ReplyKeyboardRemove())

@router.message(AdminStates.wait_add_admin)
async def add_admin(message: Message, state: FSMContext):
    db = load_db()
    try:
        uid = int(message.text.strip())
        if uid not in db["admins"]:
            db["admins"].append(uid)
            save_db(db)
            await message.answer(f"✅ {uid} ID li foydalanuvchi admin bo\'ldi!", reply_markup=await admin_keyboard())
        else:
            await message.answer(f"⚠️ Bu foydalanuvchi allaqachon admin!", reply_markup=await admin_keyboard())
    except ValueError:
        await message.answer("❌ Noto\'g\'ri ID!", reply_markup=await admin_keyboard())
    await state.clear()

@router.message(F.text == "📢 Reklama yuborish")
async def broadcast_start(message: Message, state: FSMContext):
    db = load_db()
    if not is_admin(message.from_user.id, db):
        return
    await state.set_state(AdminStates.wait_broadcast)
    await message.answer(
        "📢 Reklama xabarini yuboring:\\n\\n"
        "Matn, rasm, video yoki hujjat yuborishingiz mumkin.",
        reply_markup=ReplyKeyboardRemove()
    )

@router.message(AdminStates.wait_broadcast)
async def broadcast_send(message: Message, state: FSMContext):
    db = load_db()
    users = db.get("users", {{}})
    sent = 0
    failed = 0
    
    status_msg = await message.answer(f"⏳ Yuborilmoqda... 0/{len(users)}")
    
    for i, uid_str in enumerate(users.keys()):
        try:
            uid = int(uid_str)
            await message.copy_to(uid)
            sent += 1
        except Exception:
            failed += 1
        
        if (i + 1) % 20 == 0:
            try:
                await status_msg.edit_text(f"⏳ Yuborilmoqda... {{i+1}}/{len(users)}")
            except Exception:
                pass
        await asyncio.sleep(0.05)
    
    await status_msg.edit_text(
        f"✅ Reklama yuborish yakunlandi!\\n\\n"
        f"✉️ Muvaffaqiyatli: {{sent}}\\n"
        f"❌ Xato: {{failed}}"
    )
    await state.clear()
    await message.answer("Admin panel:", reply_markup=await admin_keyboard())

@router.message(F.text == "📡 Kanal qo'shish")
async def add_channel_start(message: Message, state: FSMContext):
    db = load_db()
    if not is_admin(message.from_user.id, db):
        return
    await state.set_state(AdminStates.wait_channel)
    await message.answer(
        "📡 Kanal username yoki ID sini kiriting:\\n\\n"
        "Masalan: @mening_kanalim yoki -1001234567890\\n\\n"
        "⚠️ Botni kanalga admin qiling!",
        reply_markup=ReplyKeyboardRemove()
    )

@router.message(AdminStates.wait_channel)
async def add_channel(message: Message, state: FSMContext):
    db = load_db()
    ch = message.text.strip()
    if ch not in db["channels"]:
        db["channels"].append(ch)
        save_db(db)
        await message.answer(f"✅ {ch} kanali majburiy obunaga qo\'shildi!", reply_markup=await admin_keyboard())
    else:
        await message.answer(f"⚠️ Bu kanal allaqachon qo\'shilgan!", reply_markup=await admin_keyboard())
    await state.clear()

@router.message(F.text == "📊 Statistika")
async def stats(message: Message):
    db = load_db()
    if not is_admin(message.from_user.id, db):
        return
    item = "Kinolar" if BOT_TYPE == "kino" else "Dasturlar"
    await message.answer(
        f"📊 Bot Statistikasi:\\n\\n"
        f"👥 Jami foydalanuvchilar: {{len(db.get(\'users\', {{}}))}}\\n"
        f"🎬 {item}: {{len(db.get(\'movies\', {{}}))}}\\n"
        f"🚫 Bloklangan: {{len(db.get(\'blocked\', []))}}\\n"
        f"👑 Adminlar: {{len(db.get(\'admins\', []))}}\\n"
        f"📡 Kanallar: {{len(db.get(\'channels\', []))}}",
        reply_markup=await admin_keyboard()
    )

@router.message(F.text == "🔙 Yopish")
async def close_admin(message: Message):
    await message.answer("🔙 Admin panel yopildi.", reply_markup=ReplyKeyboardRemove())

@router.message(F.text & ~F.text.startswith("/"))
async def handle_code(message: Message):
    db = load_db()
    uid = message.from_user.id
    
    if is_blocked(uid, db):
        await message.answer("❌ Siz botdan bloklangansiz.")
        return
    
    if is_admin(uid, db) and message.text in [
        "➕ Kino qo\'shish", "➕ Dastur qo\'shish", "❌ Kino o\'chirish",
        "❌ Dastur o\'chirish", "🚫 Foydalanuvchi bloklash", "✅ Blokdan chiqarish",
        "👑 Admin qo\'shish", "📢 Reklama yuborish", "📡 Kanal qo\'shish",
        "📊 Statistika", "🔙 Yopish"
    ]:
        return
    
    register_user(uid, message.from_user.username or "", db)
    
    channels = db.get("channels", [])
    if channels:
        not_sub = await check_subscription(message.bot, uid, channels)
        if not_sub:
            await message.answer(
                "⚠️ Avval kanallarga obuna bo\'ling:",
                reply_markup=subscription_keyboard(not_sub)
            )
            return
    
    code = message.text.strip()
    movies = db.get("movies", {{}})
    
    if code not in movies:
        item = "kino" if BOT_TYPE == "kino" else "dastur"
        await message.answer(
            f"❌ {code} kodli {item} topilmadi!\\n\\n"
            f"🔍 Kodni to\'g\'ri kiritganingizni tekshiring."
        )
        return
    
    movie = movies[code]
    file_id = movie["file_id"]
    file_type = movie["file_type"]
    
    item_icon = "🎬" if BOT_TYPE == "kino" else "💾"
    item_name = "Kino" if BOT_TYPE == "kino" else "Dastur"
    share_text = f"Bu {'kinoni' if BOT_TYPE == 'kino' else 'dasturni'} do\'stlaringiz bilan ulashing! Kod: {code}"
    
    bot_username = (await message.bot.get_me()).username
    share_url = f"https://t.me/{{bot_username}}?start={{code}}"
    
    share_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text=f"{'🎬' if BOT_TYPE == 'kino' else '💾'} Do\'stlarga ulashish",
            url=f"https://t.me/share/url?url={{share_url}}&text={{share_text}}"
        )
    ]])
    
    caption_text = movie.get("caption", "") or f"{item_icon} {item_name} | Kod: {code}"
    
    try:
        if file_type == "video":
            await message.bot.send_video(
                uid, file_id,
                caption=caption_text,
                reply_markup=share_kb,
                protect_content=True
            )
        elif file_type == "document":
            await message.bot.send_document(
                uid, file_id,
                caption=caption_text,
                reply_markup=share_kb,
                protect_content=True
            )
        elif file_type == "photo":
            await message.bot.send_photo(
                uid, file_id,
                caption=caption_text,
                reply_markup=share_kb,
                protect_content=True
            )
        elif file_type == "audio":
            await message.bot.send_audio(
                uid, file_id,
                caption=caption_text,
                reply_markup=share_kb,
                protect_content=True
            )
    except Exception as e:
        logger.error(f"Fayl yuborishda xato: {{e}}")
        await message.answer(f"❌ Faylni yuborishda xato yuz berdi. Keyinroq urinib ko\'ring.")

async def main():
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    
    await bot.set_my_commands([
        BotCommand(command="start", description="Botni boshlash"),
        BotCommand(command="admin", description="Admin panel"),
    ])
    
    logger.info(f"{{\'Kino\' if BOT_TYPE == \'kino\' else \'Dasturlar\'}} bot ishga tushdi!")
    await dp.start_polling(bot, skip_updates=True)

if __name__ == "__main__":
    asyncio.run(main())
'''

# ═══════════════════════════════════════════════════════════════
#               BUILDER BOT - STATES
# ═══════════════════════════════════════════════════════════════

class BuilderStates(StatesGroup):
    wait_bot_token = State()
    wait_delete_bot = State()
    wait_add_admin_id = State()
    wait_add_pro_id = State()
    wait_block_id = State()
    wait_unblock_id = State()


# ═══════════════════════════════════════════════════════════════
#               BUILDER BOT - YORDAMCHI FUNKSIYALAR
# ═══════════════════════════════════════════════════════════════

def is_builder_admin(user_id: int) -> bool:
    db = get_builder_db()
    return user_id in db.get("admins", [])


def is_pro_user(user_id: int) -> bool:
    db = get_builder_db()
    uid = str(user_id)
    user = db.get("users", {}).get(uid, {})
    return user.get("is_pro", False)


def is_builder_blocked(user_id: int) -> bool:
    db = get_builder_db()
    return user_id in db.get("blocked", [])


def can_create_bot(user_id: int) -> tuple[bool, str]:
    """(ruxsat, sabab) qaytaradi"""
    db = get_builder_db()
    uid = str(user_id)
    user = db.get("users", {}).get(uid, {})
    
    if user.get("is_pro", False):
        return True, "pro"
    
    bots = db.get("bots", {})
    user_bots = [b for b in bots.values() if b.get("owner_id") == user_id]
    
    if not user_bots:
        return True, "first"
    
    latest_bot = max(user_bots, key=lambda x: x.get("created_at", 0))
    created_at = latest_bot.get("created_at", 0)
    elapsed = time.time() - created_at
    
    if elapsed >= 86400:  # 24 soat
        return True, "expired"
    
    remaining = int(86400 - elapsed)
    hours = remaining // 3600
    minutes = (remaining % 3600) // 60
    return False, f"{hours} soat {minutes} daqiqa"


def register_builder_user(user_id: int, username: str, referral_by: Optional[int] = None):
    db = get_builder_db()
    uid = str(user_id)
    
    if uid not in db["users"]:
        db["users"][uid] = {
            "id": user_id,
            "username": username or "",
            "is_pro": False,
            "referrals": [],
            "referred_by": referral_by,
            "joined": datetime.now().isoformat()
        }
        
        # Referal berganinga bonusi
        if referral_by:
            ref_uid = str(referral_by)
            if ref_uid in db["users"]:
                if "referrals" not in db["users"][ref_uid]:
                    db["users"][ref_uid]["referrals"] = []
                if user_id not in db["users"][ref_uid]["referrals"]:
                    db["users"][ref_uid]["referrals"].append(user_id)
                    ref_count = len(db["users"][ref_uid]["referrals"])
                    if ref_count >= 5 and not db["users"][ref_uid].get("is_pro"):
                        db["users"][ref_uid]["is_pro"] = True
        
        save_builder_db(db)


def get_user_bots(user_id: int) -> list:
    db = get_builder_db()
    return [b for b in db.get("bots", {}).values() if b.get("owner_id") == user_id]


def generate_bot_file(token: str, bot_type: str) -> str:
    """Bot faylini yaratib, yo'lini qaytaradi"""
    token_hash = hash_token(token)
    
    prefix = str(KINO_DB_PREFIX) if bot_type == "kino" else str(DASTUR_DB_PREFIX)
    data_file = prefix + token_hash + ".json"
    type_upper = "KINO" if bot_type == "kino" else "DASTURLAR"
    
    code = CHILD_BOT_CODE_TEMPLATE.replace("{TOKEN}", token)
    code = code.replace("{BOT_TYPE}", bot_type)
    code = code.replace("{BOT_TYPE_UPPER}", type_upper)
    code = code.replace("{DATA_FILE}", data_file)
    
    filename = DATA_DIR / f"bot_{bot_type}_{token_hash}.py"
    with open(filename, "w", encoding="utf-8") as f:
        f.write(code)
    
    return str(filename)


# ═══════════════════════════════════════════════════════════════
#               BUILDER BOT - ROUTER
# ═══════════════════════════════════════════════════════════════

builder_router = Router()

BUILDER_MAIN_KB = ReplyKeyboardMarkup(keyboard=[
    [KeyboardButton(text="🤖 Bot yaratish"), KeyboardButton(text="📋 Mening botlarim")],
    [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="🔗 Referal link")],
    [KeyboardButton(text="❓ Yordam")]
], resize_keyboard=True)

BUILDER_ADMIN_KB = ReplyKeyboardMarkup(keyboard=[
    [KeyboardButton(text="👑 Admin panel")],
    [KeyboardButton(text="🤖 Bot yaratish"), KeyboardButton(text="📋 Mening botlarim")],
    [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="🔗 Referal link")],
    [KeyboardButton(text="❓ Yordam")]
], resize_keyboard=True)


def get_main_kb(user_id: int):
    if is_builder_admin(user_id):
        return BUILDER_ADMIN_KB
    return BUILDER_MAIN_KB


@builder_router.message(CommandStart())
async def builder_start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    username = message.from_user.username or ""
    
    # Referal tekshirish
    referral_by = None
    args = message.text.split()
    if len(args) > 1 and args[1].startswith("ref_"):
        try:
            referral_by = int(args[1][4:])
            if referral_by == uid:
                referral_by = None
        except ValueError:
            pass
    
    if is_builder_blocked(uid):
        await message.answer("❌ Siz botdan bloklangansiz!")
        return
    
    register_builder_user(uid, username, referral_by)
    
    is_pro = is_pro_user(uid)
    pro_badge = "💎 PRO" if is_pro else "🆓 Bepul"
    
    await message.answer(
        f"╔═══════════════════════════════════════╗\n"
        f"║       🏗 BOT BUILDER ga xush kelibsiz!  ║\n"
        f"╚═══════════════════════════════════════╝\n\n"
        f"Salom, {message.from_user.first_name}! 👋\n\n"
        f"🎯 Sizning statusingiz: {pro_badge}\n\n"
        f"📦 Men yordamida siz o'z botingizni yaratishingiz mumkin:\n"
        f"🎬 Kino bot — foydalanuvchilarga kod orqali kino yuboradi\n"
        f"💻 Dasturlar bot — dasturlarni kod orqali tarqatadi\n\n"
        f"{'💎 Siz PRO foydalanuvchisiz — botingiz hech qachon o\'chmaydi!' if is_pro else '⏰ Oddiy foydalanuvchi: 1 ta bot, 24 soatda bir marta qayta ishga tushadi'}\n\n"
        f"⬇️ Quyidan boshlang:",
        reply_markup=get_main_kb(uid)
    )


@builder_router.message(F.text == "🤖 Bot yaratish")
async def create_bot_start(message: Message, state: FSMContext):
    uid = message.from_user.id
    if is_builder_blocked(uid):
        return
    
    can, reason = can_create_bot(uid)
    if not can:
        db = get_builder_db()
        bot_info = get_user_bots(uid)
        bot_name = bot_info[0].get("bot_name", "Botingiz") if bot_info else "Botingiz"
        await message.answer(
            f"⏰ Siz allaqachon bot yaratgansiz!\n\n"
            f"🤖 {bot_name} ishlayapti\n\n"
            f"⏳ Yangi bot yaratish uchun: {reason} kutish kerak\n\n"
            f"💎 PRO obuna olish uchun 5 do'stingizni referal link orqali taklif qiling!"
        )
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎬 Kino bot", callback_data="create_kino")],
        [InlineKeyboardButton(text="💻 Dasturlar bot", callback_data="create_dastur")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel")]
    ])
    
    await message.answer(
        "╔══════════════════════════╗\n"
        "║  🤖 BOT TURINI TANLANG  ║\n"
        "╚══════════════════════════╝\n\n"
        "🎬 Kino bot:\n"
        "   • Foydalanuvchilarga kod orqali kino yuboradi\n"
        "   • Admin panel bor\n"
        "   • Majburiy kanal qo'llab-quvvatlanadi\n\n"
        "💻 Dasturlar bot:\n"
        "   • Dasturlarni kod orqali tarqatadi\n"
        "   • Xuddi kino bot, shunchaki dastur uchun\n\n"
        "Qaysi turni xohlaysiz?",
        reply_markup=keyboard
    )


@builder_router.callback_query(F.data.in_(["create_kino", "create_dastur"]))
async def choose_bot_type(callback: CallbackQuery, state: FSMContext):
    bot_type = "kino" if callback.data == "create_kino" else "dastur"
    await state.update_data(bot_type=bot_type)
    await state.set_state(BuilderStates.wait_bot_token)
    
    type_name = "Kino" if bot_type == "kino" else "Dasturlar"
    
    await callback.message.edit_text(
        f"✅ {type_name} bot tanlandi!\n\n"
        f"╔══════════════════════════════════╗\n"
        f"║  🔑 BOT TOKENINI KIRITING       ║\n"
        f"╚══════════════════════════════════╝\n\n"
        f"📖 Token olish uchun:\n"
        f"1️⃣ @BotFather ga boring\n"
        f"2️⃣ /newbot buyrug'ini yuboring\n"
        f"3️⃣ Bot nomini kiriting\n"
        f"4️⃣ Bot username ni kiriting\n"
        f"5️⃣ BotFather sizga token beradi\n\n"
        f"🔑 Tokenni pastga yuboring:\n"
        f"Format: 1234567890:AABBccDD...\n\n"
        f"❌ Bekor qilish uchun /cancel yozing"
    )


@builder_router.message(Command("cancel"))
async def cancel_state(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Bekor qilindi.", reply_markup=get_main_kb(message.from_user.id))


@builder_router.callback_query(F.data == "cancel")
async def cancel_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Bekor qilindi.")


@builder_router.message(BuilderStates.wait_bot_token)
async def process_token(message: Message, state: FSMContext):
    token = message.text.strip()
    
    if not token.count(":") == 1 or len(token) < 40:
        await message.answer(
            "❌ Noto'g'ri token format!\n\n"
            "✅ To'g'ri format: 1234567890:AABBccDDEEff...\n\n"
            "🔑 @BotFather dan to'g'ri tokenni oling."
        )
        return
    
    # Token tekshirish
    status_msg = await message.answer("⏳ Token tekshirilmoqda...")
    
    try:
        test_bot = Bot(token=token)
        bot_info = await test_bot.get_me()
        await test_bot.session.close()
        
        data = await state.get_data()
        bot_type = data.get("bot_type", "kino")
        uid = message.from_user.id
        token_hash = hash_token(token)
        
        db = get_builder_db()
        
        # Eski botlarni o'chirish (limit uchun)
        if not is_pro_user(uid):
            user_bots = get_user_bots(uid)
            for old_bot in user_bots:
                old_hash = old_bot.get("token_hash")
                if old_hash and old_hash in db["bots"]:
                    del db["bots"][old_hash]
        
        # Faylni yaratish
        bot_file = generate_bot_file(token, bot_type)
        
        # DB ga saqlash
        db["bots"][token_hash] = {
            "token_hash": token_hash,
            "token": token,
            "bot_type": bot_type,
            "bot_username": bot_info.username,
            "bot_name": bot_info.first_name,
            "owner_id": uid,
            "created_at": time.time(),
            "file_path": bot_file
        }
        
        # Child DB ga admin qo'shish
        child_db, child_fpath = get_child_db(token_hash, bot_type)
        if uid not in child_db["admins"]:
            child_db["admins"].append(uid)
        save_child_db(child_db, child_fpath)
        
        save_builder_db(db)
        await state.clear()
        
        type_name = "Kino" if bot_type == "kino" else "Dasturlar"
        
        await status_msg.edit_text(
            f"╔══════════════════════════════════╗\n"
            f"║  ✅ BOT MUVAFFAQIYATLI YARATILDI ║\n"
            f"╚══════════════════════════════════╝\n\n"
            f"🤖 Bot: @{bot_info.username}\n"
            f"📛 Nom: {bot_info.first_name}\n"
            f"🏷 Tur: {type_name} bot\n\n"
            f"╔══════════════════════════════════╗\n"
            f"║  📋 KEYINGI QADAMLAR            ║\n"
            f"╚══════════════════════════════════╝\n\n"
            f"1️⃣ Bot faylini yuklab oling (pastdagi tugma)\n"
            f"2️⃣ Railway.app da yangi loyiha oching\n"
            f"3️⃣ Faylni yuklang\n"
            f"4️⃣ requirements.txt qo'shing\n"
            f"5️⃣ Deploy tugmasini bosing\n\n"
            f"📢 Bot @{bot_info.username} ga o'tib /admin yozing!"
        )
        
        # Bot faylini yuborish
        with open(bot_file, "rb") as f:
            await message.answer_document(
                f,
                filename=f"bot_{bot_type}_{token_hash[:6]}.py",
                caption=f"✅ @{bot_info.username} bot fayli\n\n"
                        f"📦 requirements.txt uchun:\n"
                        f"<code>aiogram==3.13.0\naiofiles\npython-dotenv</code>",
                parse_mode=ParseMode.HTML
            )
        
    except Exception as e:
        await status_msg.edit_text(
            f"❌ Token noto'g'ri yoki bot allaqachon ishlatilgan!\n\n"
            f"🔍 Xato: {str(e)[:100]}\n\n"
            f"✅ To'g'ri, yangi token kiriting:"
        )


@builder_router.message(F.text == "📋 Mening botlarim")
async def my_bots(message: Message):
    uid = message.from_user.id
    if is_builder_blocked(uid):
        return
    
    user_bots = get_user_bots(uid)
    
    if not user_bots:
        await message.answer(
            "📭 Sizda hali bot yo'q!\n\n"
            "🤖 Yangi bot yaratish uchun '🤖 Bot yaratish' tugmasini bosing."
        )
        return
    
    text = "╔══════════════════════════╗\n║  📋 MENING BOTLARIM    ║\n╚══════════════════════════╝\n\n"
    
    buttons = []
    for bot_data in user_bots:
        bot_username = bot_data.get("bot_username", "Noma'lum")
        bot_type = bot_data.get("bot_type", "?")
        created_at = bot_data.get("created_at", 0)
        type_icon = "🎬" if bot_type == "kino" else "💻"
        
        created_dt = datetime.fromtimestamp(created_at).strftime("%d.%m.%Y %H:%M")
        
        can, reason = can_create_bot(uid)
        if is_pro_user(uid):
            status = "💎 PRO — doim ishlaydi"
        elif can:
            status = "✅ Yangi bot yaratish mumkin"
        else:
            status = f"⏳ {reason} kutish kerak"
        
        text += (
            f"{type_icon} @{bot_username}\n"
            f"📅 Yaratilgan: {created_dt}\n"
            f"📊 Status: {status}\n\n"
        )
        
        buttons.append([
            InlineKeyboardButton(
                text=f"🗑 @{bot_username} ni o'chirish",
                callback_data=f"delete_bot_{bot_data.get('token_hash')}"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text=f"📥 @{bot_username} faylini yuklab olish",
                callback_data=f"download_bot_{bot_data.get('token_hash')}"
            )
        ])
    
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons) if buttons else None)


@builder_router.callback_query(F.data.startswith("delete_bot_"))
async def delete_bot(callback: CallbackQuery):
    uid = callback.from_user.id
    token_hash = callback.data.replace("delete_bot_", "")
    
    db = get_builder_db()
    
    if token_hash not in db["bots"]:
        await callback.answer("❌ Bot topilmadi!", show_alert=True)
        return
    
    bot_data = db["bots"][token_hash]
    if bot_data.get("owner_id") != uid and not is_builder_admin(uid):
        await callback.answer("❌ Bu sizning botingiz emas!", show_alert=True)
        return
    
    bot_username = bot_data.get("bot_username", "Noma'lum")
    del db["bots"][token_hash]
    save_builder_db(db)
    
    await callback.message.edit_text(
        f"✅ @{bot_username} boti o'chirildi!\n\n"
        f"🤖 Yangi bot yaratish uchun '🤖 Bot yaratish' tugmasini bosing."
    )


@builder_router.callback_query(F.data.startswith("download_bot_"))
async def download_bot(callback: CallbackQuery):
    uid = callback.from_user.id
    token_hash = callback.data.replace("download_bot_", "")
    
    db = get_builder_db()
    
    if token_hash not in db["bots"]:
        await callback.answer("❌ Bot topilmadi!", show_alert=True)
        return
    
    bot_data = db["bots"][token_hash]
    if bot_data.get("owner_id") != uid and not is_builder_admin(uid):
        await callback.answer("❌ Bu sizning botingiz emas!", show_alert=True)
        return
    
    file_path = bot_data.get("file_path")
    bot_username = bot_data.get("bot_username", "bot")
    bot_type = bot_data.get("bot_type", "kino")
    
    if not file_path or not Path(file_path).exists():
        # Qayta yaratish
        token = bot_data.get("token")
        if token:
            file_path = generate_bot_file(token, bot_type)
            db["bots"][token_hash]["file_path"] = file_path
            save_builder_db(db)
        else:
            await callback.answer("❌ Fayl topilmadi!", show_alert=True)
            return
    
    await callback.answer("📥 Fayl yuborilmoqda...")
    with open(file_path, "rb") as f:
        await callback.message.answer_document(
            f,
            filename=f"bot_{bot_username}.py",
            caption=f"📥 @{bot_username} bot fayli\n\n"
                    f"📦 requirements.txt:\n"
                    f"<code>aiogram==3.13.0\naiofiles\npython-dotenv</code>",
            parse_mode=ParseMode.HTML
        )


@builder_router.message(F.text == "👤 Profilim")
async def profile(message: Message):
    uid = message.from_user.id
    if is_builder_blocked(uid):
        return
    
    db = get_builder_db()
    user = db.get("users", {}).get(str(uid), {})
    
    is_pro = user.get("is_pro", False)
    referrals = user.get("referrals", [])
    referral_count = len(referrals)
    user_bots = get_user_bots(uid)
    
    status_text = "💎 PRO — botingiz hech qachon o'chmaydi!" if is_pro else f"🆓 Oddiy foydalanuvchi"
    
    can, reason = can_create_bot(uid)
    limit_text = "✅ Bot yaratish mumkin" if can else f"⏳ {reason} kutish kerak"
    
    await message.answer(
        f"╔══════════════════════════╗\n"
        f"║  👤 PROFILIM            ║\n"
        f"╚══════════════════════════╝\n\n"
        f"🆔 ID: {uid}\n"
        f"👤 Username: @{message.from_user.username or 'Yo\'q'}\n"
        f"📛 Ism: {message.from_user.first_name}\n\n"
        f"🏆 Status: {status_text}\n"
        f"🤖 Botlar: {len(user_bots)} ta\n"
        f"👥 Referallar: {referral_count}/5\n"
        f"⏰ Limit: {limit_text}\n\n"
        f"{'✅ PRO ga ega siz — siz barchani taklif qilgansiz!' if is_pro else f'💡 5 ta do\'st taklif qilib PRO oling! ({referral_count}/5)'}"
    )


@builder_router.message(F.text == "🔗 Referal link")
async def referral_link(message: Message):
    uid = message.from_user.id
    if is_builder_blocked(uid):
        return
    
    db = get_builder_db()
    user = db.get("users", {}).get(str(uid), {})
    referrals = user.get("referrals", [])
    referral_count = len(referrals)
    
    bot_info = await message.bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{uid}"
    
    is_pro = is_pro_user(uid)
    
    await message.answer(
        f"╔══════════════════════════════╗\n"
        f"║  🔗 REFERAL TIZIMI          ║\n"
        f"╚══════════════════════════════╝\n\n"
        f"👥 Sizning referallar: {referral_count}/5\n\n"
        f"🔗 Sizning havolangiz:\n"
        f"<code>{ref_link}</code>\n\n"
        f"{'🎊 Tabriklaymiz! Siz allaqachon PRO dasiz!' if is_pro else '💡 5 do\\'stingiz ushbu havola orqali botga start bossa, siz PRO bo\\'lasiz!'}\n\n"
        f"💎 PRO afzalliklari:\n"
        f"• Botingiz hech qachon o'chmaydi\n"
        f"• Limit yo'q\n"
        f"• Ustuvor qo'llab-quvvatlash",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="📤 Do'stlarga ulashish",
                url=f"https://t.me/share/url?url={ref_link}&text=🤖 Shu bot orqali o'z botingizni bepul yarating!"
            )
        ]])
    )


@builder_router.message(F.text == "❓ Yordam")
async def help_cmd(message: Message):
    await message.answer(
        "╔══════════════════════════════════╗\n"
        "║  ❓ YORDAM                       ║\n"
        "╚══════════════════════════════════╝\n\n"
        "🤖 Bu bot orqali siz Telegram boti yaratishingiz mumkin!\n\n"
        "📌 Qanday ishlaydi:\n"
        "1️⃣ '🤖 Bot yaratish' tugmasini bosing\n"
        "2️⃣ Bot turini tanlang (Kino yoki Dasturlar)\n"
        "3️⃣ @BotFather dan token oling\n"
        "4️⃣ Tokenni botga yuboring\n"
        "5️⃣ Tayyor faylni Railway ga deploy qiling\n\n"
        "⏰ Limitlar:\n"
        "🆓 Oddiy foydalanuvchi: 1 bot, 24 soatda\n"
        "💎 PRO: Cheksiz, hech qachon o'chmaydi\n\n"
        "💎 PRO olish:\n"
        "👥 5 do'stingizni referal orqali taklif qiling!\n\n"
        "📞 Yordam kerakmi? Admin bilan bog'laning."
    )


# ═══════════════════════════════════════════════════════════════
#               BUILDER BOT - ADMIN PANEL
# ═══════════════════════════════════════════════════════════════

BUILDER_ADMIN_PANEL_KB = ReplyKeyboardMarkup(keyboard=[
    [KeyboardButton(text="👥 Foydalanuvchilar"), KeyboardButton(text="🤖 Barcha botlar")],
    [KeyboardButton(text="➕ Pro foydalanuvchi qo'shish"), KeyboardButton(text="👑 Admin qo'shish")],
    [KeyboardButton(text="🚫 Bloklash"), KeyboardButton(text="✅ Blokdan chiqarish")],
    [KeyboardButton(text="📊 Statistika"), KeyboardButton(text="🔙 Asosiy menyu")]
], resize_keyboard=True)


@builder_router.message(F.text == "👑 Admin panel")
async def admin_panel(message: Message):
    uid = message.from_user.id
    if not is_builder_admin(uid):
        await message.answer("❌ Sizda admin huquqi yo'q!")
        return
    
    db = get_builder_db()
    await message.answer(
        "╔══════════════════════════════╗\n"
        "║  👑 ADMIN PANEL             ║\n"
        "╚══════════════════════════════╝\n\n"
        f"👥 Foydalanuvchilar: {len(db.get('users', {}))}\n"
        f"🤖 Botlar: {len(db.get('bots', {}))}\n"
        f"🚫 Bloklangan: {len(db.get('blocked', []))}\n"
        f"👑 Adminlar: {len(db.get('admins', []))}\n\n"
        "Kerakli bo'limni tanlang:",
        reply_markup=BUILDER_ADMIN_PANEL_KB
    )


@builder_router.message(F.text == "📊 Statistika")
async def builder_stats(message: Message):
    if not is_builder_admin(message.from_user.id):
        return
    
    db = get_builder_db()
    users = db.get("users", {})
    pro_count = sum(1 for u in users.values() if u.get("is_pro", False))
    
    await message.answer(
        f"📊 Builder Bot Statistikasi:\n\n"
        f"👥 Jami foydalanuvchilar: {len(users)}\n"
        f"💎 PRO foydalanuvchilar: {pro_count}\n"
        f"🆓 Oddiy foydalanuvchilar: {len(users) - pro_count}\n"
        f"🤖 Jami botlar: {len(db.get('bots', {}))}\n"
        f"🚫 Bloklangan: {len(db.get('blocked', []))}\n"
        f"👑 Adminlar: {len(db.get('admins', []))}"
    )


@builder_router.message(F.text == "👥 Foydalanuvchilar")
async def list_users(message: Message):
    if not is_builder_admin(message.from_user.id):
        return
    
    db = get_builder_db()
    users = db.get("users", {})
    
    if not users:
        await message.answer("Foydalanuvchilar yo'q.")
        return
    
    text = "👥 Foydalanuvchilar ro'yxati:\n\n"
    for uid, u in list(users.items())[:30]:
        pro = "💎" if u.get("is_pro") else "🆓"
        blocked = "🚫" if int(uid) in db.get("blocked", []) else ""
        text += f"{pro}{blocked} {u.get('username', 'noname')} — ID: {uid}\n"
    
    if len(users) > 30:
        text += f"\n... va yana {len(users) - 30} ta"
    
    await message.answer(text)


@builder_router.message(F.text == "🤖 Barcha botlar")
async def list_all_bots(message: Message):
    if not is_builder_admin(message.from_user.id):
        return
    
    db = get_builder_db()
    bots = db.get("bots", {})
    
    if not bots:
        await message.answer("Botlar yo'q.")
        return
    
    text = "🤖 Barcha botlar:\n\n"
    for th, b in list(bots.items())[:20]:
        type_icon = "🎬" if b.get("bot_type") == "kino" else "💻"
        text += f"{type_icon} @{b.get('bot_username', '?')} — Egasi: {b.get('owner_id')}\n"
    
    await message.answer(text)


@builder_router.message(F.text == "➕ Pro foydalanuvchi qo'shish")
async def add_pro_start(message: Message, state: FSMContext):
    if not is_builder_admin(message.from_user.id):
        return
    await state.set_state(BuilderStates.wait_add_pro_id)
    await message.answer("👤 PRO qilmoqchi bo'lgan foydalanuvchi ID sini kiriting:", reply_markup=ReplyKeyboardRemove())


@builder_router.message(BuilderStates.wait_add_pro_id)
async def add_pro_user(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        db = get_builder_db()
        uid_str = str(uid)
        if uid_str not in db["users"]:
            db["users"][uid_str] = {"id": uid, "username": "", "is_pro": True, "referrals": [], "joined": datetime.now().isoformat()}
        else:
            db["users"][uid_str]["is_pro"] = True
        save_builder_db(db)
        await message.answer(f"✅ {uid} ID li foydalanuvchi PRO bo'ldi!", reply_markup=BUILDER_ADMIN_PANEL_KB)
        try:
            await message.bot.send_message(uid, "🎉 Tabriklaymiz! Sizga 💎 PRO obuna berildi!\nEndi botingiz hech qachon o'chmaydi!")
        except Exception:
            pass
    except ValueError:
        await message.answer("❌ Noto'g'ri ID!", reply_markup=BUILDER_ADMIN_PANEL_KB)
    await state.clear()


@builder_router.message(F.text == "👑 Admin qo'shish")
async def add_builder_admin_start(message: Message, state: FSMContext):
    if not is_builder_admin(message.from_user.id):
        return
    await state.set_state(BuilderStates.wait_add_admin_id)
    await message.answer("👤 Yangi admin ID sini kiriting:", reply_markup=ReplyKeyboardRemove())


@builder_router.message(BuilderStates.wait_add_admin_id)
async def add_builder_admin(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        db = get_builder_db()
        if uid not in db["admins"]:
            db["admins"].append(uid)
            save_builder_db(db)
            await message.answer(f"✅ {uid} admin bo'ldi!", reply_markup=BUILDER_ADMIN_PANEL_KB)
        else:
            await message.answer("⚠️ Allaqachon admin!", reply_markup=BUILDER_ADMIN_PANEL_KB)
    except ValueError:
        await message.answer("❌ Noto'g'ri ID!", reply_markup=BUILDER_ADMIN_PANEL_KB)
    await state.clear()


@builder_router.message(F.text == "🚫 Bloklash")
async def block_builder_start(message: Message, state: FSMContext):
    if not is_builder_admin(message.from_user.id):
        return
    await state.set_state(BuilderStates.wait_block_id)
    await message.answer("👤 Bloklash uchun foydalanuvchi ID:", reply_markup=ReplyKeyboardRemove())


@builder_router.message(BuilderStates.wait_block_id)
async def block_builder_user(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        db = get_builder_db()
        if uid not in db["blocked"]:
            db["blocked"].append(uid)
            save_builder_db(db)
            await message.answer(f"✅ {uid} bloklandi!", reply_markup=BUILDER_ADMIN_PANEL_KB)
        else:
            await message.answer("⚠️ Allaqachon bloklangan!", reply_markup=BUILDER_ADMIN_PANEL_KB)
    except ValueError:
        await message.answer("❌ Noto'g'ri ID!", reply_markup=BUILDER_ADMIN_PANEL_KB)
    await state.clear()


@builder_router.message(F.text == "✅ Blokdan chiqarish")
async def unblock_builder_start(message: Message, state: FSMContext):
    if not is_builder_admin(message.from_user.id):
        return
    await state.set_state(BuilderStates.wait_unblock_id)
    await message.answer("👤 Blokdan chiqarish uchun foydalanuvchi ID:", reply_markup=ReplyKeyboardRemove())


@builder_router.message(BuilderStates.wait_unblock_id)
async def unblock_builder_user(message: Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        db = get_builder_db()
        if uid in db["blocked"]:
            db["blocked"].remove(uid)
            save_builder_db(db)
            await message.answer(f"✅ {uid} blokdan chiqarildi!", reply_markup=BUILDER_ADMIN_PANEL_KB)
        else:
            await message.answer("⚠️ Bu foydalanuvchi bloklangan emas!", reply_markup=BUILDER_ADMIN_PANEL_KB)
    except ValueError:
        await message.answer("❌ Noto'g'ri ID!", reply_markup=BUILDER_ADMIN_PANEL_KB)
    await state.clear()


@builder_router.message(F.text == "🔙 Asosiy menyu")
async def back_to_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🔙 Asosiy menyu", reply_markup=get_main_kb(message.from_user.id))


# ═══════════════════════════════════════════════════════════════
#               ASOSIY ISHGA TUSHIRISH
# ═══════════════════════════════════════════════════════════════

async def main():
    builder_token = os.getenv("BUILDER_TOKEN")
    if not builder_token:
        logger.error("❌ BUILDER_TOKEN muhit o'zgaruvchisi topilmadi!")
        logger.error("Railway Variables ga BUILDER_TOKEN ni qo'shing!")
        return
    
    builder_bot = Bot(
        token=builder_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(builder_router)
    
    await builder_bot.set_my_commands([
        BotCommand(command="start", description="Botni boshlash"),
        BotCommand(command="cancel", description="Bekor qilish"),
    ])
    
    logger.info("🏗 Builder Bot muvaffaqiyatli ishga tushdi!")
    
    try:
        await dp.start_polling(builder_bot, skip_updates=True)
    finally:
        await builder_bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
