import asyncio
import json
import os
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PORT = int(os.getenv("PORT", "10000"))
RATE_FILE = "dollar_rate.json"


class CalcStates(StatesGroup):
    waiting_for_dollar_rate = State()


router = Router()


def load_dollar_rate() -> float | None:
    if os.path.exists(RATE_FILE):
        try:
            with open(RATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                rate = float(data.get("usd_to_bdt", 0))
                if rate > 0:
                    return rate
        except Exception:
            pass
    return None


def save_dollar_rate(rate: float) -> None:
    with open(RATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"usd_to_bdt": rate}, f)


def get_rate_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 At 35%", callback_data="pct_35"),
                InlineKeyboardButton(text="📈 At 36.5%", callback_data="pct_36.5"),
            ],
            [
                InlineKeyboardButton(
                    text="💵 Enter Dollar Rate & Update",
                    callback_data="enter_dollar_rate",
                )
            ],
        ]
    )


def format_rate_status(usd_to_bdt: float | None) -> str:
    if usd_to_bdt is None:
        return "⚠️ এখনো কোনো ডলার রেট সেট করা হয়নি। নিচের <b>💵 Enter Dollar Rate & Update</b> বাটনে চেপে ডলার রেট দাও।"
    return f"💵 সেট করা ডলার রেট: <b>৳{usd_to_bdt:g}</b> (1 USD)"


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    usd_to_bdt = load_dollar_rate()
    await message.answer(
        "স্বাগতম! অনুগ্রহ করে নিচের যেকোনো একটি রেট সিলেক্ট করো:\n"
        f"{format_rate_status(usd_to_bdt)}",
        reply_markup=get_rate_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("pct_"))
async def select_percentage(callback: CallbackQuery, state: FSMContext) -> None:
    raw_pct = callback.data.replace("pct_", "")
    pct = float(raw_pct)
    multiplier = pct / 100.0
    usd_to_bdt = load_dollar_rate()

    await state.update_data(
        selected_pct=pct,
        multiplier=multiplier,
    )
    await state.set_state(None)

    await callback.message.answer(
        f"✅ <b>At {pct:g}%</b> (× {multiplier:g}) সিলেক্ট করা হয়েছে।\n"
        f"{format_rate_status(usd_to_bdt)}\n\n"
        "এখন অ্যামাউন্ট (সংখ্যা) পাঠাও:",
        reply_markup=get_rate_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "enter_dollar_rate")
async def prompt_dollar_rate(callback: CallbackQuery, state: FSMContext) -> None:
    current_rate = load_dollar_rate()
    current_text = (
        f"বর্তমান ডলার রেট: <b>৳{current_rate:g}</b>\n\n"
        if current_rate is not None
        else ""
    )
    await state.set_state(CalcStates.waiting_for_dollar_rate)
    await callback.message.answer(
        f"{current_text}"
        "তুমি যে ডলার রেট (BDT) বসাতে চাও তা লিখে পাঠাও (যেমন: <code>122.5</code>), সাথে সাথে আপডেট হয়ে যাবে:",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(CalcStates.waiting_for_dollar_rate)
async def update_dollar_rate(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip().replace(",", ".")
    try:
        new_rate = float(text)
        if new_rate <= 0:
            raise ValueError("Rate must be positive")
    except ValueError:
        await message.answer(
            "❌ সঠিক সংখ্যা লিখো! যেমন: <code>122.5</code> বা <code>120</code>",
            parse_mode="HTML",
        )
        return

    save_dollar_rate(new_rate)
    await state.set_state(None)

    await message.answer(
        f"✅ <b>ডলার রেট আপডেট হয়েছে: ৳{new_rate:g}</b>\n"
        "এখন থেকে সব হিসাবে এই রেট অনুযায়ী BDT দাম দেখাবে।\n\n"
        "হিসাবের জন্য অ্যামাউন্ট পাঠাও বা নিচের বাটন চাপো:",
        reply_markup=get_rate_keyboard(),
        parse_mode="HTML",
    )


@router.message()
async def calculate_amount(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip().replace(",", ".")
    try:
        amount = float(text)
    except ValueError:
        await message.answer(
            "অনুগ্রহ করে একটি বৈধ সংখ্যা পাঠাও অথবা নিচের বাটন থেকে অপশন সিলেক্ট করো:",
            reply_markup=get_rate_keyboard(),
        )
        return

    usd_to_bdt = load_dollar_rate()
    if usd_to_bdt is None:
        await message.answer(
            "⚠️ আগে ডলার রেট সেট করতে হবে! নিচের <b>💵 Enter Dollar Rate & Update</b> বাটনে চেপে রেট লিখে পাঠাও:",
            reply_markup=get_rate_keyboard(),
            parse_mode="HTML",
        )
        return

    data = await state.get_data()
    pct = float(data.get("selected_pct", 35.0))
    multiplier = float(data.get("multiplier", pct / 100.0))

    usd_price = amount * multiplier
    bdt_price = usd_price * usd_to_bdt

    reply_text = (
        f"• অ্যামাউন্ট: <b>{amount:g}</b>\n"
        f"• রেট: <b>At {pct:g}% (× {multiplier:g})</b>\n"
        f"• USD প্রাইস: <b>${usd_price:.2f}</b>\n"
        f"• BDT প্রাইস (১$ = ৳{usd_to_bdt:g}): <b>৳{bdt_price:.2f}</b>\n\n"
        "পরের হিসাবের জন্য আরেকটি সংখ্যা পাঠাও, অথবা রেট/ডলার রেট বদলাতে নিচের বাটন চাপো:"
    )

    await message.answer(
        reply_text,
        reply_markup=get_rate_keyboard(),
        parse_mode="HTML",
    )


async def handle_health(request: web.Request) -> web.Response:
    return web.Response(text="Bot is alive and running!")


async def start_web_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", handle_health)
    app.router.add_head("/", handle_health)
    app.router.add_get("/ping", handle_health)
    app.router.add_head("/ping", handle_health)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    print(f"HTTP keep-alive server started on port {PORT}")
    return runner


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing!")

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    runner = await start_web_server()
    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())