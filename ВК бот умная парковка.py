import asyncio
import hashlib
import json
import os
from datetime import datetime
from dotenv import load_dotenv
from aionvk import Bot, Dispatcher, Router, F
from aionvk.types import Message

load_dotenv()

VK_TOKEN = os.getenv("VK_BOT_TOKEN")

# ---------- Файлы данных ----------
BOOKINGS_FILE = "bookings.json"      # статус парковочных мест
PLATES_FILE = "plates.txt"           # зашифрованные номера автомобилей

# ---------- Инициализация парковочных мест (10 мест) ----------
def init_bookings():
    if not os.path.exists(BOOKINGS_FILE):
        data = {str(i): {"occupied": False, "user": None, "time": None} for i in range(1, 11)}
        with open(BOOKINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

def load_bookings():
    with open(BOOKINGS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_bookings(data):
    with open(BOOKINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ---------- Хеширование номера автомобиля ----------
def encrypt_plate(plate: str) -> str:
    """Хешировать номер автомобиля с помощью SHA-256"""
    return hashlib.sha256(plate.strip().upper().encode("utf-8")).hexdigest()

def save_plate(user_id: int, plate: str) -> str:
    """Сохранить зашифрованный номер в файл, вернуть хеш"""
    encrypted = encrypt_plate(plate)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(PLATES_FILE, "a", encoding="utf-8") as f:
        f.write(f"{timestamp} | user={user_id} | plate_hash={encrypted}\n")
    return encrypted

# ---------- Инициализация бота ----------
router = Router()
bot = Bot(token=VK_TOKEN)
dp = Dispatcher()
dp.include_router(router)

# ---------- Команда /start ----------
@router.message(F.text == "/start")
async def start_handler(event: Message):
    await event.answer(
        "🚗 Парковочный бот запущен.\n"
        "Введите /help, чтобы увидеть список команд."
    )

# ---------- Команда /help ----------
@router.message(F.text == "/help")
async def help_handler(event: Message):
    text = (
        "📖 Список доступных команд:\n\n"
        "/start — запустить бота\n"
        "/help — показать этот список команд\n"
        "/book <номер места> <номер автомобиля> — зарезервировать место\n"
        "   Пример: /book 3 А123ВС77\n"
        "/cancel <номер места> — отменить резервирование\n"
        "   Пример: /cancel 3\n"
        "/status — показать статус всех мест\n\n"
        "🔐 При бронировании номер автомобиля автоматически\n"
        "хешируется (SHA-256) и сохраняется в файл plates.txt."
    )
    await event.answer(text)

# ---------- Команда /book ----------
@router.message(F.text.startswith("/book"))
async def book_handler(event: Message):
    parts = event.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        await event.answer(
            "❌ Использование: /book <номер места> <номер автомобиля>\n"
            "Пример: /book 3 А123ВС77"
        )
        return

    spot = parts[1]
    plate = parts[2].strip()

    if not plate:
        await event.answer("❌ Вы не указали номер автомобиля.")
        return

    data = load_bookings()

    if spot not in data:
        await event.answer(f"❌ Место {spot} не существует. Доступны места 1-10.")
        return

    if data[spot]["occupied"]:
        await event.answer(f"❌ Место {spot} уже занято.")
        return

    # 1. Бронируем место
    data[spot]["occupied"] = True
    data[spot]["user"] = event.peer_id
    data[spot]["time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_bookings(data)

    # 2. Автоматически хешируем и сохраняем номер
    encrypted = save_plate(event.peer_id, plate)

    await event.answer(
        f"✅ Место {spot} успешно зарезервировано.\n"
        f"🔐 Номер автомобиля захеширован и сохранён.\n"
        f"Хеш: `{encrypted[:16]}...`"
    )

# ---------- Команда /cancel ----------
@router.message(F.text.startswith("/cancel"))
async def cancel_handler(event: Message):
    parts = event.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await event.answer("❌ Использование: /cancel <номер места>")
        return

    spot = parts[1]
    data = load_bookings()

    if spot not in data or not data[spot]["occupied"]:
        await event.answer(f"❌ Место {spot} не занято.")
        return

    if data[spot]["user"] != event.peer_id:
        await event.answer(f"❌ Вы не можете отменить резервирование места {spot} (зарезервировано другим пользователем).")
        return

    data[spot]["occupied"] = False
    data[spot]["user"] = None
    data[spot]["time"] = None
    save_bookings(data)

    await event.answer(f"✅ Резервирование места {spot} отменено.")

# ---------- Команда /status ----------
@router.message(F.text == "/status")
async def status_handler(event: Message):
    data = load_bookings()
    lines = ["📋 Статус парковочных мест:\n"]
    for spot in sorted(data.keys(), key=int):
        info = data[spot]
        if info["occupied"]:
            lines.append(f"Место {spot}: 🔴 Занято")
        else:
            lines.append(f"Место {spot}: 🟢 Свободно")
    await event.answer("\n".join(lines))

# ---------- Запуск ----------
async def main():
    init_bookings()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
