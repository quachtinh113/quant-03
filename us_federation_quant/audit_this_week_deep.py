import json
from datetime import datetime, timezone, timedelta
import pandas as pd
import MetaTrader5 as mt5

if not mt5.initialize():
    print("MT5 init failed")
    exit(1)

now = datetime.now(timezone.utc)
# Week start: Monday 2026-11-23 00:00:00 UTC
week_start = datetime(2026, 11, 23, 0, 0, 0, tzinfo=timezone.utc)

deals = mt5.history_deals_get(week_start, now)
acc = mt5.account_info()
mt5.shutdown()

print("=" * 90)
print(f"📊 KIỂM TOÁN CHUYÊN SÂU TUẦN NÀY (23/11/2026 -> 27/11/2026)")
print(f"🏛️ Account: {acc.login} | Balance: ${acc.balance:,.2f} | Equity: ${acc.equity:,.2f}")
print("=" * 90)

if deals:
    df = pd.DataFrame([d._asdict() for d in deals])
    df["dt_utc"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df["dt_ict"] = df["dt_utc"].dt.tz_convert("Asia/Ho_Chi_Minh")
    df["date_ict"] = df["dt_ict"].dt.strftime("%Y-%m-%d")
    df["net_pnl"] = df["profit"] + df["commission"] + df["swap"]
    
    entries = df[df["entry"] == 0].set_index("position_id")
    exits = df[df["entry"] == 1].copy()
    
    print(f"Tổng số deals: {len(df)} | Số lệnh đóng thực tế: {len(exits)}")
    
    wins = exits[exits["net_pnl"] > 0]
    losses = exits[exits["net_pnl"] < 0]
    gross_w = wins["net_pnl"].sum()
    gross_l = losses["net_pnl"].sum()
    net = exits["net_pnl"].sum()
    wr = len(wins) / len(exits) * 100 if len(exits) > 0 else 0
    pf = abs(gross_w / gross_l) if gross_l != 0 else 999.0
    
    print(f"Net Realized PnL: ${net:+.2f} USD | Win Rate: {wr:.1f}% ({len(wins)}W / {len(losses)}L)")
    print(f"Gross Win: +${gross_w:.2f} | Gross Loss: -${abs(gross_l):.2f} | PF: {pf:.2f}\n")
    
    print("--- 1. HIỆU SUẤT THEO NGÀY (GIỜ ICT) ---")
    day_stat = exits.groupby("date_ict").agg(
        trades=("net_pnl", "count"),
        wins=("net_pnl", lambda x: (x > 0).sum()),
        losses=("net_pnl", lambda x: (x < 0).sum()),
        gross_win=("net_pnl", lambda x: x[x > 0].sum()),
        gross_loss=("net_pnl", lambda x: x[x < 0].sum()),
        net_pnl=("net_pnl", "sum")
    )
    day_stat["win_rate%"] = (day_stat["wins"] / day_stat["trades"] * 100).round(1)
    day_stat["pf"] = (day_stat["gross_win"] / abs(day_stat["gross_loss"])).round(2)
    print(day_stat.to_string())
    
    print("\n--- 2. HIỆU SUẤT THEO SYMBOL (TUẦN NÀY) ---")
    sym_stat = exits.groupby("symbol").agg(
        trades=("net_pnl", "count"),
        wins=("net_pnl", lambda x: (x > 0).sum()),
        losses=("net_pnl", lambda x: (x < 0).sum()),
        gross_win=("net_pnl", lambda x: x[x > 0].sum()),
        gross_loss=("net_pnl", lambda x: x[x < 0].sum()),
        net_pnl=("net_pnl", "sum")
    ).sort_values(by="net_pnl", ascending=True)
    sym_stat["win_rate%"] = (sym_stat["wins"] / sym_stat["trades"] * 100).round(1)
    sym_stat["pf"] = (sym_stat["gross_win"] / abs(sym_stat["gross_loss"])).round(2)
    print(sym_stat.to_string())
    
    print("\n--- 3. PHÂN LOẠI LÝ DO ĐÓNG LỆNH (COMMENTS) ---")
    def categorize_exit(c):
        c_str = str(c).lower()
        if "tp" in c_str or "take" in c_str:
            return "Take Profit Hit"
        elif "sl" in c_str or "stop" in c_str:
            return "Stop Loss / Trailing Hit"
        elif "stagnation" in c_str:
            return "Stagnation 8h Cut"
        elif "eod" in c_str or "emergency" in c_str:
            return "EOD / Emergency Cut"
        else:
            return "Other"
            
    exits["exit_cat"] = exits["comment"].apply(categorize_exit)
    cat_stat = exits.groupby("exit_cat").agg(
        trades=("net_pnl", "count"),
        wins=("net_pnl", lambda x: (x > 0).sum()),
        losses=("net_pnl", lambda x: (x < 0).sum()),
        gross_win=("net_pnl", lambda x: x[x > 0].sum()),
        gross_loss=("net_pnl", lambda x: x[x < 0].sum()),
        net_pnl=("net_pnl", "sum")
    )
    print(cat_stat.to_string())

    print("\n--- 4. DANH SÁCH CHI TIẾT CÁC LỆNH THUA LỚN NHẤT (LOSS >= $2.00) ---")
    large_losses = exits[exits["net_pnl"] <= -2.0].sort_values(by="net_pnl")
    for idx, r in large_losses.iterrows():
        pos_id = r["position_id"]
        en_c = entries.loc[pos_id]["comment"] if pos_id in entries.index else ""
        if isinstance(en_c, pd.Series):
            en_c = en_c.iloc[0]
        en_time = entries.loc[pos_id]["dt_ict"] if pos_id in entries.index else None
        if isinstance(en_time, pd.Series):
            en_time = en_time.iloc[0]
        hold_h = (r["time"] - entries.loc[pos_id]["time"]) / 3600.0 if pos_id in entries.index else 0
        if isinstance(hold_h, pd.Series):
            hold_h = hold_h.iloc[0]
        print(f"[{r['dt_ict'].strftime('%Y-%m-%d %H:%M')}] {r['symbol']:<7} Vol:{r['volume']:.2f} | PnL:-${abs(r['net_pnl']):.2f} | Hold:{hold_h:.1f}h | In:{str(en_c)[:25]} | Out:{r['comment']}")
