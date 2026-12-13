import json
import os
import threading
import time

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


def fetch_top_symbols_cmc(
    api_key: str | None,
    limit: int = 50000,
    min_volume_24h: float = 0.0,
    min_volume_change_24h: float | None = None,
) -> list[str]:
    """
    CoinMarketCap'ten tüm aktif coinleri sayfalayarak çeker.
    - limit: en fazla kaç sembol alınacağı (büyük verirsen hepsi gelir)
    - min_volume_24h: 24s USD hacmi bu değerin altındaki coinler elenir
    CMC başarısız olursa CoinGecko ve CryptoCompare listelerine düşer.
    """
    symbols: list[str] = []
    seen: set[str] = set()

    if api_key and api_key.strip():
        url = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest"
        headers = {"X-CMC_PRO_API_KEY": api_key.strip()}
        batch_size = 1000
        start = 1

        try:
            while True:
                params = {"start": start, "limit": batch_size, "convert": "USD"}
                resp = requests.get(url, headers=headers, params=params, timeout=40)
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
                    usd = (item.get("quote") or {}).get("USD") or {}
                    vol = usd.get("volume_24h") or 0
                    vol_chg = usd.get("volume_change_24h")
                    if not sym or sym in seen or vol < min_volume_24h:
                        continue
                    # İsteğe bağlı ön eleme: 24s hacim değişimi eşiğin altındaysa atla
                    if min_volume_change_24h is not None and (
                        vol_chg is None or vol_chg < min_volume_change_24h
                    ):
                        continue
                    seen.add(sym)
                    symbols.append(sym)
                    if len(symbols) >= limit:
                        return symbols

                if len(items) < batch_size:
                    break
                start += len(items)
                time.sleep(2)  # dakikalık limite takılmamak için

            if symbols:
                return symbols
        except requests.RequestException:
            symbols = []
            seen = set()

    # 1. Yedek: CoinGecko markets listesi (sayfa başı 250 coin)
    cg_url = "https://api.coingecko.com/api/v3/coins/markets"
    per_page = 250
    max_pages = max(1, (min(limit, 5000) + per_page - 1) // per_page)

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
                vol = row.get("total_volume") or 0
                if not sym or sym in seen or vol < min_volume_24h:
                    continue
                seen.add(sym)
                symbols.append(sym)
                if len(symbols) >= limit:
                    return symbols
        except requests.RequestException:
            break

    # 2. Yedek: CryptoCompare genel coin listesi (hacim bilgisi yok, filtre uygulanmaz)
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


_cc_lock = threading.Lock()
_cc_last_call = 0.0


def _cc_throttle() -> None:
    """CryptoCompare isteklerini saniyede CC_MAX_PER_SEC ile sınırlar (tüm thread'ler için ortak)."""
    global _cc_last_call
    gap = 1.0 / float(os.environ.get("CC_MAX_PER_SEC", "5"))
    with _cc_lock:
        wait = _cc_last_call + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _cc_last_call = time.monotonic()


def fetch_daily_ohlcv(symbol: str, limit: int = 450) -> list[dict]:
    """Verilen kripto sembolü için USD bazlı günlük (1d) mum serisini çeker."""
    url = "https://min-api.cryptocompare.com/data/v2/histoday"
    params = {
        "fsym": symbol.upper(),
        "tsym": "USD",
        "limit": max(limit - 1, 370),
    }
    headers = {}
    cc_key = os.environ.get("CRYPTOCOMPARE_API_KEY", "").strip()
    if cc_key:
        headers["authorization"] = f"Apikey {cc_key}"

    payload: dict = {}
    for attempt in range(4):
        _cc_throttle()
        resp = requests.get(url, params=params, headers=headers, timeout=20)
        if resp.status_code != 429:
            resp.raise_for_status()
            payload = resp.json()
            if payload.get("Type") != 99:  # 99 = rate limit aşıldı
                break
        time.sleep(5 * (2 ** attempt))
    else:
        raise RuntimeError(f"{symbol}: rate limit aşıldı")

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
