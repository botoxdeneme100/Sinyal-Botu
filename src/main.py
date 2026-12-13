import os
from datetime import datetime, timezone
from tracker import load_state, save_state, fetch_top_symbols_cmc, fetch_daily_ohlcv
from analyzer import analyze_indicator
from reporter import send_telegram_message


def main() -> None:
    cmc_api_key = os.environ["CMC_API_KEY"]
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    top_n = int(os.environ.get("CMC_TOP_N", "50"))
    send_heartbeat = os.environ.get("SEND_HEARTBEAT", "false").lower() == "true"

    state = load_state()
    last_alerts: dict = state.get("last_alerts", {})

    symbols = fetch_top_symbols_cmc(api_key=cmc_api_key, limit=top_n)
    new_alerts = []
    scanned_count = 0
    errors_count = 0

    for sym in symbols:
        try:
            candles = fetch_daily_ohlcv(symbol=sym, limit=450)
            res = analyze_indicator(
                candles=candles,
                ma_type="EMA",
                ma_len=200,
                use_close_cross=True,
                lookback_1y=365,
                vol_pctile=95.0,
                only_both_alert=False,
            )
            scanned_count += 1

            if res["has_alert"] and last_alerts.get(sym) != res["alert_key"]:
                last_alerts[sym] = res["alert_key"]
                new_alerts.append((sym, res))
        except Exception:
            errors_count += 1
            continue

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    is_first_run = state.get("last_run") is None

    if new_alerts:
        lines = [
            f"🚨 <b>200D HO + 1Y HACİM SİNYALLERİ ({len(new_alerts)} Coin)</b>",
            f"<b>Taranan:</b> İlk {top_n} kripto ({scanned_count} başarılı)\n",
        ]
        for sym, res in new_alerts[:25]:
            vol_tag = " | <b>1Y HACİM</b>" if res["high_vol_1y"] else ""
            lines.append(
                f"• <b>{sym}</b>: <b>{res['signal']}</b>{vol_tag}\n"
                f"  Fiyat: ${res['close']:,.4f} | 200D EMA: ${res['ma200']:,.4f}"
            )
        if len(new_alerts) > 25:
            lines.append(f"\n<i>+{len(new_alerts) - 25} sinyal daha var.</i>")
        lines.append(f"\n<b>Zaman:</b> {now_str}")
        send_telegram_message(token=token, chat_id=chat_id, text="\n".join(lines))

    elif send_heartbeat or is_first_run:
        msg = (
            f"📡 <b>TÜM KRİPTOLAR TARAMA RAPORU</b>\n"
            f"<b>Kapsam:</b> İlk {top_n} kripto\n"
            f"<b>Başarılı Analiz:</b> {scanned_count} coin (Hata/Eksik veri: {errors_count})\n"
            f"<b>Yeni Sinyal:</b> Yok\n"
            f"<b>Zaman:</b> {now_str}"
        )
        send_telegram_message(token=token, chat_id=chat_id, text=msg)

    state["last_alerts"] = last_alerts
    state["last_run"] = now_str
    save_state(state)


if __name__ == "__main__":
    main()
