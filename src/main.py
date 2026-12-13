import os
from datetime import datetime, timezone
from tracker import load_state, save_state, fetch_daily_ohlcv
from analyzer import analyze_indicator
from reporter import send_telegram_message


def main() -> None:
    symbol = "BTCUSDT"
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    # İsteğe bağlı durum raporu: sadece alarm olduğunda değil,
    # ilk kurulum testinde veya SEND_HEARTBEAT=true iken de durum mesajı atar.
    send_heartbeat = os.environ.get("SEND_HEARTBEAT", "false").lower() == "true"

    state = load_state()
    candles = fetch_daily_ohlcv(symbol=symbol, limit=450)

    result = analyze_indicator(
        candles=candles,
        ma_type="EMA",
        ma_len=200,
        use_close_cross=True,
        lookback_1y=365,
        vol_pctile=95.0,
        only_both_alert=False,
    )

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    is_new_alert = result["has_alert"] and (result["alert_key"] != state.get("last_alert_key"))
    should_notify = is_new_alert or send_heartbeat or (state.get("last_run") is None)

    if should_notify:
        vol_status = "EVET (1Y Yüksek Hacim)" if result["high_vol_1y"] else "HAYIR"
        header = "🚨 <b>200D HO + 1Y HACİM SİNYALİ</b>" if is_new_alert else "📡 <b>200D HO + 1Y HACİM DURUM RAPORU</b>"

        message = (
            f"{header}\n"
            f"<b>Parite:</b> {symbol} (1D)\n"
            f"<b>Kapanış Fiyatı:</b> ${result['close']:,.2f}\n"
            f"<b>200D {result['ma_type']}:</b> ${result['ma200']:,.2f}\n"
            f"<b>Günlük Hacim:</b> {result['volume_curr']:,.2f}\n"
            f"<b>1Y Hacim Eşiği (%95):</b> {result['vol_threshold_1y']:,.2f}\n"
            f"<b>1Y Yüksek Hacim:</b> {vol_status}\n"
            f"<b>Sinyal:</b> <b>{result['signal']}</b>\n"
            f"<b>Zaman:</b> {now_str}"
        )
        send_telegram_message(token=token, chat_id=chat_id, text=message)

    if is_new_alert:
        state["last_alert_key"] = result["alert_key"]

    state["last_signal"] = result["signal"]
    state["last_price"] = result["close"]
    state["last_ma200"] = round(result["ma200"], 4)
    state["last_vol_threshold"] = round(result["vol_threshold_1y"], 4)
    state["last_run"] = now_str
    save_state(state)


if __name__ == "__main__":
    main()
