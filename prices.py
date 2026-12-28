"""
ICT SNIPER BOT — Market data via Twelve Data API
Récupère prix actuel + bougies M1 pour analyse ICT.
"""
import asyncio
import httpx
from config import TWELVE_DATA_API_KEY

BASE_URL = "https://api.twelvedata.com"

SYMBOL_MAP = {
    "XAUUSD": "XAU/USD",
    "BTCUSD": "BTC/USD",
}


async def get_market_data(symbol: str) -> dict | None:
    """
    Récupère en parallèle :
    - Prix actuel (= Entry)
    - 60 dernières bougies M1 (1h de données pour analyse ICT)
    Coût : 2 crédits Twelve Data
    """
    td_symbol = SYMBOL_MAP.get(symbol, symbol)

    async with httpx.AsyncClient(timeout=15) as client:
        params_base = {"apikey": TWELVE_DATA_API_KEY}

        try:
            price_resp, m1_resp = await asyncio.gather(
                client.get(f"{BASE_URL}/price", params={
                    **params_base, "symbol": td_symbol,
                }),
                client.get(f"{BASE_URL}/time_series", params={
                    **params_base,
                    "symbol": td_symbol,
                    "interval": "1min",
                    "outputsize": "60",
                    "order": "ASC",
                }),
            )

            price_data = price_resp.json()
            m1_data = m1_resp.json()

            if price_data.get("status") == "error":
                print(f"Price error: {price_data.get('message')}")
                return None

            current_price = round(float(price_data["price"]), 2)

            # Parse M1 candles
            candles = []
            if "values" in m1_data:
                for v in m1_data["values"]:
                    candles.append({
                        "time": v["datetime"],
                        "o": round(float(v["open"]), 2),
                        "h": round(float(v["high"]), 2),
                        "l": round(float(v["low"]), 2),
                        "c": round(float(v["close"]), 2),
                    })

            if not candles:
                return None

            all_highs = [c["h"] for c in candles]
            all_lows = [c["l"] for c in candles]

            return {
                "symbol": symbol,
                "price": current_price,
                "candles": candles,
                "session_high": max(all_highs),
                "session_low": min(all_lows),
                "eq_level": round((max(all_highs) + min(all_lows)) / 2, 2),
            }

        except Exception as e:
            print(f"Market data error: {e}")
            return None
