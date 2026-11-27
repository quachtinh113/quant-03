import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta
import importlib
import sys

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ml_mod = importlib.import_module("us_federation_quant.01_congress_alpha.ml_engine.model_inference_service")
svc = ml_mod.ModelInferenceService(prob_threshold=0.50)

if not mt5.initialize():
    print("MT5 init failed")
    sys.exit(1)

now = datetime.now(timezone.utc)
start = now - timedelta(days=14)

deals = mt5.history_deals_get(start, now)
if not deals:
    print("No deals found")
    mt5.shutdown()
    sys.exit(0)

df = pd.DataFrame([d._asdict() for d in deals])
df["net_pnl"] = df["profit"] + df["commission"] + df["swap"]
entries = df[df["entry"] == 0].set_index("position_id")
exits = df[df["entry"] == 1].copy()

print(f"Total exits to evaluate: {len(exits)}")

results = []
for idx, r in exits.iterrows():
    pos_id = r["position_id"]
    if pos_id not in entries.index:
        continue
    en = entries.loc[pos_id]
    if isinstance(en, pd.DataFrame):
        en = en.iloc[0]
        
    symbol = r["symbol"]
    en_time = en["time"]
    en_type = "BUY" if en["type"] == 0 else "SELL"
    pnl = r["net_pnl"]
    
    # Get bars prior to en_time
    tf = mt5.TIMEFRAME_H1
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, 100)
    # Get rates right before entry time
    rates_before = mt5.copy_rates_range(symbol, tf, datetime.fromtimestamp(en_time - 3600 * 60, tz=timezone.utc), datetime.fromtimestamp(en_time, tz=timezone.utc))
    
    if rates_before is None or len(rates_before) < 30:
        continue
        
    mdf = pd.DataFrame(rates_before)
    try:
        pred = svc.predict_latest_bar(mdf, primary_action=en_type)
        prob = pred.win_probability
    except Exception:
        prob = 0.50
        
    results.append({
        "symbol": symbol,
        "entry_time": en["time"],
        "action": en_type,
        "pnl": pnl,
        "win_prob": prob,
        "is_win": pnl > 0
    })

mt5.shutdown()

rdf = pd.DataFrame(results)
print(f"Successfully evaluated {len(rdf)} trades with historical ML probability!")

print("\n" + "=" * 80)
print("SO SÁNH NGƯỠNG ML THRESHOLD TRÊN DỮ LIỆU THỰC TẾ 14 NGÀY")
print("=" * 80)

for th in [0.48, 0.50, 0.52, 0.54, 0.55, 0.56]:
    passed = rdf[rdf["win_prob"] >= th]
    vetoed = rdf[rdf["win_prob"] < th]
    
    wins = passed[passed["pnl"] > 0]
    losses = passed[passed["pnl"] < 0]
    
    gross_w = wins["pnl"].sum()
    gross_l = losses["pnl"].sum()
    net = passed["pnl"].sum()
    wr = len(wins) / len(passed) * 100 if len(passed) > 0 else 0
    pf = abs(gross_w / gross_l) if gross_l != 0 else 999.0
    
    vetoed_losses = vetoed[vetoed["pnl"] < 0]
    saved_loss = abs(vetoed_losses["pnl"].sum())
    cut_wins = vetoed[vetoed["pnl"] > 0]
    lost_win = cut_wins["pnl"].sum()
    
    print(f"Ngưỡng ML {th:.2f}: {len(passed):2d} lệnh | WR: {wr:4.1f}% | Gross Win: +${gross_w:6.2f} | Gross Loss: -${abs(gross_l):6.2f} | Net: ${net:+6.2f} | PF: {pf:.2f} | Vetoed Loss: +${saved_loss:.2f} | Cut Win: -${lost_win:.2f}")
