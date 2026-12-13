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


def fetch_top_symbols_cmc(api_key: str | None, limit: int = 5000) -> list[str]:
    """Önce CoinMarketCap üzerinden listeyi dener; 401/hata olursa ücretsiz genel listelere geçer."""
    symbols: list[str] = []
    seen: set[str] = set()

    if api_key and api_key.strip():
        url = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest"
        headers = {"X-CMC_PRO_API_KEY": api_key.strip()}
        batch_size = min(limit, 500)
        start = 1

        try:
            while len(symbols) < limit:
                current_limit = min(batch_size, limit - len(symbols))
                params = {
                    "start": start,
                    "limit": current_limit,
                    "convert": "USD",
                }
                resp = requests.get(url, headers=headers, params=params, timeout=25)
                if resp.status_code == 401:
                    symbols = []
                    seen = set()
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

            if symbols:
                return symbols
        except requests.RequestException:
            symbols = []
            seen = set()

    # 1. Yedek: CoinGecko markets listesi (sayfa başı 250 coin)
    cg_url = "https://api.coingecko.com/api/v3/coins/markets"
    per_page = 250
    max_pages = max(1, (limit + per_page - 1) // per_page)

    for page in range(1, max_pages + 1):
        try:
            resp = requests.get(
                cg_url,
                params={
                    "vs_currency": "usd",
                    "order": "market_cap_desc",
                    "per_page": per_page,
                    "page": page,
                    "sparkline": "false",
                },
                timeout=20,
            )
            if resp.status_code == 429:
                break
            resp.raise_for_status()
            rows = resp.json()
            if not rows:
                break

            for row in rows:
                sym = str(row.get("symbol", "")).upper().strip()
                if sym and sym not in seen:
                    seen.add(sym)
                    symbols.append(sym)
                    if len(symbols) >= limit:
                        return symbols
        except requests.RequestException:
            break

    # 2. Yedek: CryptoCompare genel coin listesi (5000 sembol tamamlama)
    if len(symbols) < limit:
        try:
            cc_resp = requests.get(
                "https://min-api.cryptocompare.com/data/all/coinlist",
                params={"summary": "true"},
                timeout=25,
            )
            cc_resp.raise_for_status()
            data_map = cc_resp.json().get("Data", {})
            ranked = sorted(
                data_map.values(),
                key=lambda x: int(x.get("SortOrder", 999999)),
            )
            for item in ranked:
                sym = str(item.get("Symbol", "")).upper().strip()
                if sym and sym not in seen:
                    seen.add(sym)
                    symbols.append(sym)
                    if len(symbols) >= limit:
                        break
        except requests.RequestException:
            pass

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
