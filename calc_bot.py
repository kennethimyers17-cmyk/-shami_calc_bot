import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiohttp import web

logging.basicConfig(level=logging.INFO)

# Render Environment Variable থেকে BOT_TOKEN নেওয়া হবে
BOT_TOKEN = os.getenv("BOT_TOKEN")

router = Router()


class CalcStates(StatesGroup):
    waiting_for_amount = State()


def get_rate_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="At 35%", callback_data="rate_35"),
                InlineKeyboardButton(text="At 36.5%", callback_data="rate_36.5"),
            ]
        ]
    )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "স্বাগতম! অনুগ্রহ করে নিচের যেকোনো একটি রেট সিলেক্ট করো:",
        reply_markup=get_rate_keyboard(),
    )


@router.callback_query(F.data.startswith("rate_"))
async def process_rate_selection(callback: CallbackQuery, state: FSMContext):
    rate_str = callback.data.replace("rate_", "")
    rate = float(rate_str)

    await state.update_data(selected_rate=rate)
    await state.set_state(CalcStates.waiting_for_amount)

    await callback.message.edit_text(
        f"তুমি **{rate}%** সিলেক্ট করেছো।\nএখন টাকার অ্যামাউন্ট লিখে পাঠাও (যেমন: `480`):",
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(CalcStates.waiting_for_amount)
async def process_amount(message: Message, state: FSMContext):
    raw_text = (message.text or "").strip().replace(",", "")
    try:
        amount = float(raw_text)
        if amount < 0:
            raise ValueError("Negative number")
    except ValueError:
        await message.answer("দয়া করে সঠিক একটি সংখ্যা লেখো (যেমন: `480`)।", parse_mode="Markdown")
        return

    data = await state.get_data()
    rate = data.get("selected_rate", 35.0)
    result = amount * (rate / 100)

    formatted_amount = f"{amount:g}"
    formatted_result = f"{result:.2f}".rstrip("0").rstrip(".")

    await message.answer(
        f"**হিসাবের ফলাফল:**\n"
        f"• অ্যামাউন্ট: `{formatted_amount}`\n"
        f"• রেট: `{rate}%`\n"
        f"• রেজাল্ট: `{formatted_result}`\n\n"
        f"আবার হিসাব করতে চাইলে নিচের বাটন চাপো:",
        parse_mode="Markdown",
        reply_markup=get_rate_keyboard(),
    )
    await state.clear()


async def health_check(request: web.Request) -> web.Response:
    return web.Response(text="Bot is alive and running!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/ping", health_check)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info(f"HTTP keep-alive server started on port {port}")


async def main():
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN environment variable সেট করা নেই!")

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)

    await start_web_server()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())