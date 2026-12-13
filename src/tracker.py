import json
import os
import requests


STATE_PATH = "data/state.json"


def load_state() -> dict:
    default_state = {
        "last_alerts": {},
        "last_run": None,
    }
    if not os.path.exists(STATE_PATH):
        return default_state
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    if "last_alerts" not in data or not isinstance(data["last_alerts"], dict):
        data["last_alerts"] = {}
    default_state.update(data)
    return default_state


def save_state(state: dict) -> None:
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def fetch_top_symbols_cmc(api_key: str, limit: int = 5000) -> list[str]:
    """CoinMarketCap listings/latest üzerinden ilk N sembolü döner."""
    url = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest"
    headers = {"X-CMC_PRO_API_KEY": api_key}

    symbols: list[str] = []
    seen: set[str] = set()
    batch_size = min(limit, 500)
    start = 1

    while len(symbols) < limit:
        current_limit = min(batch_size, limit - len(symbols))
        params = {
            "start": start,
            "limit": current_limit,
            "convert": "USD",
        }
        resp = requests.get(url, headers=headers, params=params, timeout=25)
        if resp.status_code != 200 and start > 1:
            break
        resp.raise_for_status()
        items = resp.json().get("data", [])
        if not items:
            break

        for item in items:
            sym = str(item.get("symbol", "")).upper().strip()
            if sym and sym not in seen:
                seen.add(sym)
                symbols.append(sym)
                if len(symbols) >= limit:
                    break

        if len(items) < current_limit:
            break
        start += len(items)

    return symbols


def fetch_daily_ohlcv(symbol: str, limit: int = 450) -> list[dict]:
    """Verilen kripto sembolü için USD bazlı günlük (1d) mum serisini çeker."""
    url = "https://min-api.cryptocompare.com/data/v2/histoday"
    params = {
        "fsym": symbol.upper(),
        "tsym": "USD",
        "limit": max(limit - 1, 370),
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    payload = resp.json()

    if payload.get("Response") != "Success":
        raise RuntimeError(f"{symbol}: {payload.get('Message', 'Veri alınamadı')}")

    raw_list = payload.get("Data", {}).get("Data", [])
    candles = []
    for row in raw_list:
        open_ts = int(row["time"]) * 1000
        candles.append(
            {
                "open_time": open_ts,
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": float(row["volumefrom"]),
                "close_time": open_ts + 86399999,
            }
        )
    return candles[-limit:]
