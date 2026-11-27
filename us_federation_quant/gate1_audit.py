import MetaTrader5 as mt5
from datetime import datetime, timezone, timedelta
import pandas as pd

if mt5.initialize():
    now_utc = datetime.now(timezone.utc)
    start_utc = datetime(2026, 11, 18, 17, 0, 0, tzinfo=timezone.utc) # 00:00 ICT 19/11/2026
    deals = mt5.history_deals_get(start_utc, now_utc)
    acc = mt5.account_info()
    mt5.shutdown()
    
    if deals:
        df = pd.DataFrame([d._asdict() for d in deals])
        df["dt_utc"] = pd.to_datetime(df["time"], unit="s", utc=True)
        df["dt_ict"] = df["dt_utc"].dt.tz_convert("Asia/Ho_Chi_Minh")
        df["net_pnl"] = df["profit"] + df["commission"] + df["swap"]
        
        entries = df[df["entry"] == 0].set_index("position_id")
        exits = df[df["entry"] == 1].copy()
        exits["date_ict"] = exits["dt_ict"].dt.strftime("%Y-%m-%d")
        today_exits = exits[exits["date_ict"] == "2026-11-19"].sort_values(by="time")
        
        wins = today_exits[today_exits["net_pnl"] > 0]
        losses = today_exits[today_exits["net_pnl"] < 0]
        gross_w = wins["net_pnl"].sum()
        gross_l = losses["net_pnl"].sum()
        net = today_exits["net_pnl"].sum()
        wr = len(wins) / len(today_exits) * 100 if len(today_exits) > 0 else 0
        pf = abs(gross_w / gross_l) if gross_l != 0 else 999.0
        
        print("=" * 90)
        print("GATE 1 - CHI TIẾT DEAL HISTORY HÔM NAY (19/11/2026 ICT)")
        print("=" * 90)
        print(f"Tổng số lệnh chốt: {len(today_exits)} | Win: {len(wins)} | Loss: {len(losses)} | Win Rate: {wr:.1f}%")
        print(f"Gross Win: +${gross_w:.2f} | Gross Loss: -${abs(gross_l):.2f} | Net Realized PnL: ${net:+.2f} | PF: {pf:.2f}\n")
        
        classified = []
        for idx, r in today_exits.iterrows():
            pos_id = r["position_id"]
            en_comment = entries.loc[pos_id]["comment"] if pos_id in entries.index else ""
            if isinstance(en_comment, pd.Series):
                en_comment = en_comment.iloc[0]
            
            pnl = r["net_pnl"]
            c = str(r["comment"]).lower()
            sym = r["symbol"]
            
            # Classification
            cls_type = "UNKNOWN"
            if pnl > 0:
                if "tp" in c or "sl" in c or "partial" in c:
                    cls_type = "Good Win (Trailing/TP)"
                else:
                    cls_type = "Bad Win (Chốt non/Stagnation)"
            else:
                if sym in ["USTEC", "UK100"]:
                    cls_type = "Bad Loss (CFD Friction/Rác)"
                elif "stagnation" in c:
                    cls_type = "Good Loss (Controlled Cut)"
                elif abs(pnl) <= 14.50:
                    if "eurgbp" in sym.lower() and "sl" in c:
                        cls_type = "Bad Loss (Lỗi lọc D1 cũ)"
                    else:
                        cls_type = "Good Loss (Trong rủi ro ATR)"
                else:
                    cls_type = "Bad Loss (Vượt trần rủi ro)"
                    
            classified.append({
                "time_ict": r["dt_ict"].strftime("%H:%M:%S"),
                "symbol": sym,
                "vol": r["volume"],
                "pnl": pnl,
                "type": cls_type,
                "in_comment": str(en_comment)[:20],
                "out_comment": r["comment"]
            })
            
        cdf = pd.DataFrame(classified)
        for idx, r in cdf.iterrows():
            pnl_s = f"+${r['pnl']:5.2f}" if r['pnl'] > 0 else f"-${abs(r['pnl']):5.2f}"
            print(f"{r['time_ict']} ICT | {r['symbol']:<7} | Vol:{r['vol']:4.2f} | PnL:{pnl_s} | {r['type']:<26} | Out:{r['out_comment']}")
            
        print("\n" + "=" * 90)
        print("TỔNG HỢP THEO PHÂN LOẠI LỆNH (CLASSIFICATION BREAKDOWN)")
        print("=" * 90)
        summary = cdf.groupby("type").agg(
            trades=("pnl", "count"),
            net_pnl=("pnl", "sum")
        )
        print(summary.to_string())
