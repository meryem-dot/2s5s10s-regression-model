"""Macro tab: monthly and quarterly releases next to the fly. Also prints a search for a driver the model misses, which is not on the page.

The macro file has date/value column pairs with the name above the values: FWISEU55 Index (%), CESIEUR Index, 3m5y vol, SX5E Index and
EUR/USD daily, and CPI, GDP and PMI by reference period (first releases).

Search: each series is added alone to the model and refitted every day on the previous 126 days, as in long_test.py. Any extra series lets a
rolling fit follow the fly more closely, so the bar to beat is not the current model but the same model plus a random walk.
"""
import re
import numpy as np, pandas as pd, openpyxl, statsmodels.api as sm
import update_model as um
from compare_specs import dm, rmse
from long_test import walk
DAILY={'fwiseu55index':'IN','cesieurindex':'CE','3m5yvol':'VO','sx5eindex':'SX','eur/usd':'FX'}
MACRO={'cpi':'CPI','gdp':'GDP','pmi':'PMI'}
NEW={'IN':'5y5y inflation swap','CE':'Economic surprises (CESIEUR)','VO':'3m5y volatility','SX':'Euro Stoxx 50','FX':'EUR/USD'}
UNITS={'IN':('%',3),'CE':('',1),'VO':('',1),'SX':('',0),'FX':('',4)}  # unit and decimals on the component graph
OLD={'X':'6m Euribor fixing','Y':'1y 6s','G':'Germany 2s5s10s (spline)'}
DRAWS=200  # random series behind the shaded range
r=um.r
def load_macro(p):
  rows=list(openpyxl.load_workbook(p,data_only=True).active.iter_rows(values_only=True)); out={}
  for j in range(1,max(len(q) for q in rows)):
    names=[re.sub(r'\s+','',str(q[j])).lower() for q in rows[:4] if isinstance(q[j],str)]
    k=next((v for t in names for v in [{**DAILY,**MACRO}.get(t)] if v),None)
    if k: out[k]=pd.Series({pd.Timestamp(q[j-1]):float(q[j]) for q in rows if hasattr(q[j-1],'year') and isinstance(q[j],(int,float))}).sort_index()
  missing=[k for k in [*DAILY.values(),*MACRO.values()] if k not in out]
  if missing: raise SystemExit('Missing in the macro file: '+', '.join(missing))
  return out
def macro(df,p,end):
  m=load_macro(p); d=df.copy()
  for k in NEW: d[k]=m[k].reindex(d.index.union(m[k].index)).ffill().reindex(d.index)
  daily=[dict(term=NEW[k],unit=UNITS[k][0],dec=UNITS[k][1],v=[r(v,UNITS[k][1]) for v in d[k].bfill()]) for k in NEW]
  d['IN']*=100
  for k in ('SX','FX'): d[k]=100*np.log(d[k])
  d=d.dropna(subset=list(NEW)); base=um.MODEL; e0,_,_=walk(d,base)
  def test(k):
    e,_,b=walk(d,base+(k,)); s=np.sign(b[k]); return dict(name={**NEW,**OLD}[k],rmse=r(rmse(e),2),t=r(dm(e,e0),1),pos=r(float((s>0).mean()),2))
  rng=np.random.default_rng(1); noise=[]
  for _ in range(DRAWS): d['W']=np.cumsum(rng.standard_normal(len(d))); noise.append(rmse(walk(d,base+('W',))[0]))
  lo,mid,hi=np.quantile(noise,[.05,.5,.95]); print(f'Extra factor test: model {rmse(e0):.2f} bp, with a random series {lo:.2f} to {hi:.2f} (median {mid:.2f})')
  for k in [*NEW,*OLD]: o=test(k); print(f"  {o['name']}: {o['rmse']} bp, t {o['t']}, beta positive {o['pos']:.0%}")
  fly=pd.Series({pd.Timestamp(k):v for k,v in df.attrs['fly'].items()}).loc[:end]; o={}
  for k in MACRO.values():
    x=m[k].loc[:pd.Timestamp(end)+pd.offsets.MonthEnd(0)]; f='QE' if k=='GDP' else 'ME'
    a=pd.DataFrame({'x':x,'y':fly.resample(f).mean(),'F':df.F.resample(f).mean()}).dropna()
    o[k]=dict(dates=[str(q.date()) for q in x.index],v=[r(v,2) for v in x],n=len(a),y=r(a.x.corr(a.y),2),F=r(a.x.corr(a.F),2))
  return dict(series=o,dates=[str(q.date()) for q in df.index],y=[r(v,2) for v in df.y],F=[r(v,1) for v in df.F],daily=daily)
