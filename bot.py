import os
import re
import asyncio
from aiohttp import web
from aiogram import Bot, Dispatcher, types
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

TOKEN = os.getenv("TOKEN","9058578193:AAHp4elapOj2mKB5TekVsI4oZ1LoLOwfyj0")
bot = Bot(token=TOKEN)
dp = Dispatcher(bot, storage=MemoryStorage())

OFFERS = {}

class OfferForm(StatesGroup):
    gift = State()
    amount = State()
    target = State()
    confirm = State()

@dp.message_handler(commands=["start"])
async def start(message: types.Message):
    await message.answer(
        "Привет. Я бот для офферов.\n"
        "Команда: /offer «Название подарка» 1000\n"
        "Или просто /offer — введу данные пошагово."
    )

@dp.message_handler(commands=["offer"])
async def offer_start(message: types.Message, state: FSMContext):
    args = message.get_args().strip()
    if args:
        m = re.match(r"[«\"']?(.+?)[»\"']?\s+(\d+)$", args)
        if m:
            gift, amount = m.group(1).strip(), int(m.group(2))
            await state.update_data(gift=gift, amount=amount)
            await OfferForm.target.set()
            await message.answer(
                f"Подарок: «{gift}»\nСумма: {amount} USDT\n\n"
                "Введи ID жертвы (или 0, чтобы просто получить текст для копирования):"
            )
            return
    await OfferForm.gift.set()
    await message.answer("Введи название подарка:")

@dp.message_handler(state=OfferForm.gift)
async def set_gift(message: types.Message, state: FSMContext):
    await state.update_data(gift=message.text.strip())
    await OfferForm.amount.set()
    await message.answer("Введи сумму в USDT:")

@dp.message_handler(state=OfferForm.amount)
async def set_amount(message: types.Message, state: FSMContext):
    try:
        amount = int(message.text.strip().replace(" ", ""))
    except ValueError:
        await message.answer("Сумма должна быть числом. Попробуй ещё раз:")
        return
    await state.update_data(amount=amount)
    await OfferForm.target.set()
    await message.answer("Введи ID жертвы (или 0, чтобы получить текст для копирования):")

@dp.message_handler(state=OfferForm.target)
async def set_target(message: types.Message, state: FSMContext):
    raw = message.text.strip()
    if raw == "0":
        target = 0
    else:
        try:
            target = int(raw)
        except ValueError:
            await message.answer("ID должен быть числом или 0. Попробуй ещё раз:")
            return
    await state.update_data(target=target)
    data = await state.get_data()
    await OfferForm.confirm.set()

    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("✅ Отправить", callback_data="send_offer"),
        InlineKeyboardButton("✏️ Изменить", callback_data="edit_offer"),
    )
    await message.answer(
        f"Подарок: «{data['gift']}»\n"
        f"Сумма: {data['amount']} USDT\n"
        f"ID жертвы: {target if target else 'не указан (только текст)'}\n\n"
        "Отправляем?",
        reply_markup=kb,
    )

def offer_keyboard():
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("✅ Принять предложение", callback_data="accept"),
        InlineKeyboardButton("❌ Отклонить", callback_data="decline"),
    )
    return kb

def offer_text(gift, amount):
    return (
        f"💰 <b>Вам поступило предложение!</b>\n\n"
        f"Покупатель готов выкупить ваш NFT-подарок "
        f"<b>«{gift}»</b> за <b>{amount} USDT</b>.\n\n"
        f"Сделка защищена эскроу. Средства будут зачислены сразу "
        f"после подтверждения передачи подарка.\n\n"
        f"⏳ Предложение действительно 30 минут."
    )

@dp.callback_query_handler(lambda c: c.data == "send_offer", state=OfferForm.confirm)
async def send_offer(call: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    gift, amount, target = data["gift"], data["amount"], data["target"]
    text = offer_text(gift, amount)

    if target:
        try:
            await bot.send_message(
                target, text,
                reply_markup=offer_keyboard(),
                parse_mode="HTML",
            )
            OFFERS[target] = {"gift": gift, "amount": amount}
            await call.message.edit_text("✅ Оффер отправлен.")
        except Exception as e:
            await call.message.edit_text(f"❌ Не удалось отправить: {e}")
    else:
        await call.message.edit_text(
            "📋 Текст для копирования:\n\n" + text,
            parse_mode="HTML",
        )
        OFFERS[call.from_user.id] = {"gift": gift, "amount": amount}

    await state.finish()

@dp.callback_query_handler(lambda c: c.data == "edit_offer", state=OfferForm.confirm)
async def edit_offer(call: types.CallbackQuery, state: FSMContext):
    await OfferForm.gift.set()
    await call.message.edit_text("Введи название подарка заново:")

@dp.callback_query_handler(lambda c: c.data == "accept")
async def accept(call: types.CallbackQuery):
    data = OFFERS.get(call.from_user.id, {})
    gift = data.get("gift", "NFT-подарок")
    amount = data.get("amount", "—")

    kb = InlineKeyboardMarkup().add(
        InlineKeyboardButton("🔄 Подтвердить передачу", url="https://your-ton-connect.tld/transfer")
    )
    await call.message.edit_text(
        f"🔄 <b>Подтверждение сделки</b>\n\n"
        f"Покупатель: @buyer\n"
        f"Сумма: <b>{amount} USDT</b>\n"
        f"Подарок: <b>«{gift}»</b>\n\n"
        f"Для завершения сделки подтвердите передачу подарка покупателю. "
        f"Средства будут зачислены автоматически.",
        reply_markup=kb,
        parse_mode="HTML",
    )

@dp.callback_query_handler(lambda c: c.data == "decline")
async def decline(call: types.CallbackQuery):
    await call.message.edit_text("❌ Предложение отклонено.")

async def start_web():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="OK"))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 8080)))
    await site.start()

if __name__ == "__main__":
    from aiogram import executor
    loop = asyncio.get_event_loop()
    loop.create_task(start_web())
    executor.start_polling(dp, skip_updates=True)
