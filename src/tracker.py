//@version=6
indicator("HO 200 Günlük Kırılım + 1 Yıllık Yüksek Hacim", overlay=true, max_labels_count=500)

// --- AYARLAR ---
maType        = input.string("EMA", "200 HO Tipi", options=["EMA", "SMA"])
maLen         = input.int(200, "HO Periyodu", minval=1)
useCloseCross = input.bool(true, "Kırılım İçin Kapanış Kullan (Kapalıysa Fitil/Fiyat)", tooltip="Açık: Kapanış fiyatı 200 HO'yu keser. Kapalı: High/Low 200 HO'yu test eder/keser.")

lookback1Y    = input.int(365, "1 Yıllık Hacim Penceresi (Bar)", minval=20, maxval=2000)
volPctile     = input.float(95.0, "Yüksek Hacim Yüzdelik Eşiği (%)", minval=50.0, maxval=100.0, step=1.0, tooltip="Örn. 95 = Son penceredeki hacimlerin en yüksek %5'i içinde yer alır.")
onlyBothAlert = input.bool(false, "Uyarılarda Hem Kırılım Hem Yüksek Hacim Şartı")

showMarkers   = input.bool(true, "Grafikte Kırılım Etiketlerini Göster")
showVolBg     = input.bool(true, "Yüksek Hacimde Hafif Arka Plan Vurgusu")

// --- 200 GÜNLÜK HAREKETLİ ORTALAMA (MTF -> 1D) ---
maSeries = maType == "EMA" ? ta.ema(close, maLen) : ta.sma(close, maLen)
ma200_1D = request.security(syminfo.tickerid, "1D", maSeries[barstate.isconfirmed ? 0 : 1], lookahead=barmerge.lookahead_off)

plot(ma200_1D, "200D HO", color=color.new(#2962FF, 0), linewidth=2)

// --- 1 YILLIK HACİM ANALİZİ ---
volThreshold1Y = ta.percentile_nearest_rank(volume, lookback1Y, volPctile)
highVol1Y      = not na(volume) and volume > 0 and volume >= volThreshold1Y

bgcolor(showVolBg and highVol1Y ? color.new(#F59E0B, 88) : na, title="1Y Yüksek Hacim Vurgusu")

// --- 200D KIRILIM MANTIĞI ---
bullCross = useCloseCross ? ta.crossover(close, ma200_1D) : (low <= ma200_1D and close > ma200_1D and close[1] <= ma200_1D[1])
bearCross = useCloseCross ? ta.crossunder(close, ma200_1D) : (high >= ma200_1D and close < ma200_1D and close[1] >= ma200_1D[1])

strongBull = bullCross and highVol1Y
strongBear = bearCross and highVol1Y

// --- GÖRSEL İŞARETLER ---
if showMarkers and bullCross
    label.new(
         bar_index, low,
         strongBull ? "200D KIRILIM + 1Y HACİM" : "200D YUKARI KIRILIM",
         style=label.style_label_up,
         color=strongBull ? color.new(#00C853, 0) : color.new(#26A69A, 15),
         textcolor=color.white,
         size=size.small
     )

if showMarkers and bearCross
    label.new(
         bar_index, high,
         strongBear ? "200D KIRILIM + 1Y HACİM" : "200D AŞAĞI KIRILIM",
         style=label.style_label_down,
         color=strongBear ? color.new(#D50000, 0) : color.new(#EF5350, 15),
         textcolor=color.white,
         size=size.small
     )

// --- ALARM KOŞULLARI ---
bullAlertCond = onlyBothAlert ? strongBull : bullCross
bearAlertCond = onlyBothAlert ? strongBear : bearCross
volAlertCond  = highVol1Y and not highVol1Y[1]

alertcondition(bullAlertCond, title="200D Yukarı Kırılım", message="{{ticker}} ({{interval}}): 200 Günlük HO yukarı kırıldı! Fiyat: {{close}}, Hacim: {{volume}}")
alertcondition(bearAlertCond, title="200D Aşağı Kırılım", message="{{ticker}} ({{interval}}): 200 Günlük HO aşağı kırıldı! Fiyat: {{close}}, Hacim: {{volume}}")
alertcondition(volAlertCond, title="1 Yıllık Yüksek Hacim Girişi", message="{{ticker}} ({{interval}}): Hacim son 1 yılın yüksek hacim bölgesine girdi! Hacim: {{volume}}")
alertcondition(strongBull or strongBear, title="200D Kırılım + 1 Yıllık Yüksek Hacim", message="{{ticker}} ({{interval}}): 200 Günlük HO kırılımı 1 YILLIK YÜKSEK HACİM ile gerçekleşti! Fiyat: {{close}}")

                for item in items:
                    sym = str(item.get("symbol", "")).upper().strip()
                    usd = (item.get("quote") or {}).get("USD") or {}
                    vol = usd.get("volume_24h") or 0
                    if not sym or sym in seen or vol < min_volume_24h:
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
