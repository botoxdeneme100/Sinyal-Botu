import json
import os
import requests


STATE_PATH = "data/state.json"


def load_state() -> dict:
    default_state = {
        "last_alert_key": None,
        "last_signal": "NÖTR",
        "last_price": None,
        "last_ma200": None,
        "last_vol_threshold": None,
        "last_run": None,
    }
    if not os.path.exists(STATE_PATH):
        return default_state
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    default_state.update(data)
    return default_state


def save_state(state: dict) -> None:
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def fetch_daily_ohlcv(symbol: str = "BTCUSDT", limit: int = 450) -> list[dict]:
    """Günlük (1d) mum verilerini çeker; son mum henüz kapanmamışsa ayrıca işaretler."""
    url = "https://api.binance.com/api/v3/klines"
    params = {
        "symbol": symbol.upper(),
        "interval": "1d",
        "limit": limit,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    raw_candles = resp.json()

    candles = []
    for row in raw_candles:
        candles.append(
            {
                "open_time": int(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
                "close_time": int(row[6]),
            }
        )
    return candles
