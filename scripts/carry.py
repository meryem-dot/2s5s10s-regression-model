"""Carry and roll of the 2s5s10s for the cumulative P&L graph on the backtest tab.

If the curve does not move, a fly entered 3 months forward becomes the spot fly in 3 months. So paying the spot fly earns
spot fly minus 3m forward fly over the next 3 months, and receiving it earns the opposite.
The page spreads that amount evenly over 91 calendar days and adds it for each day a trade is open, using the previous close.

The carry file has a sheet named Forwards with one header row: Date in the first column, and a column whose name contains
"3m fwd" (bp). Other columns are ignored.
"""
import openpyxl, pandas as pd
def load_forwards(p):
  rows=list(openpyxl.load_workbook(p,data_only=True)['Forwards'].iter_rows(values_only=True))
  j=next((j for j,v in enumerate(rows[0]) if '3m fwd' in str(v).lower()),None)
  if j is None: raise SystemExit('The Forwards sheet needs a column named "3m fwd"')
  return pd.Series({pd.Timestamp(q[0]):float(q[j]) for q in rows[1:] if hasattr(q[0],'year') and isinstance(q[j],(int,float))}).sort_index()
def carry(spot,p,start,end):
  """bp earned over 3 months by paying the fly, for each day with both quotes."""
  s=pd.Series({pd.Timestamp(d):v for d,v in spot.items()}); g=(s-load_forwards(p)).dropna().loc[start:end]
  if g.empty: raise SystemExit('The carry file has no dates in the model window')
  return {str(d.date()):round(v,3) for d,v in g.items()}
