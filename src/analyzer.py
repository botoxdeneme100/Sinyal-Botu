import numpy as np


def compute_sma(values: list[float], period: int) -> np.ndarray:
    arr = np.asarray(values, dtype=np.float64)
    out = np.full(len(arr), np.nan, dtype=np.float64)
    if len(arr) < period:
        return out
    csum = np.cumsum(np.insert(arr, 0, 0.0))
    sma_vals = (csum[period:] - csum[:-period]) / period
    out[period - 1 :] = sma_vals
    return out


def compute_ema(values: list[float], period: int) -> np.ndarray:
    arr = np.asarray(values, dtype=np.float64)
    out = np.full(len(arr), np.nan, dtype=np.float64)
    if len(arr) < period:
        return out
    alpha = 2.0 / (period + 1.0)
    ema_prev = float(np.mean(arr[:period]))
    out[period - 1] = ema_prev
    for i in range(period, len(arr)):
        ema_prev = (arr[i] - ema_prev) * alpha + ema_prev
        out[i] = ema_prev
    return out


def percentile_nearest_rank(values: np.ndarray, pct: float) -> float:
    valid = values[~np.isnan(values)]
    if len(valid) == 0:
        return float("nan")
    sorted_vals = np.sort(valid)
    rank = int(np.ceil((pct / 100.0) * len(sorted_vals)))
    idx = max(0, min(len(sorted_vals) - 1, rank - 1))
    return float(sorted_vals[idx])


def analyze_indicator(
    candles: list[dict],
    ma_type: str = "EMA",
    ma_len: int = 200,
    use_close_cross: bool = True,
    lookback_1y: int = 365,
    vol_pctile: float = 95.0,
    only_both_alert: bool = False,
) -> dict:
    min_needed = max(ma_len + 3, lookback_1y + 2)
    if len(candles) < min_needed:
        raise ValueError(
            f"Yeterli günlük mum yok: {len(candles)} bulundu, en az {min_needed} gerekli."
        )

    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    volumes = np.asarray([c["volume"] for c in candles], dtype=np.float64)

    ma_series = (
        compute_ema(closes, ma_len)
        if ma_type.upper() == "EMA"
        else compute_sma(closes, ma_len)
    )

    # Son bar (-1) ve bir önceki bar (-2) üzerinden değerlendirme
    idx = -1
    prev_idx = -2

    close_curr = closes[idx]
    close_prev = closes[prev_idx]
    low_curr = lows[idx]
    high_curr = highs[idx]
    vol_curr = float(volumes[idx])
    vol_prev = float(volumes[prev_idx])

    ma_curr = float(ma_series[idx])
    ma_prev = float(ma_series[prev_idx])

    # Son lookback_1y barlık hacim penceresi (mevcut bar ve önceki bar için)
    win_curr = volumes[-lookback_1y:]
    win_prev = volumes[-lookback_1y - 1 : -1]

    vol_thresh_curr = percentile_nearest_rank(win_curr, vol_pctile)
    vol_thresh_prev = percentile_nearest_rank(win_prev, vol_pctile)

    high_vol_curr = bool(vol_curr > 0 and vol_curr >= vol_thresh_curr)
    high_vol_prev = bool(vol_prev > 0 and vol_prev >= vol_thresh_prev)

    if use_close_cross:
        bull_cross = bool(close_prev <= ma_prev and close_curr > ma_curr)
        bear_cross = bool(close_prev >= ma_prev and close_curr < ma_curr)
    else:
        bull_cross = bool(
            low_curr <= ma_curr and close_curr > ma_curr and close_prev <= ma_prev
        )
        bear_cross = bool(
            high_curr >= ma_curr and close_curr < ma_curr and close_prev >= ma_prev
        )

    strong_bull = bull_cross and high_vol_curr
    strong_bear = bear_cross and high_vol_curr
    vol_alert_cond = high_vol_curr and (not high_vol_prev)

    bull_alert = strong_bull if only_both_alert else bull_cross
    bear_alert = strong_bear if only_both_alert else bear_cross

    if strong_bull:
        signal = "GÜÇLÜ AL (200D KIRILIM + 1Y HACİM)"
    elif strong_bear:
        signal = "GÜÇLÜ SAT (200D KIRILIM + 1Y HACİM)"
    elif bull_cross:
        signal = "200D YUKARI KIRILIM"
    elif bear_cross:
        signal = "200D AŞAĞI KIRILIM"
    elif vol_alert_cond:
        signal = "1Y YÜKSEK HACİM GİRİŞİ"
    else:
        signal = "NÖTR"

    has_alert = bool(bull_alert or bear_alert or vol_alert_cond or strong_bull or strong_bear)
    candle_ts = candles[idx]["open_time"]
    alert_key = f"{candle_ts}:{signal}" if has_alert else None

    return {
        "signal": signal,
        "has_alert": has_alert,
        "alert_key": alert_key,
        "candle_open_time": candle_ts,
        "close": close_curr,
        "ma200": ma_curr,
        "ma_type": ma_type.upper(),
        "ma_len": ma_len,
        "volume_curr": vol_curr,
        "vol_threshold_1y": vol_thresh_curr,
        "high_vol_1y": high_vol_curr,
        "bull_cross": bull_cross,
        "bear_cross": bear_cross,
        "strong_bull": strong_bull,
        "strong_bear": strong_bear,
        "vol_alert_cond": vol_alert_cond,
    }
