"""
Telegram-бот "New Squad" — приём заявок в сквад.
Написан на pyTelegramBotAPI (telebot).

Что делает:
1. /start — показывает картинку (по ссылке ниже) и кнопку "Подать заявку".
2. По кнопке бот задаёт по очереди 5 вопросов:
   - сколько подписчиков в тикток
   - сколько лет
   - почему хочет в сквад
   - юз тт
   - юз телеграм
3. После ответа на все вопросы заявка отправляется админу(-ам) с кнопками
   "Принять" / "Отклонить".
4. Админ жмёт кнопку:
   - Принять -> юзеру приходит "Заявка принята! Скоро с вами свяжутся",
     сообщение у админа помечается как обработанное.
   - Отклонить -> юзеру приходит "Заявка отклонена", сообщение у админа
     удаляется.
5. Подать заявку можно только раз в 15 дней (кулдаун хранится в json-файле,
   переживает перезапуск бота).

Установка:
    pip install pyTelegramBotAPI

Запуск:
    python bot.py

Перед запуском заполни блок "НАСТРОЙКИ" ниже.
"""

import json
import os
from datetime import datetime, timedelta

import telebot
from telebot import types

# ============================ НАСТРОЙКИ ============================

BOT_TOKEN = "8707733921:AAEp-OsLN1RUteZkr0DzBF5-nhl1ZalMwuY"  # токен от @BotFather

# ID админов, которым будут приходить заявки (можно узнать через @userinfobot)
ADMIN_IDS = [5753899562, 7764370111]

# Ссылка на картинку для приветственного сообщения /start
# ⚠️ Замени на ПРЯМУЮ ссылку на файл (вида https://i.ibb.co/.../file.png),
# а не на страницу-превью ibb.co — иначе Telegram не сможет её загрузить.
WELCOME_PHOTO_URL = "https://ibb.co/vvJDRVLd"

WELCOME_TEXT = (
    "👋 Добро пожаловать в <b>New Squad</b>!\n\n"
    "Хочешь присоединиться к нам? Жми кнопку ниже и заполни короткую анкету."
)

# Раз в сколько дней можно подавать заявку
COOLDOWN_DAYS = 1

# Файл, куда сохраняется время последней заявки каждого юзера
COOLDOWN_FILE = "cooldowns.json"

# Файл со списком забаненных пользователей
BANNED_FILE = "banned.json"

# =====================================================================

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# Временное хранилище ответов анкеты, пока юзер её заполняет: {user_id: {...}}
pending_forms: dict[int, dict] = {}


# --------------------------- Кулдаун (json-файл) ---------------------------

def load_cooldowns() -> dict:
    if not os.path.exists(COOLDOWN_FILE):
        return {}
    try:
        with open(COOLDOWN_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cooldowns(data: dict) -> None:
    with open(COOLDOWN_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)


def get_cooldown_left(user_id: int):
    """Возвращает timedelta до возможности подать заявку заново, либо None если можно."""
    data = load_cooldowns()
    last_str = data.get(str(user_id))
    if not last_str:
        return None
    last_dt = datetime.fromisoformat(last_str)
    next_allowed = last_dt + timedelta(days=COOLDOWN_DAYS)
    now = datetime.now()
    if now >= next_allowed:
        return None
    return next_allowed - now


def set_cooldown(user_id: int) -> None:
    data = load_cooldowns()
    data[str(user_id)] = datetime.now().isoformat()
    save_cooldowns(data)


# --------------------------- Бан-лист (json-файл) ---------------------------

def load_banned() -> list:
    if not os.path.exists(BANNED_FILE):
        return []
    try:
        with open(BANNED_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def is_banned(user_id: int) -> bool:
    return user_id in load_banned()


def ban_user(user_id: int) -> None:
    banned = load_banned()
    if user_id not in banned:
        banned.append(user_id)
        with open(BANNED_FILE, "w", encoding="utf-8") as f:
            json.dump(banned, f)


# --------------------------- Клавиатуры ---------------------------

def start_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(text="📝 Подать заявку", callback_data="apply"))
    return kb


def admin_kb(user_id: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(
        types.InlineKeyboardButton(text="✅ Принять", callback_data=f"accept:{user_id}"),
        types.InlineKeyboardButton(text="❌ Отклонить", callback_data=f"decline:{user_id}"),
    )
    kb.add(
        types.InlineKeyboardButton(text="🚫 Бан", callback_data=f"ban:{user_id}"),
    )
    return kb


# --------------------------- /start ---------------------------

@bot.message_handler(commands=["start"])
def cmd_start(message: types.Message):
    if is_banned(message.from_user.id):
        bot.send_message(message.chat.id, "🚫 Ты забанен и не можешь пользоваться этим ботом.")
        return

    pending_forms.pop(message.from_user.id, None)
    bot.send_photo(
        message.chat.id,
        photo=WELCOME_PHOTO_URL,
        caption=WELCOME_TEXT,
        reply_markup=start_kb(),
    )


# --------------------------- Кнопка "Подать заявку" ---------------------------

@bot.callback_query_handler(func=lambda c: c.data == "apply")
def start_apply(call: types.CallbackQuery):
    user_id = call.from_user.id

    if is_banned(user_id):
        bot.answer_callback_query(call.id, "🚫 Ты забанен и не можешь подавать заявки.", show_alert=True)
        return

    left = get_cooldown_left(user_id)
    if left is not None:
        days = left.days
        hours = left.seconds // 3600
        bot.answer_callback_query(
            call.id,
            f"⏳ Ты уже подавал(а) заявку недавно. Повторно можно через {days} дн. {hours} ч.",
            show_alert=True,
        )
        return

    pending_forms[user_id] = {}
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "1️⃣ Сколько у тебя подписчиков в TikTok?")
    bot.register_next_step_handler(msg, step_followers)


# --------------------------- Шаги анкеты ---------------------------

def step_followers(message: types.Message):
    user_id = message.from_user.id
    if user_id not in pending_forms:
        return
    pending_forms[user_id]["followers"] = message.text
    msg = bot.send_message(message.chat.id, "2️⃣ Сколько тебе лет?")
    bot.register_next_step_handler(msg, step_age)


def step_age(message: types.Message):
    user_id = message.from_user.id
    if user_id not in pending_forms:
        return
    pending_forms[user_id]["age"] = message.text
    msg = bot.send_message(message.chat.id, "3️⃣ Почему хочешь попасть в наш сквад?")
    bot.register_next_step_handler(msg, step_why)


def step_why(message: types.Message):
    user_id = message.from_user.id
    if user_id not in pending_forms:
        return
    pending_forms[user_id]["why"] = message.text
    msg = bot.send_message(message.chat.id, "4️⃣ Твой юз в TikTok (пример: @lang1chnew1337)?")
    bot.register_next_step_handler(msg, step_tt_username)


def step_tt_username(message: types.Message):
    user_id = message.from_user.id
    if user_id not in pending_forms:
        return
    pending_forms[user_id]["tt_username"] = message.text
    msg = bot.send_message(message.chat.id, "5️⃣ Твой юз в Telegram (пример: @username)?")
    bot.register_next_step_handler(msg, step_tg_username)


def step_tg_username(message: types.Message):
    user_id = message.from_user.id
    if user_id not in pending_forms:
        return
    data = pending_forms.pop(user_id)
    data["tg_username"] = message.text

    user = message.from_user
    text = (
        "📩 <b>Новая заявка в сквад</b>\n\n"
        f"👤 Пользователь: {user.full_name} (id: <code>{user.id}</code>)\n"
        f"🔗 Аккаунт в Telegram: @{user.username or '—'}\n\n"
        f"📊 Подписчиков в TikTok: {data.get('followers')}\n"
        f"🎂 Возраст: {data.get('age')}\n"
        f"💬 Почему хочет в сквад: {data.get('why')}\n"
        f"🎵 Юз TikTok: {data.get('tt_username')}\n"
        f"✈️ Юз Telegram: {data.get('tg_username')}"
    )

    for admin_id in ADMIN_IDS:
        try:
            bot.send_message(admin_id, text, reply_markup=admin_kb(user.id))
        except Exception as e:
            print(f"Не смог отправить заявку админу {admin_id}: {e}")

    set_cooldown(user.id)

    bot.send_message(
        message.chat.id,
        f"✅ Заявка отправлена! Ожидай решения администрации.\n"
        f"Повторно подать заявку можно будет через {COOLDOWN_DAYS} дней.",
    )


# --------------------------- Решение админа ---------------------------

@bot.callback_query_handler(func=lambda c: c.data.startswith("accept:"))
def accept_application(call: types.CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        bot.answer_callback_query(call.id, "Недоступно", show_alert=True)
        return

    user_id = int(call.data.split(":")[1])

    try:
        bot.send_message(user_id, "🎉 Твоя заявка принята! Скоро с тобой свяжутся.")
    except Exception as e:
        print(f"Не смог написать пользователю {user_id}: {e}")

    try:
        bot.edit_message_text(
            call.message.html_text + "\n\n✅ <b>Заявка принята</b>",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=None,
        )
    except Exception as e:
        print(f"Не смог отредактировать сообщение админа: {e}")

    bot.answer_callback_query(call.id, "Заявка принята ✅")


@bot.callback_query_handler(func=lambda c: c.data.startswith("decline:"))
def decline_application(call: types.CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        bot.answer_callback_query(call.id, "Недоступно", show_alert=True)
        return

    user_id = int(call.data.split(":")[1])

    try:
        bot.send_message(user_id, "❌ Твоя заявка отклонена.")
    except Exception as e:
        print(f"Не смог написать пользователю {user_id}: {e}")

    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception as e:
        print(f"Не смог удалить сообщение админа: {e}")

    bot.answer_callback_query(call.id, "Заявка отклонена ❌")


@bot.callback_query_handler(func=lambda c: c.data.startswith("ban:"))
def ban_application(call: types.CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        bot.answer_callback_query(call.id, "Недоступно", show_alert=True)
        return

    user_id = int(call.data.split(":")[1])
    ban_user(user_id)

    try:
        bot.send_message(user_id, "🚫 Ты был(а) забанен(а) и больше не можешь подавать заявки.")
    except Exception as e:
        print(f"Не смог написать пользователю {user_id}: {e}")

    try:
        bot.edit_message_text(
            call.message.html_text + "\n\n🚫 <b>Пользователь забанен</b>",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=None,
        )
    except Exception as e:
        print(f"Не смог отредактировать сообщение админа: {e}")

    bot.answer_callback_query(call.id, "Пользователь забанен 🚫")


# --------------------------- Запуск ---------------------------

if __name__ == "__main__":
    bot.infinity_polling()

