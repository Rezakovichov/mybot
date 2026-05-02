import asyncio
import re
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.types import ChatPermissions

# Сюда вставляем токен, полученный у @BotFather
TOKEN = "8601778795:AAGQ6oxO_5OGTlmdcFHuyjaiwAtjWGu3fyE"

bot = Bot(token=TOKEN)
dp = Dispatcher()

# Временное хранилище для черного списка (ЧС). 
# В идеале это нужно вынести в базу данных (например, SQLite или MySQL), 
# чтобы данные не пропадали при перезапуске сервера.
BLACKLIST = set()

# Функция для конвертации времени (например, 10m, 2h, 1d) в timedelta
def parse_time(time_str: str) -> timedelta | None:
    match = re.match(r"(\d+)([mhd])", time_str)
    if not match: return None
    value, unit = int(match.group(1)), match.group(2)
    if unit == 'm': return timedelta(minutes=value)
    if unit == 'h': return timedelta(hours=value)
    if unit == 'd': return timedelta(days=value)
    return None

# Проверка, является ли отправитель команды администратором чата
async def is_admin(message: types.Message) -> bool:
    if message.chat.type == "private":
        return False
    member = await bot.get_chat_member(message.chat.id, message.from_user.id)
    return member.status in ["administrator", "creator"]

# ==========================================
# КОМАНДА: /kick [причина]
# ==========================================
@dp.message(Command("kick"))
async def cmd_kick(message: types.Message):
    if not await is_admin(message): return
    if not message.reply_to_message:
        await message.reply("Ответьте на сообщение пользователя, которого нужно кикнуть.")
        return

    target = message.reply_to_message.from_user
    reason = message.text.split(maxsplit=1)[1] if len(message.text.split()) > 1 else "Не указана"

    try:
        # В Telegram кик реализуется через бан и моментальный разбан
        await bot.ban_chat_member(message.chat.id, target.id)
        await bot.unban_chat_member(message.chat.id, target.id)
        await message.answer(f"Пользователь {target.full_name} был кикнут.\nПричина: {reason}")
    except Exception as e:
        await message.reply(f"Ошибка (возможно, бот не имеет прав админа): {e}")

# ==========================================
# КОМАНДА: /ban [время: 10m/2h/1d] [причина]
# ==========================================
@dp.message(Command("ban"))
async def cmd_ban(message: types.Message):
    if not await is_admin(message): return
    if not message.reply_to_message:
        await message.reply("Ответьте на сообщение пользователя.")
        return

    args = message.text.split(maxsplit=2)
    if len(args) < 2:
        await message.reply("Использование: /ban [время 10m/1h/1d] [причина]")
        return

    duration_str = args[1]
    reason = args[2] if len(args) > 2 else "Не указана"
    delta = parse_time(duration_str)

    if not delta:
        await message.reply("Неверный формат времени. Используйте: m (минуты), h (часы), d (дни).")
        return

    target = message.reply_to_message.from_user
    until_date = datetime.now() + delta

    try:
        await bot.ban_chat_member(message.chat.id, target.id, until_date=until_date)
        await message.answer(f"Пользователь {target.full_name} забанен на {duration_str}.\nПричина: {reason}")
    except Exception as e:
        await message.reply(f"Ошибка: {e}")

# ==========================================
# КОМАНДА: /mute [время] [причина]
# ==========================================
@dp.message(Command("mute"))
async def cmd_mute(message: types.Message):
    if not await is_admin(message): return
    if not message.reply_to_message:
        await message.reply("Ответьте на сообщение пользователя.")
        return

    args = message.text.split(maxsplit=2)
    if len(args) < 2:
        await message.reply("Использование: /mute [время 10m/1h/1d] [причина]")
        return

    duration_str = args[1]
    reason = args[2] if len(args) > 2 else "Не указана"
    delta = parse_time(duration_str)

    if not delta:
        return await message.reply("Неверный формат времени.")

    target = message.reply_to_message.from_user
    until_date = datetime.now() + delta

    try:
        await bot.restrict_chat_member(
            message.chat.id, 
            target.id, 
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until_date
        )
        await message.answer(f"Пользователь {target.full_name} получил мут на {duration_str}.\nПричина: {reason}")
    except Exception as e:
        await message.reply(f"Ошибка: {e}")

# ==========================================
# КОМАНДА: /bl [причина] (Добавление в ЧС)
# ==========================================
@dp.message(Command("bl"))
async def cmd_blacklist(message: types.Message):
    if not await is_admin(message): return
    if not message.reply_to_message:
        await message.reply("Ответьте на сообщение пользователя для добавления в ЧС.")
        return

    target = message.reply_to_message.from_user
    reason = message.text.split(maxsplit=1)[1] if len(message.text.split()) > 1 else "Не указана"

    BLACKLIST.add(target.id)
    
    try:
        # Сразу кикаем из чата
        await bot.ban_chat_member(message.chat.id, target.id)
        await message.answer(f"Пользователь {target.full_name} занесен в ЧС.\nПричина: {reason}\nТеперь бот будет автоматически кикать его при входе.")
    except Exception as e:
        await message.reply(f"Ошибка: {e}")

# ==========================================
# АВТО-КИК ИЗ ЧС (Проверка новых участников)
# ==========================================
@dp.message(F.new_chat_members)
async def auto_kick_blacklisted(message: types.Message):
    for new_member in message.new_chat_members:
        if new_member.id in BLACKLIST:
            try:
                # Если человек есть в списке ЧС, бот автоматом его банит обратно
                await bot.ban_chat_member(message.chat.id, new_member.id)
                await message.answer(f"Пользователь {new_member.full_name} попытался зайти, но он находится в ЧС. Доступ закрыт.")
            except:
                pass # Игнорируем ошибки, если у бота нет прав

async def main():
    print("Бот-менеджер запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
