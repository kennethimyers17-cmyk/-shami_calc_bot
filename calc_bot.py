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


def start_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="At 35%", callback_data="pct_35"),
                InlineKeyboardButton(text="At 36.5%", callback_data="pct_36.5"),
            ],
            [
                InlineKeyboardButton(
                    text="💵 Enter Dollar Rate & Update",
                    callback_data="enter_dollar_rate",
                )
            ],
        ]
    )


def active_rate_keyboard(current_pct: float) -> InlineKeyboardMarkup:
    other_pct = 36.5 if current_pct == 35.0 else 35.0
    other_cb = "pct_36.5" if current_pct == 35.0 else "pct_35"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Switch to {other_pct:g}%",
                    callback_data=other_cb,
                ),
                InlineKeyboardButton(
                    text="💵 Dollar Rate",
                    callback_data="enter_dollar_rate",
                ),
            ]
        ]
    )


def rate_badge(usd_to_bdt: float | None) -> str:
    if usd_to_bdt is None:
        return "<code>Not Set</code>"
    return f"<b>৳{usd_to_bdt:g}</b>"


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    pct = float(data.get("selected_pct", 35.0))
    usd_to_bdt = load_dollar_rate()

    text = (
        "<b>🧮 Price Calculator</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• Active Rate: <b>At {pct:g}%</b>\n"
        f"• Dollar Rate: {rate_badge(usd_to_bdt)}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "রেট বেছে নাও অথবা সরাসরি অ্যামাউন্ট পাঠাও।"
    )
    await message.answer(text, reply_markup=start_keyboard(), parse_mode="HTML")


@router.callback_query(F.data.startswith("pct_"))
async def select_percentage(callback: CallbackQuery, state: FSMContext) -> None:
    pct = float(callback.data.replace("pct_", ""))
    multiplier = pct / 100.0
    usd_to_bdt = load_dollar_rate()

    await state.update_data(selected_pct=pct, multiplier=multiplier)
    await state.set_state(None)

    text = (
        f"✅ <b>At {pct:g}%</b> active\n"
        f"💵 Dollar Rate: {rate_badge(usd_to_bdt)}\n\n"
        "এখন সংখ্যা লিখে পাঠাও:"
    )
    await callback.message.answer(
        text,
        reply_markup=active_rate_keyboard(pct),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "enter_dollar_rate")
async def prompt_dollar_rate(callback: CallbackQuery, state: FSMContext) -> None:
    current = load_dollar_rate()
    await state.set_state(CalcStates.waiting_for_dollar_rate)

    current_line = f"বর্তমান রেট: {rate_badge(current)}\n" if current is not None else ""
    text = (
        "<b>💵 Update Dollar Rate</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"{current_line}"
        "নতুন ডলার রেট (BDT) লিখে পাঠাও\n"
        "<i>উদাহরণ: <code>133.5</code></i>"
    )
    await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()


@router.message(CalcStates.waiting_for_dollar_rate)
async def update_dollar_rate(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip().replace(",", ".")
    try:
        new_rate = float(raw)
        if new_rate <= 0:
            raise ValueError()
    except ValueError:
        await message.answer(
            "❌ সঠিক সংখ্যা লিখো (যেমন: <code>133.5</code>)",
            parse_mode="HTML",
        )
        return

    save_dollar_rate(new_rate)
    await state.set_state(None)

    data = await state.get_data()
    pct = float(data.get("selected_pct", 35.0))

    text = (
        "✅ <b>Dollar Rate Updated</b>\n"
        f"• নতুন রেট: <b>৳{new_rate:g}</b>\n"
        f"• Active Rate: <b>At {pct:g}%</b>\n\n"
        "এখন হিসাবের জন্য অ্যামাউন্ট পাঠাও:"
    )
    await message.answer(text, reply_markup=active_rate_keyboard(pct), parse_mode="HTML")


@router.message()
async def calculate_amount(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip().replace(",", ".")
    try:
        amount = float(raw)
    except ValueError:
        await message.answer(
            "⚠️ একটি বৈধ সংখ্যা লিখো অথবা /start দিয়ে মেনু খোলো।",
        )
        return

    usd_to_bdt = load_dollar_rate()
    if usd_to_bdt is None:
        await message.answer(
            "⚠️ আগে ডলার রেট সেট করো:",
            reply_markup=start_keyboard(),
        )
        return

    data = await state.get_data()
    pct = float(data.get("selected_pct", 35.0))
    multiplier = float(data.get("multiplier", pct / 100.0))

    usd_price = amount * multiplier
    bdt_price = usd_price * usd_to_bdt

    text = (
        f"<b>📊 Calculation ({pct:g}%)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• Input: <b>{amount:g}</b>\n"
        f"• <b>USD Price:</b> <code>${usd_price:.2f}</code>\n"
        f"• <b>BDT Price:</b> <code>৳{bdt_price:.2f}</code>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>Rate: ৳{usd_to_bdt:g}/$ • ×{multiplier:g}</i>"
    )
    await message.answer(text, parse_mode="HTML")


async def handle_health(request: web.Request) -> web.Response:
    return web.Response(text="Bot is alive and running!")


async def start_web_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", handle_health)
    app.router.add_get("/ping", handle_health)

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