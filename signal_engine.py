"""
ICT SNIPER BOT — Signal generation via Anthropic Claude API
Reçoit les bougies M1 de Twelve Data et génère un signal ICT.
"""
import json
import math
import re
import logging
import anthropic
from config import ANTHROPIC_API_KEY, ANTHROPIC_MODEL, INSTRUMENTS

# Risk parameters
SL_RISK_PERCENT = 0.50   # SL hit = lose 50% of capital
TP_GAIN_PERCENT = 0.05   # TP hit = gain 5% of capital

logger = logging.getLogger("ict-sniper.signal")

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    return _client


SYSTEM_PROMPT = """Tu es un analyste ICT (Inner Circle Trader) expert.
Tu reçois les 60 dernières bougies M1 d'un instrument avec le prix actuel.
Tu dois analyser ces données et fournir UN signal de trading.

Analyse selon les 4 piliers ICT :
1. STRUCTURE : identifie HH, HL, LH, LL. Détermine le trend M1.
2. LIQUIDITE : repère les BSL (Buy-Side Liquidity) et SSL (Sell-Side Liquidity).
   Niveaux collectés ou encore ouverts.
3. FVG : identifie les Fair Value Gaps non-mitigées dans les bougies.
4. PREMIUM/DISCOUNT : le prix est-il au-dessus ou en-dessous de l'EQ 50% du range ?

Règles du trade :
- Entry = prix actuel (obligatoire, ne pas modifier).
- HTF Bias = bullish par défaut → LONG. SHORT uniquement si le biais est clairement bearish.
- SL = derrière le dernier point structurel significatif + petit buffer.
  Le SL doit être assez large pour que le trade ait le temps de vivre
  (la personne doit avoir le temps de copier le trade sans que le SL soit touché),
  mais pas excessivement large non plus.
  XAUUSD : SL entre 10 et 25 points de distance.
  BTCUSD : SL entre 500 et 2000 points de distance.
- NE PAS calculer le TP, le lot, ni le RR. Le serveur les calculera.
- Donne uniquement direction, entry, sl et analysis.

Réponds UNIQUEMENT en JSON valide, sans aucun texte avant ou après :
{
  "direction": "LONG",
  "entry": 3596.84,
  "sl": 3582.50,
  "analysis": "BOS bullish confirmé, entry en discount sous EQ, SL sous dernier LL structurel"
}"""


def _format_candles(candles: list[dict]) -> str:
    """Format candles as compact text for the prompt."""
    lines = []
    for c in candles:
        lines.append(f"{c['time']} | O:{c['o']} H:{c['h']} L:{c['l']} C:{c['c']}")
    return "\n".join(lines)


def _extract_json(text: str) -> dict:
    """Extract JSON from Claude's response, handling markdown wrapping."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
        text = text.strip()
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        return json.loads(match.group())
    raise ValueError(f"No JSON found in response: {text[:200]}")


async def generate_signal(
    symbol: str,
    market_data: dict,
    capital: float,
) -> dict | None:
    """Generate an ICT signal from M1 candle data."""
    instrument = INSTRUMENTS[symbol]
    price = market_data["price"]
    candles = market_data["candles"]

    candles_text = _format_candles(candles)

    user_msg = (
        f"Instrument: {symbol} ({instrument['name']})\n"
        f"Prix actuel (= Entry): {price}\n"
        f"Capital: ${capital:.2f}\n"
        f"Contract size: {instrument['contract_size']}\n"
        f"Session High: {market_data['session_high']}\n"
        f"Session Low: {market_data['session_low']}\n"
        f"EQ (50%): {market_data['eq_level']}\n\n"
        f"=== 60 dernières bougies M1 ===\n"
        f"{candles_text}\n\n"
        f"Analyse ces bougies selon les 4 piliers ICT. "
        f"Donne uniquement direction, entry, sl et analysis. "
        f"Le serveur calculera TP, lot et RR."
    )

    try:
        client = _get_client()
        response = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
            thinking={"type": "disabled"},
        )

        raw = None
        for block in response.content:
            if hasattr(block, 'text'):
                raw = block.text
                break
        if raw is None:
            logger.error(f"No text block in response: {[type(b).__name__ for b in response.content]}")
            return None
        signal = _extract_json(raw)

        signal["entry"] = price
        signal["symbol"] = symbol
        signal["capital"] = capital

        sl_dist = abs(signal["entry"] - signal["sl"])
        cs = instrument["contract_size"]

        if sl_dist <= 0:
            logger.warning(f"Invalid SL distance: {sl_dist}")
            return None

        raw_lot = (capital * SL_RISK_PERCENT) / (sl_dist * cs)
        signal["lot"] = math.floor(raw_lot * 100) / 100

        if signal["lot"] <= 0:
            logger.warning(f"Lot too small: {raw_lot}")
            return None

        tp_dist = (capital * TP_GAIN_PERCENT) / (signal["lot"] * cs)
        tp_dist = round(tp_dist, instrument.get("decimals", 2))

        direction = signal.get("direction", "LONG").upper()
        if direction == "LONG":
            signal["tp"] = round(signal["entry"] + tp_dist, instrument.get("decimals", 2))
        else:
            signal["tp"] = round(signal["entry"] - tp_dist, instrument.get("decimals", 2))

        signal["sl_distance"] = round(sl_dist, 2)
        signal["tp_distance"] = round(tp_dist, 2)
        signal["rr"] = round(tp_dist / sl_dist, 2) if sl_dist > 0 else 0
        signal["potential_loss"] = round(signal["lot"] * sl_dist * cs, 2)
        signal["potential_profit"] = round(signal["lot"] * tp_dist * cs, 2)
        signal["capital_after_tp"] = round(capital + signal["potential_profit"], 2)
        signal["capital_after_sl"] = round(capital - signal["potential_loss"], 2)

        logger.info(
            f"Signal {symbol}: {signal['direction']} entry={signal['entry']} "
            f"sl={signal['sl']} tp={signal['tp']} lot={signal['lot']} rr={signal['rr']}"
        )
        return signal

    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error: {e}")
        return None
    except anthropic.APIError as e:
        logger.error(f"Anthropic API error ({type(e).__name__}): status={getattr(e, 'status_code', '?')} msg={e}")
        return None
    except Exception as e:
        logger.error(f"Signal generation error ({type(e).__name__}): {e}", exc_info=True)
        return None
