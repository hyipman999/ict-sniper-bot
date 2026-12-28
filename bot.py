"""
ICT SNIPER BOT â Telegram Bot
"""
import logging
from dotenv import load_dotenv

load_dotenv()

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

from config import TELEGRAM_BOT_TOKEN, INSTRUMENTS, MAX_SIGNALS_PER_DAY
from db import (
    activate_license,
    is_user_licensed,
    can_generate_signal,
    increment_signals,
    get_signals_today,
    set_capital,
    generate_licenses,
    save_signal,
    set_language,
    get_language,
    reset_user,
)
from prices import get_market_data
from signal_engine import generate_signal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("ict-sniper")

# Conversation states
AWAITING_LICENSE = 0

# Admin Telegram IDs
import os
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_TELEGRAM_IDS", "").split(",") if x.strip()]

# âââ Translations ââââââââââââââââââââââââââââââââââââââââââ

TEXTS = {
    "en": {
        "welcome": "\U0001F3AF *ICT SNIPER BOT*\n\nWelcome! Send your license key to get started.\n\nFormat: `ICT-XXXXXXXX-XXXX`",
        "license_ok": "\u2705 License activated!\n\nYou have *{max} signals per day*.",
        "license_fail": "\u274C Invalid or already used license.\nCheck and resend your key:",
        "choose_instrument": "\U0001F3AF *ICT SNIPER*\n\nChoose an instrument:",
        "no_license": "\u274C No active license. Send /start",
        "limit_reached": "\u26A0\uFE0F Limit reached ({max} signals/day).\nCome back tomorrow!",
        "enter_capital": "Signals remaining: *{remaining}*\n\nSend your *capital in $*:\n(e.g. `2300` or `500`)",
        "invalid_number": "Send a valid number (e.g. `2300`)",
        "min_capital": "\u26A0\uFE0F Minimum capital: *$10*",
        "max_capital": "\u26A0\uFE0F Maximum capital: *$10,000,000*",
        "analyzing": "\u23F3 ICT Analysis *{tag} M1*...\nCapital: *${capital}*\n\n_Fetching market data..._",
        "analyzing2": "\u23F3 ICT Analysis *{tag} M1*...\nCapital: *${capital}*\nPrice: *{price}*\n\n_Analyzing {count} M1 candles..._",
        "market_closed": "\u274C Market data unavailable.\nThe market may be closed. Try again.",
        "analysis_error": "\u274C Analysis error. Try again.",
        "bad_rr": "\u26A0\uFE0F No valid ICT setup right now (insufficient RR).\nTry again in a few minutes.",
        "retry": "\U0001F504 Retry",
        "new_signal": "\U0001F504 New signal",
        "signals_today": "\U0001F4CA *Signals today*\n\nUsed: *{used}* / {max}\nRemaining: *{remaining}*",
        "menu": "\u2B05\uFE0F Menu",
        "remaining_btn": "\U0001F4CA Signals remaining",
        "signal_gold": "\U0001F947 Gold (XAUUSD)",
        "signal_btc": "\u20BF Bitcoin (BTCUSD)",
        "buy": "BUY \u2191",
        "sell": "SELL \u2193",
        "entry": "Entry (now)",
        "tp": "Take Profit",
        "sl": "Stop Loss",
        "lot": "Lot size",
        "gain": "Potential gain",
        "rr": "Risk/Reward",
        "signals_left": "Signals remaining",
        "help": "\U0001F3AF *ICT SNIPER BOT*\n\n*Commands:*\n/start \u2014 Activate license or open menu\n/help \u2014 Help\n/status \u2014 Signals remaining today\n\n*How it works:*\n1. Choose Gold or Bitcoin\n2. Enter your capital in $\n3. Get your ICT signal: Entry, TP, SL, Lot\n\n*Limit:* {max} signals/day\n*Risk:* SL = 50% of capital | TP = 5% gain",
        "lang_choose": "\U0001F310 *Choose your language:*",
    },
    "pl": {
        "welcome": "\U0001F3AF *ICT SNIPER BOT*\n\nWitaj! Wy\u015Blij sw\u00F3j klucz licencyjny, aby rozpocz\u0105\u0107.\n\nFormat: `ICT-XXXXXXXX-XXXX`",
        "license_ok": "\u2705 Licencja aktywowana!\n\nMasz *{max} sygna\u0142\u00F3w dziennie*.",
        "license_fail": "\u274C Nieprawid\u0142owa lub ju\u017C u\u017Cyta licencja.\nSprawd\u017A i wy\u015Blij ponownie:",
        "choose_instrument": "\U0001F3AF *ICT SNIPER*\n\nWybierz instrument:",
        "no_license": "\u274C Brak aktywnej licencji. Wy\u015Blij /start",
        "limit_reached": "\u26A0\uFE0F Osi\u0105gni\u0119to limit ({max} sygna\u0142\u00F3w/dzie\u0144).\nWr\u00F3\u0107 jutro!",
        "enter_capital": "Pozosta\u0142e sygna\u0142y: *{remaining}*\n\nWy\u015Blij sw\u00F3j *kapita\u0142 w $*:\n(np. `2300` lub `500`)",
        "invalid_number": "Wy\u015Blij prawid\u0142ow\u0105 liczb\u0119 (np. `2300`)",
        "min_capital": "\u26A0\uFE0F Minimalny kapita\u0142: *$10*",
        "max_capital": "\u26A0\uFE0F Maksymalny kapita\u0142: *$10 000 000*",
        "analyzing": "\u23F3 Analiza ICT *{tag} M1*...\nKapita\u0142: *${capital}*\n\n_Pobieranie danych rynkowych..._",
        "analyzing2": "\u23F3 Analiza ICT *{tag} M1*...\nKapita\u0142: *${capital}*\nCena: *{price}*\n\n_Analiza {count} \u015Bwiec M1..._",
        "market_closed": "\u274C Dane rynkowe niedost\u0119pne.\nRynek mo\u017Ce by\u0107 zamkni\u0119ty. Spr\u00F3buj ponownie.",
        "analysis_error": "\u274C B\u0142\u0105d analizy. Spr\u00F3buj ponownie.",
        "bad_rr": "\u26A0\uFE0F Brak wa\u017Cnego setupu ICT (niewystarczaj\u0105cy RR).\nSpr\u00F3buj za kilka minut.",
        "retry": "\U0001F504 Pon\u00F3w",
        "new_signal": "\U0001F504 Nowy sygna\u0142",
        "signals_today": "\U0001F4CA *Sygna\u0142y dzi\u015B*\n\nU\u017Cyte: *{used}* / {max}\nPozosta\u0142e: *{remaining}*",
        "menu": "\u2B05\uFE0F Menu",
        "remaining_btn": "\U0001F4CA Pozosta\u0142e sygna\u0142y",
        "signal_gold": "\U0001F947 Z\u0142oto (XAUUSD)",
        "signal_btc": "\u20BF Bitcoin (BTCUSD)",
        "buy": "KUPNO \u2191",
        "sell": "SPRZEDA\u017B \u2193",
        "entry": "Wej\u015Bcie (teraz)",
        "tp": "Take Profit",
        "sl": "Stop Loss",
        "lot": "Wielko\u015B\u0107 lota",
        "gain": "Potencjalny zysk",
        "rr": "Ryzyko/Zysk",
        "signals_left": "Pozosta\u0142e sygna\u0142y",
        "help": "\U0001F3AF *ICT SNIPER BOT*\n\n*Komendy:*\n/start \u2014 Aktywuj licencj\u0119 lub otw\u00F3rz menu\n/help \u2014 Pomoc\n/status \u2014 Pozosta\u0142e sygna\u0142y\n\n*Jak to dzia\u0142a:*\n1. Wybierz Z\u0142oto lub Bitcoin\n2. Wpisz sw\u00F3j kapita\u0142 w $\n3. Otrzymaj sygna\u0142 ICT: Wej\u015Bcie, TP, SL, Lot\n\n*Limit:* {max} sygna\u0142\u00F3w/dzie\u0144\n*Ryzyko:* 10% kapita\u0142u na trade",
        "lang_choose": "\U0001F310 *Wybierz j\u0119zyk:*",
    },
}


async def t(uid: int, key: str, **kwargs) -> str:
    """Get translated text for user."""
    lang = await get_language(uid)
    text = TEXTS.get(lang, TEXTS["en"]).get(key, TEXTS["en"].get(key, key))
    if kwargs:
        text = text.format(**kwargs)
    return text


# âââ /start âââââââââââââââââââââââââââââââââââââââââââââââââ

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if await is_user_licensed(uid):
        await show_main_menu(update, ctx)
        return ConversationHandler.END
    else:
        # Show language choice first
        keyboard = [
            [
                InlineKeyboardButton("\U0001F1EC\U0001F1E7 English", callback_data="lang:en"),
                InlineKeyboardButton("\U0001F1F5\U0001F1F1 Polski", callback_data="lang:pl"),
            ],
        ]
        await update.message.reply_text(
            "\U0001F310 *Choose your language / Wybierz j\u0119zyk:*",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )
        return AWAITING_LICENSE


async def handle_lang_choice(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    lang = query.data.split(":")[1]
    await set_language(uid, lang)
    ctx.user_data["lang"] = lang

    text = await t(uid, "welcome")
    await query.edit_message_text(text, parse_mode="Markdown")


async def handle_license(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    key = update.message.text.strip().upper()

    if await activate_license(key, uid):
        text = await t(uid, "license_ok", max=MAX_SIGNALS_PER_DAY)
        await update.message.reply_text(text, parse_mode="Markdown")
        await show_main_menu(update, ctx)
        return ConversationHandler.END
    else:
        text = await t(uid, "license_fail")
        await update.message.reply_text(text)
        return AWAITING_LICENSE


# âââ /help ââââââââââââââââââââââââââââââââââââââââââââââââââ

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = await t(uid, "help", max=MAX_SIGNALS_PER_DAY)
    await update.message.reply_text(text, parse_mode="Markdown")


# âââ /status ââââââââââââââââââââââââââââââââââââââââââââââââ

async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not await is_user_licensed(uid):
        text = await t(uid, "no_license")
        await update.message.reply_text(text)
        return
    used = await get_signals_today(uid)
    remaining = MAX_SIGNALS_PER_DAY - used
    text = await t(uid, "signals_today", used=used, max=MAX_SIGNALS_PER_DAY, remaining=remaining)
    await update.message.reply_text(text, parse_mode="Markdown")


# âââ /gen_licenses (admin) ââââââââââââââââââââââââââââââââââ

async def cmd_gen_licenses(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if ADMIN_IDS and uid not in ADMIN_IDS:
        await update.message.reply_text("\u274C Admins only.")
        return

    count = 200
    if ctx.args:
        try:
            count = int(ctx.args[0])
            count = min(max(count, 1), 1000)
        except ValueError:
            pass

    msg = await update.message.reply_text(f"\u23F3 Generating {count} licenses...")
    keys = await generate_licenses(count)

    text = "\n".join(keys)
    from io import BytesIO
    buf = BytesIO(text.encode())
    buf.name = "licenses.txt"
    await update.message.reply_document(
        document=buf,
        caption=f"\u2705 {len(keys)} licenses generated",
    )
    await msg.delete()


# âââ /reset (admin) âââââââââââââââââââââââââââââââââââââââââ

async def cmd_reset(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if ADMIN_IDS and uid not in ADMIN_IDS:
        await update.message.reply_text("\u274C Admins only.")
        return
    await reset_user(uid)
    await update.message.reply_text("\u2705 User data reset. Send /start to begin fresh.")


# âââ Main menu ââââââââââââââââââââââââââââââââââââââââââââââ

async def show_main_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id if update.effective_user else 0
    lang = await get_language(uid)
    tx = TEXTS.get(lang, TEXTS["en"])

    keyboard = [
        [
            InlineKeyboardButton(tx["signal_gold"], callback_data="signal:XAUUSD"),
            InlineKeyboardButton(tx["signal_btc"], callback_data="signal:BTCUSD"),
        ],
        [InlineKeyboardButton(tx["remaining_btn"], callback_data="remaining")],
        [InlineKeyboardButton("\U0001F310 Language / JÄzyk", callback_data="changelang")],
    ]
    text = tx["choose_instrument"]
    if update.callback_query:
        await update.callback_query.edit_message_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
    elif update.message:
        await update.message.reply_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )


# âââ Signal flow ââââââââââââââââââââââââââââââââââââââââââââ

async def handle_signal_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id

    if not await is_user_licensed(uid):
        text = await t(uid, "no_license")
        await query.edit_message_text(text)
        return

    symbol = query.data.split(":")[1]
    if symbol not in INSTRUMENTS:
        await query.edit_message_text("\u274C Unknown instrument.")
        return

    ctx.user_data["pending_symbol"] = symbol

    instrument = INSTRUMENTS[symbol]
    allowed, remaining = await can_generate_signal(uid)
    if not allowed:
        text = await t(uid, "limit_reached", max=MAX_SIGNALS_PER_DAY)
        await query.edit_message_text(text)
        return

    text = f"{instrument['emoji']} *{instrument['name']} ({symbol})*\n\n"
    text += await t(uid, "enter_capital", remaining=remaining)
    await query.edit_message_text(text, parse_mode="Markdown")
    ctx.user_data["state"] = "awaiting_capital"


async def handle_capital_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if ctx.user_data.get("state") != "awaiting_capital":
        return

    uid = update.effective_user.id
    raw = update.message.text.strip().replace(",", ".").replace("$", "").replace(" ", "")

    try:
        capital = float(raw)
    except ValueError:
        text = await t(uid, "invalid_number")
        await update.message.reply_text(text, parse_mode="Markdown")
        return

    if capital < 10:
        text = await t(uid, "min_capital")
        await update.message.reply_text(text, parse_mode="Markdown")
        return
    if capital > 10_000_000:
        text = await t(uid, "max_capital")
        await update.message.reply_text(text, parse_mode="Markdown")
        return

    symbol = ctx.user_data.get("pending_symbol", "XAUUSD")
    ctx.user_data["state"] = None

    instrument = INSTRUMENTS[symbol]
    text = await t(uid, "analyzing", tag=instrument["tag"], capital=f"{capital:,.0f}")
    msg = await update.message.reply_text(text, parse_mode="Markdown")

    # ââ 1. Get market data ââ
    try:
        market_data = await get_market_data(symbol)
    except Exception as e:
        logger.error(f"Market data error for {symbol}: {e}")
        market_data = None

    if market_data is None:
        retry_text = await t(uid, "retry")
        keyboard = [[InlineKeyboardButton(retry_text, callback_data=f"signal:{symbol}")]]
        text = await t(uid, "market_closed")
        await msg.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        return

    text = await t(uid, "analyzing2", tag=instrument["tag"], capital=f"{capital:,.0f}",
                    price=market_data["price"], count=len(market_data["candles"]))
    await msg.edit_text(text, parse_mode="Markdown")

    # ââ 2. Generate signal ââ
    try:
        signal = await generate_signal(symbol, market_data, capital)
    except Exception as e:
        logger.error(f"Signal generation error for {symbol}: {e}")
        signal = None

    if signal is None:
        retry_text = await t(uid, "retry")
        keyboard = [[InlineKeyboardButton(retry_text, callback_data=f"signal:{symbol}")]]
        text = await t(uid, "analysis_error")
        await msg.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # ââ 3. Validate signal ââ
    if signal.get("lot", 0) <= 0:
        retry_text = await t(uid, "retry")
        keyboard = [[InlineKeyboardButton(retry_text, callback_data=f"signal:{symbol}")]]
        text = await t(uid, "bad_rr")
        await msg.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # ââ 4. Save & send ââ
    await increment_signals(uid)
    await save_signal(uid, signal)
    _, remaining = await can_generate_signal(uid)

    text = await format_signal_message(uid, signal, instrument, remaining)
    await msg.edit_text(text, parse_mode="Markdown")

    new_signal_text = await t(uid, "new_signal")
    keyboard = [
        [InlineKeyboardButton(new_signal_text, callback_data="menu")],
    ]
    sep = "\u2500" * 25
    await update.message.reply_text(
        sep,
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def format_signal_message(uid: int, signal: dict, instrument: dict, remaining: int) -> str:
    """Format signal as a clean Telegram message."""
    lang = await get_language(uid)
    tx = TEXTS.get(lang, TEXTS["en"])

    d = signal["direction"]
    arrow = "\U0001F7E2" if d == "LONG" else "\U0001F534"
    dir_label = tx["buy"] if d == "LONG" else tx["sell"]

    sep = "\u2500" * 25
    return (
        f"{'=' * 28}\n"
        f"\U0001F3AF *ICT SNIPER* \u2014 {instrument['name']} ({instrument['tag']})\n"
        f"{'=' * 28}\n\n"
        f"{arrow} *{dir_label}*\n\n"
        f"\U0001F4CD *{tx['entry']}:*  `{signal['entry']}`\n"
        f"\u2705 *{tx['tp']}:*  `{signal['tp']}`\n"
        f"\u274C *{tx['sl']}:*  `{signal['sl']}`\n"
        f"\U0001F4E6 *{tx['lot']}:*  `{signal['lot']}`\n\n"
        f"{sep}\n"
        f"\U0001F4B0 *{tx['gain']}:*  `+${signal['potential_profit']:,.2f}`\n"
        f"\U0001F4CA *{tx['rr']}:*  `1 : {signal['rr']:.2f}`\n\n"
        f"{tx['signals_left']}: *{remaining}*\n"
        f"{sep}"
    )


# âââ Callback handlers âââââââââââââââââââââââââââââââââââââ

async def handle_remaining(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    used = await get_signals_today(uid)
    remaining = MAX_SIGNALS_PER_DAY - used

    menu_text = await t(uid, "menu")
    keyboard = [[InlineKeyboardButton(menu_text, callback_data="menu")]]
    text = await t(uid, "signals_today", used=used, max=MAX_SIGNALS_PER_DAY, remaining=remaining)
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))


async def handle_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await show_main_menu(update, ctx)


async def handle_changelang(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [
        [
            InlineKeyboardButton("\U0001F1EC\U0001F1E7 English", callback_data="setlang:en"),
            InlineKeyboardButton("\U0001F1F5\U0001F1F1 Polski", callback_data="setlang:pl"),
        ],
    ]
    await query.edit_message_text(
        "\U0001F310 *Choose your language / Wybierz jÄzyk:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def handle_setlang(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    lang = query.data.split(":")[1]
    await set_language(uid, lang)
    await show_main_menu(update, ctx)


# âââ Error handler ââââââââââââââââââââââââââââââââââââââââââ

async def error_handler(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Exception: {ctx.error}", exc_info=ctx.error)


# âââ Main ââââââââââââââââââââââââââââââââââââââââââââââââââ

def main():
    if not TELEGRAM_BOT_TOKEN:
        print("ERROR: TELEGRAM_BOT_TOKEN missing in .env")
        return

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    # Error handler
    app.add_error_handler(error_handler)

    # License conversation
    conv = ConversationHandler(
        entry_points=[CommandHandler("start", cmd_start)],
        states={
            AWAITING_LICENSE: [
                CallbackQueryHandler(handle_lang_choice, pattern=r"^lang:"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_license),
            ],
        },
        fallbacks=[CommandHandler("start", cmd_start)],
    )
    app.add_handler(conv)

    # Commands
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("gen_licenses", cmd_gen_licenses))
    app.add_handler(CommandHandler("reset", cmd_reset))

    # Callbacks
    app.add_handler(CallbackQueryHandler(handle_lang_choice, pattern=r"^lang:"))
    app.add_handler(CallbackQueryHandler(handle_signal_button, pattern=r"^signal:"))
    app.add_handler(CallbackQueryHandler(handle_remaining, pattern=r"^remaining$"))
    app.add_handler(CallbackQueryHandler(handle_changelang, pattern=r"^changelang$"))
    app.add_handler(CallbackQueryHandler(handle_setlang, pattern=r"^setlang:"))
    app.add_handler(CallbackQueryHandler(handle_menu, pattern=r"^menu$"))

    # Capital text input (catch-all for text)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_capital_input))

    logger.info("ICT Sniper Bot started!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
