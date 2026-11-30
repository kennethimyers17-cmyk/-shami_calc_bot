import asyncio
import logging
import os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

BOT_TOKEN = os.getenv("BOT_TOKEN", "9232149375:AAE71ryjegbL6CLgBBV1vN_4BGKJtpTVrG8")

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


class CalcState(StatesGroup):
  waiting_for_amount = State()


def rate_keyboard() -> InlineKeyboardMarkup:
  return InlineKeyboardMarkup(
      inline_keyboard=[[
          InlineKeyboardButton(text="📊 At 35%", callback_data="rate:35"),
          InlineKeyboardButton(text="📈 At 36.5%", callback_data="rate:36.5"),
      ]]
  )


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
  await state.clear()
  await message.answer(
      "👋 স্বাগতম শামী!\n\n"
      "এই বট দিয়ে তুমি খুব সহজে প্রোডাক্ট বা অ্যামাউন্টের হিসাব করতে পারবে।\n"
      "শুরু করতে নিচ থেকে **35%** অথবা **36.5%** সিলেক্ট করো:",
      reply_markup=rate_keyboard(),
      parse_mode="Markdown",
  )


@dp.callback_query(F.data.startswith("rate:"))
async def select_rate(callback: CallbackQuery, state: FSMContext):
  rate_str = callback.data.split(":", 1)[1]
  rate_val = float(rate_str)

  await state.update_data(rate=rate_val)
  await state.set_state(CalcState.waiting_for_amount)

  await callback.message.edit_text(
      f"✅ সিলেক্ট করা হয়েছে: **At {rate_str}%**\n\n"
      "এখন অ্যামাউন্ট বা সংখ্যা লিখে পাঠাও (যেমন: `480` বা `480.00`):",
      parse_mode="Markdown",
  )
  await callback.answer()


@dp.message(CalcState.waiting_for_amount, F.text)
async def calculate_price(message: Message, state: FSMContext):
  raw_text = message.text.replace("$", "").replace(",", "").strip()

  try:
    amount = float(raw_text)
  except ValueError:
    await message.answer(
        "❌ দয়া করে সঠিক সংখ্যা লিখো (যেমন: `480`)।", parse_mode="Markdown"
    )
    return

  data = await state.get_data()
  rate_val = data.get("rate", 36.5)

  # পার্সেন্টেজ অনুযায়ী গুণ: amount * (rate / 100)
  multiplier = rate_val / 100
  result = amount * multiplier

  formatted_result = f"{result:,.2f}".rstrip("0").rstrip(".")

  await message.answer(
      f"🧮 **হিসাবের ফলাফল**\n"
      f"• অ্যামাউন্ট: `{amount}`\n"
      f"• রেট: `At {rate_val}%` (`× {multiplier}`)\n"
      f"• মোট হিসাব: **`{formatted_result}`**\n\n"
      "পরের হিসাবের জন্য আরেকটি সংখ্যা পাঠাও, অথবা রেট বদলাতে নিচের বাটন চাপো:",
      reply_markup=rate_keyboard(),
      parse_mode="Markdown",
  )


@dp.message(F.text)
async def fallback_message(message: Message):
  await message.answer(
      "আগে নিচ থেকে পার্সেন্টেজ সিলেক্ট করো:", reply_markup=rate_keyboard()
  )


async def main():
  await dp.start_polling(bot)


if __name__ == "__main__":
  asyncio.run(main())