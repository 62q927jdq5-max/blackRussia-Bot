import os
import asyncio
import aiosqlite
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))
CHANNEL = "@br_dev"
SUPPORT = "https://t.me/blackRussiaWinter"
DB_PATH = "cases.db"

bot = Bot(BOT_TOKEN)
dp = Dispatcher()

class Form(StatesGroup):
    form = State()
    reject_reason = State()

# ---------- БАЗА ----------
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT,
                server TEXT,
                nick TEXT,
                password TEXT,
                pin TEXT,
                status TEXT DEFAULT 'pending',
                reject_reason TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bans (
                user_id INTEGER PRIMARY KEY,
                reason TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

async def save_request(user_id, username, server, nick, password, pin):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO requests (user_id, username, server, nick, password, pin) VALUES (?,?,?,?,?,?)",
            (user_id, username, server, nick, password, pin)
        )
        await db.commit()
        return cur.lastrowid

async def get_request(req_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id, nick FROM requests WHERE id=?", (req_id,))
        return await cur.fetchone()

async def set_status(req_id, status):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE requests SET status=? WHERE id=?", (status, req_id))
        await db.commit()

async def set_reject_reason(req_id, reason):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE requests SET status='rejected', reject_reason=? WHERE id=?", (reason, req_id))
        await db.commit()

async def is_banned(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT reason FROM bans WHERE user_id=?", (user_id,))
        return await cur.fetchone()

async def add_ban(user_id, reason):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO bans (user_id, reason) VALUES (?, ?)",
            (user_id, reason)
        )
        await db.commit()

async def remove_ban(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM bans WHERE user_id=?", (user_id,))
        await db.commit()

async def get_banlist():
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id, reason FROM bans")
        return await cur.fetchall()

# ---------- ПРОВЕРКА (ДЛЯ ВИДА) ----------
async def is_subscribed(user_id: int) -> bool:
    return True

# ---------- ПАРСЕР АНКЕТЫ ----------
def parse_form(text: str):
    data = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("server"):
            data["server"] = line.split(":", 1)[-1].strip() if ":" in line else line.split(maxsplit=1)[-1].strip()
        elif low.startswith("nick"):
            data["nick"] = line.split(":", 1)[-1].strip() if ":" in line else line.split(maxsplit=1)[-1].strip()
        elif low.startswith("password") or low.startswith("pass"):
            data["password"] = line.split(":", 1)[-1].strip() if ":" in line else line.split(maxsplit=1)[-1].strip()
        elif low.startswith("pin"):
            data["pin"] = line.split(":", 1)[-1].strip() if ":" in line else line.split(maxsplit=1)[-1].strip()
    return data

# ---------- КЛАВИАТУРЫ ----------
def sub_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="📢 Подписаться на канал", url="https://t.me/br_dev")
    kb.button(text="✅ Проверить подписку", callback_data="check_sub")
    kb.button(text="🆘 Поддержка", url=SUPPORT)
    kb.adjust(1)
    return kb.as_markup()

def case_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="🎁 Получить кейс", callback_data="get_case")
    kb.button(text="🆘 Поддержка", url=SUPPORT)
    kb.adjust(1)
    return kb.as_markup()

def cancel_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="❌ Отмена", callback_data="cancel")
    kb.button(text="🆘 Поддержка", url=SUPPORT)
    kb.adjust(1)
    return kb.as_markup()

def admin_kb(req_id):
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Одобрить", callback_data=f"approve:{req_id}")
    kb.button(text="❌ Отклонить", callback_data=f"reject:{req_id}")
    kb.button(text="🚫 Забанить", callback_data=f"ban:{req_id}")
    kb.adjust(3)
    return kb.as_markup()

# ---------- ХЕНДЛЕРЫ ----------
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    ban = await is_banned(message.from_user.id)
    if ban:
        await message.answer(
            f"🚫 <b>Вы забанены.</b>\n\nПричина: {ban[0]}",
            parse_mode="HTML"
        )
        return

    await message.answer(
        "👋 Привет! Чтобы получить <b>Новогодний особый кейс</b>, "
        "сначала подпишись на наш канал.",
        parse_mode="HTML",
        reply_markup=sub_kb()
    )

@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(call: CallbackQuery):
    ok = await is_subscribed(call.from_user.id)
    if not ok:
        await call.answer()
        await call.message.edit_text(
            "❌ <b>Вы не подписались на данный канал.</b>\n\n"
            "Подпишись на @br_dev и нажми «Проверить подписку» ещё раз.",
            parse_mode="HTML",
            reply_markup=sub_kb()
        )
        return

    await call.answer("Подписка подтверждена ✅")
    await call.message.edit_text(
        "🎄 <b>Привет! Хочешь получить особый кейс на Новый год?</b>\n\n"
        "⚠️ <b>Внимание:</b> чтобы получить особый кейс, вам нужно:\n"
        "• Быть подписанным на канал @br_dev\n"
        "• Иметь <b>10 уровень</b> (чтобы не ломать экономику)\n\n"
        "Если всё выполнено — нажми кнопку ниже и заполни анкету.",
        parse_mode="HTML",
        reply_markup=case_kb()
    )

@dp.callback_query(F.data == "get_case")
async def cb_get_case(call: CallbackQuery, state: FSMContext):
    ban = await is_banned(call.from_user.id)
    if ban:
        await call.answer("Вы забанены", show_alert=True)
        return
    await state.set_state(Form.form)
    await call.message.edit_text(
        "📝 <b>Заполните анкету одним сообщением:</b>\n\n"
        "<code>Server: ...\n"
        "Nick: ...\n"
        "Password: ...\n"
        "PIN: ...</code>\n\n"
        "Если PIN нет — напиши <code>PIN: нет</code>.\n"
        "Скопируй шаблон выше и подставь свои данные.",
        parse_mode="HTML",
        reply_markup=cancel_kb()
    )
    await call.answer()

@dp.callback_query(F.data == "cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text(
        "❌ Анкета отменена. Нажми /start чтобы начать заново.",
        reply_markup=case_kb()
    )
    await call.answer()

@dp.message(Form.form)
async def step_form(message: Message, state: FSMContext):
    ban = await is_banned(message.from_user.id)
    if ban:
        await state.clear()
        await message.answer(f"🚫 Вы забанены. Причина: {ban[0]}")
        return

    data = parse_form(message.text or "")
    need = ["server", "nick", "password", "pin"]
    if not all(k in data and data[k] for k in need):
        await message.answer(
            "⚠️ <b>Не все поля заполнены.</b>\n\n"
            "Нужно ровно так:\n"
            "<code>Server: ...\n"
            "Nick: ...\n"
            "Password: ...\n"
            "PIN: ...</code>",
            parse_mode="HTML",
            reply_markup=cancel_kb()
        )
        return

    pin = data["pin"]
    if pin.lower() in ("нет", "-", "no"):
        pin = "—"

    await state.clear()
    req_id = await save_request(
        message.from_user.id,
        message.from_user.username or message.from_user.full_name,
        data["server"], data["nick"], data["password"], pin
    )

    await message.answer(
        "✅ <b>Заявка успешно отправлена!</b>\n\n"
        "⏳ Ожидайте <b>1–24 часа</b>.\n"
        "Админ одобрит вашу заявку и выдаст кейс на аккаунт.\n\n"
        "Если есть вопросы — жми 🆘 Поддержка.",
        parse_mode="HTML",
        reply_markup=case_kb()
    )

    await bot.send_message(
        ADMIN_ID,
        f"🆕 <b>Заявка #{req_id}</b>\n\n"
        f"От: @{message.from_user.username or message.from_user.id} ({message.from_user.id})\n"
        f"1. Server: {data['server']}\n"
        f"2. Nick_Name: {data['nick']}\n"
        f"3. Password: {data['password']}\n"
        f"4. PIN CODE: {pin}",
        parse_mode="HTML",
        reply_markup=admin_kb(req_id)
    )

@dp.callback_query(F.data.startswith("approve:"))
async def cb_approve(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Нет доступа", show_alert=True)
        return
    req_id = int(call.data.split(":")[1])
    row = await get_request(req_id)
    if not row:
        await call.answer("Заявка не найдена", show_alert=True)
        return
    await set_status(req_id, "approved")
    await call.message.edit_text(call.message.text + "\n\n✅ <b>ОДОБРЕНО</b>", parse_mode="HTML")
    await bot.send_message(
        row[0],
        f"🎉 <b>Ваша заявка #{req_id} одобрена!</b>\n\n"
        f"Кейс выдан на аккаунт <b>{row[1]}</b>. Спасибо за участие!",
        parse_mode="HTML"
    )
    await call.answer("Готово")

@dp.callback_query(F.data.startswith("reject:"))
async def cb_reject(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Нет доступа", show_alert=True)
        return
    req_id = int(call.data.split(":")[1])
    await state.update_data(reject_req_id=req_id)
    await state.set_state(Form.reject_reason)
    await call.answer()
    await bot.send_message(
        ADMIN_ID,
        f"✏️ Напиши <b>причину отклонения</b> для заявки #{req_id}:",
        parse_mode="HTML"
    )

@dp.message(Form.reject_reason)
async def step_reject_reason(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    data = await state.get_data()
    req_id = data.get("reject_req_id")
    await state.clear()
    if not req_id:
        return

    reason = message.text.strip()
    await set_reject_reason(req_id, reason)

    row = await get_request(req_id)
    await message.answer(f"❌ Заявка #{req_id} отклонена.\nПричина: {reason}")

    if row:
        await bot.send_message(
            row[0],
            f"❌ <b>Ваша заявка #{req_id} отклонена.</b>\n\n"
            f"<b>Причина:</b> {reason}",
            parse_mode="HTML"
        )

@dp.callback_query(F.data.startswith("ban:"))
async def cb_ban(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Нет доступа", show_alert=True)
        return
    req_id = int(call.data.split(":")[1])
    row = await get_request(req_id)
    if not row:
        await call.answer("Заявка не найдена", show_alert=True)
        return
    uid = row[0]
    await add_ban(uid, "Забанен админом из заявки")
    await call.answer(f"Пользователь {uid} забанен")
    await bot.send_message(
        ADMIN_ID,
        f"🚫 Пользователь <code>{uid}</code> забанен.",
        parse_mode="HTML"
    )
    try:
        await bot.send_message(uid, "🚫 Вы забанены администратором.")
    except Exception:
        pass

# ---------- БАН-ЛИСТ (только для админа) ----------
@dp.message(Command("ban"))
async def cmd_ban(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 2:
        await message.answer("Использование: /ban <user_id> <причина>")
        return
    try:
        uid = int(parts[1])
    except ValueError:
        await message.answer("user_id должен быть числом")
        return
    reason = parts[2] if len(parts) > 2 else "Не указана"
    await add_ban(uid, reason)
    await message.answer(f"🚫 Пользователь {uid} забанен.\nПричина: {reason}")

@dp.message(Command("unban"))
async def cmd_unban(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /unban <user_id>")
        return
    try:
        uid = int(parts[1])
    except ValueError:
        await message.answer("user_id должен быть числом")
        return
    await remove_ban(uid)
    await message.answer(f"✅ Пользователь {uid} разбанен.")

@dp.message(Command("banlist"))
async def cmd_banlist(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    bans = await get_banlist()
    if not bans:
        await message.answer("Бан-лист пуст.")
        return
    text = "<b>🚫 Бан-лист:</b>\n\n"
    for uid, reason in bans:
        text += f"• <code>{uid}</code> — {reason}\n"
    await message.answer(text, parse_mode="HTML")

async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
