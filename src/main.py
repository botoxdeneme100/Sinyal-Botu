import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from tracker import load_state, save_state, fetch_top_symbols_cmc, fetch_daily_ohlcv
from analyzer import analyze_indicator
from reporter import send_telegram_message


def _evaluate_symbol(sym: str) -> tuple[str, dict | None, bool]:
    try:
        candles = fetch_daily_ohlcv(symbol=sym, limit=450)
        res = analyze_indicator(
            candles=candles,
            ma_type="EMA",
            ma_len=200,
            use_close_cross=True,
            lookback_1y=365,
            vol_pctile=100.0,
            only_both_alert=True,
        )
        return sym, res, True
    except Exception:
        return sym, None, False


def main() -> None:
    cmc_api_key = os.environ["CMC_API_KEY"]
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    top_n = int(os.environ.get("CMC_TOP_N", "50000"))
    min_volume = float(os.environ.get("MIN_VOLUME_24H", "0"))
    chg_raw = os.environ.get("MIN_VOLUME_CHANGE_24H", "").strip()
    min_vol_change = float(chg_raw) if chg_raw else None
    workers = int(os.environ.get("MAX_WORKERS", "4"))
    send_heartbeat = os.environ.get("SEND_HEARTBEAT", "false").lower() == "true"

    state = load_state()
    last_alerts: dict = state.get("last_alerts", {})

    symbols = fetch_top_symbols_cmc(
        api_key=cmc_api_key,
        limit=top_n,
        min_volume_24h=min_volume,
        min_volume_change_24h=min_vol_change,
    )
    new_alerts = []
    scanned_count = 0
    errors_count = 0

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(_evaluate_symbol, sym) for sym in symbols]
        for fut in as_completed(futures):
            sym, res, ok = fut.result()
            if not ok or res is None:
                errors_count += 1
                continue

            scanned_count += 1
            if res["has_alert"] and last_alerts.get(sym) != res["alert_key"]:
                last_alerts[sym] = res["alert_key"]
                new_alerts.append((sym, res))

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    is_first_run = state.get("last_run") is None

    if new_alerts:
        lines = [
            f"🚨 <b>200D HO + 1Y HACİM SİNYALLERİ ({len(new_alerts)} Coin)</b>",
            f"<b>Kapsam:</b> {len(symbols)} kripto (24s hacim ≥ ${min_volume:,.0f}), {scanned_count} analiz edildi\n",
        ]
        for sym, res in new_alerts[:30]:
            vol_tag = " | <b>1Y HACİM</b>" if res["high_vol_1y"] else ""
            lines.append(
                f"• <b>{sym}</b>: <b>{res['signal']}</b>{vol_tag}\n"
                f"  Fiyat: ${res['close']:,.4f} | 200D EMA: ${res['ma200']:,.4f}"
            )
        if len(new_alerts) > 30:
            lines.append(f"\n<i>+{len(new_alerts) - 30} sinyal daha var.</i>")
        lines.append(f"\n<b>Zaman:</b> {now_str}")
        send_telegram_message(token=token, chat_id=chat_id, text="\n".join(lines))

    elif send_heartbeat or is_first_run:
        msg = (
            f"📡 <b>KRİPTO TARAMA RAPORU</b>\n"
            f"<b>Liste Boyutu:</b> {len(symbols)} kripto (min 24s hacim: ${min_volume:,.0f})\n"
            f"<b>Başarılı Analiz:</b> {scanned_count} coin (Veri yok/hata: {errors_count})\n"
            f"<b>Yeni Sinyal:</b> Yok\n"
            f"<b>Zaman:</b> {now_str}"
        )
        send_telegram_message(token=token, chat_id=chat_id, text=msg)

    state["last_alerts"] = last_alerts
    state["last_run"] = now_str
    save_state(state)


if __name__ == "__main__":
    main()
