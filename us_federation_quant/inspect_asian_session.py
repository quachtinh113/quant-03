import json
import pandas as pd
from datetime import datetime, timezone

with open(r"c:\Quant_03\us_federation_quant\logs\weekly_mt5_deals_cache.json", "r", encoding="utf-8") as f:
    data = json.load(f)

deals = data.get("deals", [])
df = pd.DataFrame(deals)
df["dt_utc"] = pd.to_datetime(df["time"], unit="s", utc=True)
df["dt_ict"] = df["dt_utc"].dt.tz_convert("Asia/Ho_Chi_Minh")
df["hour_ict"] = df["dt_ict"].dt.hour
df["hour_utc"] = df["dt_utc"].dt.hour
df["date_ict"] = df["dt_ict"].dt.strftime("%Y-%m-%d")
df["net_pnl"] = df["profit"] + df["commission"] + df["swap"]

entries = df[df["entry"] == 0].set_index("position_id")
exits = df[df["entry"] == 1].copy()

# Add entry hour
entry_hours_ict = []
entry_hours_utc = []
for idx, r in exits.iterrows():
    pos_id = r["position_id"]
    if pos_id in entries.index:
        en = entries.loc[pos_id]
        if isinstance(en, pd.DataFrame):
            en = en.iloc[0]
        entry_hours_ict.append(en["hour_ict"])
        entry_hours_utc.append(en["hour_utc"])
    else:
        entry_hours_ict.append(r["hour_ict"])
        entry_hours_utc.append(r["hour_utc"])

exits["entry_hour_ict"] = entry_hours_ict
exits["entry_hour_utc"] = entry_hours_utc

def get_entry_session(h_ict):
    # Asian Session: 05:00 - 13:00 ICT (22:00 - 06:00 UTC)
    # European Session: 13:00 - 20:00 ICT (06:00 - 13:00 UTC)
    # US / Overlap: 20:00 - 05:00 ICT (13:00 - 22:00 UTC)
    if 5 <= h_ict < 13:
        return "ASIAN (05:00-13:00 ICT)"
    elif 13 <= h_ict < 20:
        return "EUROPEAN (13:00-20:00 ICT)"
    else:
        return "US/OVERLAP (20:00-05:00 ICT)"

exits["entry_session"] = exits["entry_hour_ict"].apply(get_entry_session)

print("=== PHÂN TÍCH THEO PHIÊN MỞ LỆNH (ENTRY SESSION) ===")
sess_stat = exits.groupby("entry_session").agg(
    trades=("net_pnl", "count"),
    wins=("net_pnl", lambda x: (x > 0).sum()),
    losses=("net_pnl", lambda x: (x < 0).sum()),
    gross_win=("net_pnl", lambda x: x[x > 0].sum()),
    gross_loss=("net_pnl", lambda x: x[x < 0].sum()),
    net_pnl=("net_pnl", "sum"),
    avg_pnl=("net_pnl", "mean")
)
sess_stat["win_rate%"] = (sess_stat["wins"] / sess_stat["trades"] * 100).round(1)
sess_stat["profit_factor"] = (sess_stat["gross_win"] / abs(sess_stat["gross_loss"])).round(2)
print(sess_stat.to_string())

print("\n=== CHI TIẾT CÁC LỆNH MỞ VÀO PHIÊN Á (05:00 - 13:00 ICT) ===")
asian_deals = exits[exits["entry_session"] == "ASIAN (05:00-13:00 ICT)"].sort_values(by="time")
for idx, r in asian_deals.iterrows():
    pnl_str = f"+${r['net_pnl']:.2f}" if r['net_pnl'] > 0 else f"-${abs(r['net_pnl']):.2f}"
    status = "WIN " if r['net_pnl'] > 0 else ("LOSS" if r['net_pnl'] < 0 else "BE  ")
    print(f"[{status}] Open:{r['entry_hour_ict']:02d}:xx ICT | Close:{r['dt_ict'].strftime('%Y-%m-%d %H:%M')} | {r['symbol']:<7} | Vol:{r['volume']:.2f} | PnL:{pnl_str:>8} | {r['comment']}")
