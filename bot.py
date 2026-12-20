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
DB_PATH = "cases.db"

bot = Bot(BOT_TOKEN)
dp = Dispatcher()

class Form(StatesGroup):
    server = State()
    nick = State()
    password = State()
    pin = State()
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
        # на случай, если таблица уже создана без колонки reject_reason
        try:
            await db.execute("ALTER TABLE requests ADD COLUMN reject_reason TEXT")
        except Exception:
            pass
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

# ---------- ПРОВЕРКА (ДЛЯ ВИДА) ----------
async def is_subscribed(user_id: int) -> bool:
    return True

# ---------- КЛАВИАТУРЫ ----------
def sub_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="📢 Подписаться на канал", url="https://t.me/br_dev")
    kb.button(text="✅ Проверить подписку", callback_data="check_sub")
    kb.adjust(1)
    return kb.as_markup()

def case_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="🎁 Получить кейс", callback_data="get_case")
    return kb.as_markup()

def admin_kb(req_id):
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Одобрить", callback_data=f"approve:{req_id}")
    kb.button(text="❌ Отклонить", callback_data=f"reject:{req_id}")
    kb.adjust(2)
    return kb.as_markup()

# ---------- ХЕНДЛЕРЫ ----------
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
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
    await state.set_state(Form.server)
    await call.message.edit_text(
        "📝 <b>Заполните анкету</b>\n\n"
        "<b>1. Server</b> — введи название сервера:",
        parse_mode="HTML"
    )
    await call.answer()

@dp.message(Form.server)
async def step_server(message: Message, state: FSMContext):
    await state.update_data(server=message.text.strip())
    await state.set_state(Form.nick)
    await message.answer("✅ Сервер сохранён.\n\n<b>2. Nick_Name</b> — введи ник:", parse_mode="HTML")

@dp.message(Form.nick)
async def step_nick(message: Message, state: FSMContext):
    await state.update_data(nick=message.text.strip())
    await state.set_state(Form.password)
    await message.answer("✅ Ник сохранён.\n\n<b>3. Password</b> — введи пароль:", parse_mode="HTML")

@dp.message(Form.password)
async def step_password(message: Message, state: FSMContext):
    await state.update_data(password=message.text.strip())
    await state.set_state(Form.pin)
    await message.answer("✅ Пароль сохранён.\n\n<b>4. PIN CODE</b> — введи PIN (если нет — напиши «нет»):", parse_mode="HTML")

@dp.message(Form.pin)
async def step_pin(message: Message, state: FSMContext):
    pin = message.text.strip()
    if pin.lower() in ("нет", "-", "no"):
        pin = "—"

    data = await state.get_data()
    await state.clear()

    req_id = await save_request(
        message.from_user.id,
        message.from_user.username or message.from_user.full_name,
        data["server"], data["nick"], data["password"], pin
    )

    await message.answer(
        "✅ <b>Заявка успешно отправлена!</b>\n\n"
        "⏳ Ожидайте <b>1–24 часа</b>.\n"
        "Админ одобрит вашу заявку и выдаст кейс на аккаунт.",
        parse_mode="HTML"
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

async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
