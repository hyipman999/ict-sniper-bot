"""
ICT SNIPER BOT — Telegram Bot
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

# Admin Telegram IDs (ajouter les tiens ici ou via env)
import os
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_TELEGRAM_IDS", "").split(",") if x.strip()]


# ─── /start ─────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if await is_user_licensed(uid):
        await show_main_menu(update, ctx)
        return ConversationHandler.END
    else:
        await update.message.reply_text(
            "\U0001F3AF *ICT SNIPER BOT*\n\n"
            "Bienvenue ! Envoie ta clé de licence pour commencer.\n\n"
            "Format : `ICT-XXXXXXXX-XXXX`",
            parse_mode="Markdown",
        )
        return AWAITING_LICENSE


async def handle_license(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    key = update.message.text.strip().upper()

    if await activate_license(key, uid):
        await update.message.reply_text(
            "\u2705 Licence activée !\n\n"
            f"Tu as *{MAX_SIGNALS_PER_DAY} signaux par jour*.\n"
            "Utilise le menu ci-dessous.",
            parse_mode="Markdown",
        )
        await show_main_menu(update, ctx)
        return ConversationHandler.END
    else:
        await update.message.reply_text(
            "\u274C Licence invalide ou déjà utilisée.\n"
            "Vérifie et renvoie ta clé :"
        )
        return AWAITING_LICENSE


# ─── /help ──────────────────────────────────────────────────

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "\U0001F3AF *ICT SNIPER BOT*\n\n"
        "*Commandes :*\n"
        "/start — Activer ta licence ou ouvrir le menu\n"
        "/help — Aide\n"
        "/status — Signaux restants aujourd'hui\n\n"
        "*Comment ça marche :*\n"
        "1. Choisis Gold ou Bitcoin\n"
        "2. Entre ton capital en $\n"
        "3. Reçois ton signal ICT : Entry, TP, SL, Lot\n\n"
        f"*Limite :* {MAX_SIGNALS_PER_DAY} signaux / jour\n"
        "*Risque :* 10% du capital par trade",
        parse_mode="Markdown",
    )


# ─── /status ────────────────────────────────────────────────

async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not await is_user_licensed(uid):
        await update.message.reply_text("\u274C Pas de licence active. /start")
        return
    used = await get_signals_today(uid)
    remaining = MAX_SIGNALS_PER_DAY - used
    await update.message.reply_text(
        f"\U0001F4CA *Signaux aujourd'hui*\n\n"
        f"Utilisés : *{used}* / {MAX_SIGNALS_PER_DAY}\n"
        f"Restants : *{remaining}*",
        parse_mode="Markdown",
    )


# ─── /gen_licenses (admin) ──────────────────────────────────

async def cmd_gen_licenses(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if ADMIN_IDS and uid not in ADMIN_IDS:
        await update.message.reply_text("\u274C Réservé aux admins.")
        return

    # Parse count from args
    count = 200
    if ctx.args:
        try:
            count = int(ctx.args[0])
            count = min(max(count, 1), 1000)
        except ValueError:
            pass

    msg = await update.message.reply_text(f"\u23F3 Génération de {count} licences...")
    keys = await generate_licenses(count)

    # Send as file
    text = "\n".join(keys)
    from io import BytesIO
    buf = BytesIO(text.encode())
    buf.name = "licenses.txt"
    await update.message.reply_document(
        document=buf,
        caption=f"\u2705 {len(keys)} licences générées",
    )
    await msg.delete()


# ─── Main menu ──────────────────────────────────────────────

async def show_main_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [
            InlineKeyboardButton("\U0001F947 Signal GOLD", callback_data="signal:XAUUSD"),
            InlineKeyboardButton("\u20BF Signal BTC", callback_data="signal:BTCUSD"),
        ],
        [InlineKeyboardButton("\U0001F4CA Signaux restants", callback_data="remaining")],
    ]
    text = (
        "\U0001F3AF *ICT SNIPER*\n\n"
        "Choisis un instrument :"
    )
    if update.callback_query:
        await update.callback_query.edit_message_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
    elif update.message:
        await update.message.reply_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )


# ─── Signal flow ────────────────────────────────────────────

async def handle_signal_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id

    if not await is_user_licensed(uid):
        await query.edit_message_text("\u274C Pas de licence active. Envoie /start")
        return

    symbol = query.data.split(":")[1]
    if symbol not in INSTRUMENTS:
        await query.edit_message_text("\u274C Instrument inconnu.")
        return

    ctx.user_data["pending_symbol"] = symbol

    instrument = INSTRUMENTS[symbol]
    allowed, remaining = await can_generate_signal(uid)
    if not allowed:
        await query.edit_message_text(
            f"\u26A0\uFE0F Limite atteinte ({MAX_SIGNALS_PER_DAY} signaux/jour).\n"
            "Reviens demain !"
        )
        return

    await query.edit_message_text(
        f"{instrument['emoji']} *{symbol}*\n\n"
        f"Signaux restants : *{remaining}*\n\n"
        "Envoie ton *capital en $* :\n"
        "(ex: `2300` ou `500`)",
        parse_mode="Markdown",
    )
    ctx.user_data["state"] = "awaiting_capital"


async def handle_capital_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if ctx.user_data.get("state") != "awaiting_capital":
        return

    uid = update.effective_user.id
    raw = update.message.text.strip().replace(",", ".").replace("$", "").replace(" ", "")

    try:
        capital = float(raw)
    except ValueError:
        await update.message.reply_text("Envoie un nombre valide (ex: `2300`)", parse_mode="Markdown")
        return

    if capital < 10:
        await update.message.reply_text("\u26A0\uFE0F Capital minimum : *$10*", parse_mode="Markdown")
        return
    if capital > 10_000_000:
        await update.message.reply_text("\u26A0\uFE0F Capital maximum : *$10 000 000*", parse_mode="Markdown")
        return

    symbol = ctx.user_data.get("pending_symbol", "XAUUSD")
    ctx.user_data["state"] = None

    instrument = INSTRUMENTS[symbol]
    msg = await update.message.reply_text(
        f"\u23F3 Analyse ICT *{instrument['tag']} M1*...\n"
        f"Capital : *${capital:,.0f}*\n\n"
        "_Récupération des données de marché..._",
        parse_mode="Markdown",
    )

    # ── 1. Get market data ──
    try:
        market_data = await get_market_data(symbol)
    except Exception as e:
        logger.error(f"Market data error for {symbol}: {e}")
        market_data = None

    if market_data is None:
        keyboard = [[InlineKeyboardButton("\U0001F504 Réessayer", callback_data=f"signal:{symbol}")]]
        await msg.edit_text(
            "\u274C Données de marché indisponibles.\n"
            "Le marché est peut-être fermé. Réessaie.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    await msg.edit_text(
        f"\u23F3 Analyse ICT *{instrument['tag']} M1*...\n"
        f"Capital : *${capital:,.0f}*\n"
        f"Prix : *{market_data['price']}*\n\n"
        f"_Analyse de {len(market_data['candles'])} bougies M1..._",
        parse_mode="Markdown",
    )

    # ── 2. Generate signal ──
    try:
        signal = await generate_signal(symbol, market_data, capital)
    except Exception as e:
        logger.error(f"Signal generation error for {symbol}: {e}")
        signal = None

    if signal is None:
        keyboard = [[InlineKeyboardButton("\U0001F504 Réessayer", callback_data=f"signal:{symbol}")]]
        await msg.edit_text(
            "\u274C Erreur lors de l'analyse. Réessaie.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    # ── 3. Validate signal ──
    if signal.get("lot", 0) <= 0 or signal.get("rr", 0) < 1.5:
        keyboard = [[InlineKeyboardButton("\U0001F504 Réessayer", callback_data=f"signal:{symbol}")]]
        await msg.edit_text(
            "\u26A0\uFE0F Pas de setup ICT valide en ce moment (RR insuffisant).\n"
            "Réessaie dans quelques minutes.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    # ── 4. Save & send ──
    await increment_signals(uid)
    await save_signal(uid, signal)
    _, remaining = await can_generate_signal(uid)

    text = format_signal_message(signal, instrument, remaining)
    await msg.edit_text(text, parse_mode="Markdown")

    keyboard = [
        [InlineKeyboardButton("\U0001F504 Nouveau signal", callback_data="menu")],
    ]
    await update.message.reply_text(
        "\u2500" * 25,
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


def format_signal_message(signal: dict, instrument: dict, remaining: int) -> str:
    """Format signal as a clean Telegram message."""
    d = signal["direction"]
    arrow = "\U0001F7E2" if d == "LONG" else "\U0001F534"
    dir_label = "LONG \u2191" if d == "LONG" else "SHORT \u2193"

    return (
        f"{'=' * 28}\n"
        f"\U0001F3AF *ICT SNIPER* — {instrument['tag']} \u00B7 M1\n"
        f"{'=' * 28}\n\n"
        f"{arrow} *{signal['symbol']}  {dir_label}*\n\n"
        f"\U0001F4CD *Entry :*  `{signal['entry']}`\n"
        f"\u2705 *TP :*       `{signal['tp']}`\n"
        f"\u274C *SL :*       `{signal['sl']}`\n"
        f"\U0001F4E6 *Lot :*      `{signal['lot']}`\n\n"
        f"\u2500" * 20 + "\n"
        f"\U0001F4B0 *Gain :*   `+${signal['potential_profit']:,.2f}`\n"
        f"\U0001F4B8 *Perte :*  `-${signal['potential_loss']:,.2f}`\n"
        f"\U0001F4CA *RR :*     `1 : {signal['rr']:.2f}`\n\n"
        f"\U0001F4AC _{signal.get('analysis', '')}_\n\n"
        f"Signaux restants : *{remaining}*"
    )


# ─── Callback handlers ─────────────────────────────────────

async def handle_remaining(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    used = await get_signals_today(uid)
    remaining = MAX_SIGNALS_PER_DAY - used

    keyboard = [[InlineKeyboardButton("\u2B05\uFE0F Menu", callback_data="menu")]]
    await query.edit_message_text(
        f"\U0001F4CA *Signaux aujourd'hui*\n\n"
        f"Utilisés : *{used}* / {MAX_SIGNALS_PER_DAY}\n"
        f"Restants : *{remaining}*",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def handle_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await show_main_menu(update, ctx)


# ─── Error handler ──────────────────────────────────────────

async def error_handler(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Exception: {ctx.error}", exc_info=ctx.error)


# ─── Main ──────────────────────────────────────────────────

def main():
    if not TELEGRAM_BOT_TOKEN:
        print("ERREUR: TELEGRAM_BOT_TOKEN manquant dans .env")
        return

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    # Error handler
    app.add_error_handler(error_handler)

    # License conversation
    conv = ConversationHandler(
        entry_points=[CommandHandler("start", cmd_start)],
        states={
            AWAITING_LICENSE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_license)
            ],
        },
        fallbacks=[CommandHandler("start", cmd_start)],
    )
    app.add_handler(conv)

    # Commands
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("gen_licenses", cmd_gen_licenses))

    # Callbacks
    app.add_handler(CallbackQueryHandler(handle_signal_button, pattern=r"^signal:"))
    app.add_handler(CallbackQueryHandler(handle_remaining, pattern=r"^remaining$"))
    app.add_handler(CallbackQueryHandler(handle_menu, pattern=r"^menu$"))

    # Capital text input (catch-all for text)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_capital_input))

    logger.info("ICT Sniper Bot started!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
