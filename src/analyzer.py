import time
from datetime import datetime, timezone


def _sma(values: list[float], length: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) < length:
        return out
    window_sum = sum(values[:length])
    out[length - 1] = window_sum / length
    for i in range(length, len(values)):
        window_sum += values[i] - values[i - length]
        out[i] = window_sum / length
    return out


def _ema(values: list[float], length: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) < length:
        return out
    alpha = 2.0 / (length + 1)
    prev = sum(values[:length]) / length  # ilk değer: SMA
    out[length - 1] = prev
    for i in range(length, len(values)):
        prev = alpha * values[i] + (1 - alpha) * prev
        out[i] = prev
    return out


def _percentile_linear(values: list[float], pct: float) -> float:
    """Doğrusal enterpolasyonlu yüzdelik (pct: 0-100)."""
    data = sorted(values)
    if not data:
        raise ValueError("boş veri")
    if len(data) == 1:
        return data[0]
    pos = (pct / 100.0) * (len(data) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(data) - 1)
    frac = pos - lo
    return data[lo] + (data[hi] - data[lo]) * frac


def analyze_indicator(
    candles: list[dict],
    ma_type: str = "EMA",
    ma_len: int = 200,
    use_close_cross: bool = True,
    lookback_1y: int = 365,
    vol_pctile: float = 95.0,
    only_both_alert: bool = False,
) -> dict:
    """
    Günlük mumlar üzerinde:
      1) Fiyatın 200 günlük hareketli ortalamayı (EMA/SMA) yukarı/aşağı kesmesi
      2) Son günün hacminin son 1 yıllık hacimlerin vol_pctile yüzdeliğini aşması
    kontrol eder.
    only_both_alert=True ise sadece ikisi birlikte olunca sinyal verir.
    """
    # Henüz kapanmamış bugünün mumunu çıkar
    today_start = int(time.time()) // 86400 * 86400
    closed = [c for c in candles if int(c["open_time"]) // 1000 < today_start]

    if len(closed) < ma_len + 2:
        raise ValueError("Yetersiz bar sayısı")

    closes = [c["close"] for c in closed]
    highs = [c["high"] for c in closed]
    lows = [c["low"] for c in closed]
    volumes = [c["volume"] for c in closed]

    ma_func = _ema if ma_type.upper() == "EMA" else _sma
    ma = ma_func(closes, ma_len)

    ma_now, ma_prev = ma[-1], ma[-2]
    if ma_now is None or ma_prev is None:
        raise ValueError("MA hesaplanamadı")

    if use_close_cross:
        up_now, up_prev = closes[-1], closes[-2]
        dn_now, dn_prev = closes[-1], closes[-2]
    else:
        up_now, up_prev = highs[-1], highs[-2]
        dn_now, dn_prev = lows[-1], lows[-2]

    cross_up = up_prev <= ma_prev and up_now > ma_now
    cross_down = dn_prev >= ma_prev and dn_now < ma_now

    signal = ""
    if cross_up:
        signal = f"{ma_len}D {ma_type.upper()} YUKARI KESTİ"
    elif cross_down:
        signal = f"{ma_len}D {ma_type.upper()} AŞAĞI KESTİ"

    window = volumes[-lookback_1y:]
    vol_threshold = _percentile_linear(window, vol_pctile)
    high_vol_1y = volumes[-1] >= vol_threshold and volumes[-1] > 0

    has_cross = bool(signal)
    if only_both_alert:
        has_alert = has_cross and high_vol_1y
    else:
        has_alert = has_cross

    last_day = datetime.fromtimestamp(
        int(closed[-1]["open_time"]) // 1000, tz=timezone.utc
    ).strftime("%Y-%m-%d")
    alert_key = f"{signal}|{last_day}|{int(high_vol_1y)}" if has_alert else ""

    return {
        "has_alert": has_alert,
        "alert_key": alert_key,
        "signal": signal,
        "high_vol_1y": high_vol_1y,
        "close": closes[-1],
        "ma200": ma_now,
    }
