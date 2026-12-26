"""Rebuild the figures in index.html from a Bloomberg export.

Usage: python scripts/update_model.py data.xlsx index.html [END_DATE]

The workbook has date/value column pairs with the series name in row 2. Columns are found by name, so order
does not matter: 2s5s10s 6s (bp), 1y1y 6s (%), 1y1y/2y1y/3y1y 6s (bp), 2y1y/3y1y/4y1y 6s (bp), ECB pricing (bp), 2s5s10s us (bp), EUR006M Index (%), 1y 6s (%, or bp),
1y1y/2y1y and 1y1y/3y1y (bp, the later forward minus 1y1y), 2s5s10s spline (Germany, bp). Each column is matched on its own dates.
1y1y ESTR is skipped if it is in the file. END_DATE defaults to the last date in the file.
Windows: 3m and 6m back from END_DATE. Days with a missing input (e.g. US holidays) are dropped.

With --macro FILE, also rewrites MACRO (the macro tab, see macro.py). With --carry FILE, also rewrites CARRY (carry in the cumulative P&L, see carry.py).
Rewrites five blocks: DATA (the model), DATA_ALT (the same without the 5-day average), HISTORY (the component chart), MOMENTUM (the moving
averages) and CHECKS (walk-forward trades and beta stability). DATA and the trades use the last 6 months, the rest uses the whole file.
"""
import json, math, re, sys, warnings
import openpyxl

import numpy as np, pandas as pd, statsmodels.api as sm
from statsmodels.stats.outliers_influence import variance_inflation_factor as vif
from statsmodels.stats.diagnostic import acorr_breusch_godfrey, het_breuschpagan
from statsmodels.stats.stattools import durbin_watson, jarque_bera
from statsmodels.tsa.stattools import coint
warnings.filterwarnings('ignore',category=FutureWarning)
SMOOTH=5  # trailing average (days) on the forward fly: past and current days only, so no look-ahead
# The model on the first tab and in the backtest. Change this line to switch model; the page follows.
# F = 1y1y 6s, E = ECB 6s, A5 and B5 = the forward flies (5d avg), U = US 2s5s10s, X = 6m Euribor fixing, S = 1y1y 6s minus 1y 6s,
# P = 1y1y/2y1y slope, G = German 2s5s10s (spline).
MODEL=('F','A5','U')
NAMES={'S':'Slope (1y1y − 1y)','F':'1y1y 6s','E':'ECB 6s','A':'1y1y/2y1y/3y1y (no avg)','B':'2y1y/3y1y/4y1y','Er':'ECB 6s, roll-adjusted','A5':'1y1y/2y1y/3y1y (5d avg)','B5':'2y1y/3y1y/4y1y (5d avg)','U':'US 2s5s10s','U1':'US 2s5s10s, previous day','X':'EUR006M ×100','Y':'1y 6s','P':'1y1y/2y1y slope','Q':'1y1y/3y1y slope','G':'Germany 2s5s10s (spline)'}
# The same model with the raw forward fly, no 5-day average: the page's "Forward fly" switch.
ALT=tuple({'A5':'A','B5':'B'}.get(k,k) for k in MODEL)
SERIES={'2s5s10s6s':'y','1y1y6s':'F','1y1y/2y1y/3y1y6s':'A','2y1y/3y1y/4y1y6s':'B','ecbpricing':'E','2s5s10sus':'U','eur006mindex':'X','eur006m':'X','1y6s':'Y','1y1y/2y1y':'P','1y1y/3y1y':'Q','2s5s10sspline':'G'}
LENGTHS=(2,3,5,7,10)  # other averages, for the sensitivity table
R={"Engle-Granger cointegration p-value (1 lag)":"Below 0.05: residual is stationary, so the levels relationship is not spurious",
"Engle-Granger p-value (lags picked by AIC)":"Same test with many lags; weak on short samples. If it disagrees with the 1-lag test, treat cointegration as uncertain",
"Durbin-Watson":"Near 2 means no autocorrelation; well below 2 means plain t-stats are overstated (see Newey-West t)",
"Breusch-Godfrey p-value (5 lags)":"Below 0.05: serial correlation in residuals",
"Breusch-Pagan p-value":"Below 0.05: heteroskedastic residuals",
"Jarque-Bera p-value":"Below 0.05: residuals not normal, so read the 2-sigma bands with care",
"Residual AR(1) coefficient":"Positive and large: residual persists; negative: daily residuals partly reverse the next day",
"Residual half-life (days)":"How long a gap to fair value takes to halve; blank when the residual does not persist",
"Out-of-sample RMSE, last third of window (bp)":"Compare with the standard error of regression: much higher means the coefficients drift"}
r=lambda v,n: None if v is None or (isinstance(v,float) and not math.isfinite(v)) else round(float(v),n)
def fit(y,X,lev,levels_df):
  Xc=sm.add_constant(X); m=sm.OLS(y,Xc).fit(); h=m.get_robustcov_results('HAC',maxlags=5)
  df=m.df_resid; coefs=[]
  for i,t in enumerate(['Intercept']+list(X.columns)):
    row=dict(term=t,coef=r(m.params.iloc[i],4),se=r(m.bse.iloc[i],4),t=r(m.tvalues.iloc[i],2),p=r(m.pvalues.iloc[i],4),t_hac=r(h.tvalues[i],2),vif=None,r2_alone=None,partial_r2=None,sd_move_bp=None,contrib_bp=None)
    if i:
      b=m.params.iloc[i]; tv=m.tvalues.iloc[i]
      row.update(vif=r(vif(Xc.values,i),2),r2_alone=r(sm.OLS(y,sm.add_constant(X[t])).fit().rsquared,3),partial_r2=r(tv**2/(tv**2+df),3),
        sd_move_bp=r(abs(b)*X[t].std(),2),contrib_bp=r(b*(levels_df[t].iloc[-1]-levels_df[t].iloc[0]),2))
    coefs.append(row)
  e=m.resid
  rows=[dict(date=d,actual=r(y[d],2),fitted=r(m.fittedvalues[d],2),residual=r(e[d],2),level=r(levels_df.y[d],2)) for d in y.index]
  ar1=sm.OLS(e.values[1:],sm.add_constant(e.values[:-1])).fit().params[1]
  hl=-math.log(2)/math.log(ar1) if 0<ar1<1 else None
  k=int(len(y)*2/3); mo=sm.OLS(y.iloc[:k],Xc.iloc[:k]).fit(); oos=np.sqrt(((y.iloc[k:]-mo.predict(Xc.iloc[k:]))**2).mean())
  diag=[]
  if lev:
    diag+= [("Engle-Granger cointegration p-value (1 lag)",r(coint(y,X,maxlag=1,autolag=None)[1],4)),("Engle-Granger p-value (lags picked by AIC)",r(coint(y,X,autolag='aic')[1],4))]
  diag+=[("Durbin-Watson",r(durbin_watson(e),2)),("Breusch-Godfrey p-value (5 lags)",r(acorr_breusch_godfrey(m,nlags=5)[1],4)),
    ("Breusch-Pagan p-value",r(het_breuschpagan(e,Xc)[1],4)),("Jarque-Bera p-value",r(jarque_bera(e)[1],4)),
    ("Residual AR(1) coefficient",r(ar1,2)),("Residual half-life (days)",r(hl,1) if hl else None),("Out-of-sample RMSE, last third of window (bp)",r(oos,2))]
  return rows,coefs,[dict(r2=r(m.rsquared,3),adj_r2=r(m.rsquared_adj,3),f=r(m.fvalue,1),sigma=r(np.sqrt(m.scale),2),n=int(m.nobs),dw=r(durbin_watson(e),2))],[dict(test=a,value=v,reading=R[a]) for a,v in diag]
def load(p):
  """Daily frame in bp: y = 2s5s10s, F = 1y1y 6s, A and B = the two forward flies, E = ECB pricing, U = US 2s5s10s, X = 6m Euribor fixing,
  Y = 1y 6s, S = 1y1y minus 1y, P = 2y1y minus 1y1y, Q = 3y1y minus 1y1y, G = German 2s5s10s on the fitted (spline) curve.
  A5 and B5 are 5-day averages of the flies, U1 is the previous US close."""
  ws=openpyxl.load_workbook(p,data_only=True).active
  rows=list(ws.iter_rows(values_only=True)); heads=rows[1]; cols={}
  for j,h in enumerate(heads):
    key=SERIES.get(re.sub(r'\s+','',str(h or '')).lower())
    if key is None: continue
    # The dates are in the nearest date column to the left; a rate column can sit between them. Dates can be plain Excel serials.
    # A rate cell formatted as a date reads as a day in January 1900, and it is turned back into a number.
    isdate=lambda v: (hasattr(v,'year') and v.year>2000) or (isinstance(v,(int,float)) and 40000<v<60000)
    c=next((i for i in range(j-1,-1,-1) if isdate(rows[2][i])),None); s={}
    if c is None: raise SystemExit(f'{h}: no date column to its left')
    v=c+1  # the values are right after the dates, even when the name sits over a later x100 column
    for q in rows[2:]:
      if q[c] is None or q[v] is None: continue
      d=pd.Timestamp(q[c]) if hasattr(q[c],'year') else pd.Timestamp('1899-12-30')+pd.Timedelta(days=int(q[c]))
      if d in s: raise SystemExit(f'{h}: {d.date()} appears twice')
      s[d]=float(q[v]) if not hasattr(q[v],'year') else (pd.Timestamp(q[v])-pd.Timestamp('1899-12-31'))/pd.Timedelta(days=1)
    cols[key]=pd.Series(s)
  missing=[n for n,k in SERIES.items() if k not in cols and n!='eur006m']
  if missing: raise SystemExit('Missing series: '+', '.join(missing))
  raw=pd.DataFrame(cols).sort_index()
  # Averages run on the EUR calendar, before US holidays are dropped.
  for k in LENGTHS: raw[f'A{k}']=raw.A.dropna().rolling(k,min_periods=1).mean()
  raw['B5']=raw.B.dropna().rolling(SMOOTH,min_periods=1).mean(); raw['U1']=raw.U.ffill().shift(1).fillna(raw.U)
  df=raw.dropna().copy()
  if len(df)<len(raw): print('Dropped, a series is missing:',[str(d.date()) for d in raw.index.difference(df.index)])
  gaps=pd.bdate_range(raw.index[0],raw.index[-1]).difference(raw.index)
  if len(gaps): print('Weekdays not in the file:',[str(d.date()) for d in gaps])
  if not (0<df.F.abs().median()<20 and 0<df.X.abs().median()<20): raise SystemExit('1y1y 6s and EUR006M should be in %, e.g. 3.27')
  df['F']*=100; df['X']*=100
  if df.Y.abs().median()<20: df['Y']*=100
  df['S']=df.F-df.Y
  df.attrs['fly']={str(d.date()):v for d,v in raw.y.dropna().items()}  # every quoted day, US holidays included
  return df
# ECB rate decisions (Thursdays), drawn on the component chart. Add new ones here.
MEETINGS=['2024-07-18','2024-09-12','2024-10-17','2024-12-12','2025-01-30','2025-03-06','2025-04-17','2025-06-05','2025-07-24','2025-09-11','2025-10-30','2025-12-18',
  '2026-02-05','2026-03-19','2026-04-30','2026-06-11','2026-07-23','2026-09-10','2026-10-29','2026-12-17','2027-02-04','2027-03-18']
# The ECB series jumps on the Monday after each meeting, when it moves to a new meeting.
ROLLS=[str((pd.Timestamp(d)+pd.Timedelta(days=4)).date()) for d in MEETINGS]
def windows(end):
  e=pd.Timestamp(end)
  return {'3m':e-pd.DateOffset(months=3),'6m':e-pd.DateOffset(months=6)}
def build(df,end,model=MODEL):
  TERMS=[NAMES[k] for k in model]; M=pd.DataFrame({'y':df.y,**{NAMES[k]:df[k] for k in model}})
  M.index=M.index.strftime('%Y-%m-%d'); out={}
  for w,s in windows(end).items():
    L=M.loc[s.strftime('%Y-%m-%d'):end]; D=L.diff().dropna(); o={}
    o['regression_levels'],o['coefs_levels'],o['fit_levels'],o['diagnostics_levels']=fit(L.y,L[TERMS],True,L)
    o['regression_changes'],o['coefs_changes'],o['fit_changes'],o['diagnostics_changes']=fit(D.y,D[TERMS],False,L)
    out[w]=o
  return out
def history(df):
  """Every series of the component chart over the whole file. Those outside the model have no effect in bp."""
  keep=('y',)+tuple(dict.fromkeys(k for p in zip(MODEL,ALT) for k in p))+tuple(k for k in ('E','G','Y','X') if k not in MODEL)
  return dict(dates=[str(d.date()) for d in df.index],ecb=[d for d in MEETINGS if str(df.index[0].date())<=d<=str(df.index[-1].date())],
    series=[dict(term='2s5s10s 6s' if k=='y' else NAMES[k],v=[r(x,2) for x in df[k]],**({'fly':'raw'} if k in ALT and k not in MODEL else {'fly':'avg'} if k in MODEL and k not in ALT else {})) for k in keep])
def momentum(df,end):
  """The fly on every quoted day, for the moving averages of the momentum tab. The page computes the averages and the crosses."""
  q=[(d,r(v,3)) for d,v in df.attrs['fly'].items() if d<=end]
  return dict(dates=[d for d,_ in q],v=[v for _,v in q])
def checks(df,recent,end):
  """Walk-forward figures quoted on the page, with (avg) and without (raw) the 5-day average on the forward fly.
  trades and z: betas refitted each day on the previous 3 months, over the last 3 months (backtest tab).
  flip: share of days on which the least stable beta has the other sign, refitted on 6 months over the whole file (grade)."""
  import compare_specs as cs, long_test as lt
  if len(df)<lt.WINDOW+63: raise SystemExit('The grade needs at least 9 months of history')
  o=dict(end=end)
  for name,c in (('avg',MODEL),('raw',ALT)):
    e,s,_=cs.walk(recent,c,start=cs.TRAIN+1); _,_,b=lt.walk(df,c); o['oos_from']=str(e.index[0].date())
    o[name]=dict(z=r(e.iloc[-1]/s.iloc[-1],2),trades=[cs.trade(recent.y.reindex(e.index),e/s,k) for k in (1.5,2)],flip=r(lt.flip(b),2))
  return o
def write_block(s,name,obj):
  i=s.index(f'const {name} = ')+len(f'const {name} = '); _,n=json.JSONDecoder().raw_decode(s[i:])
  return s[:i]+json.dumps(obj,separators=(',',':'),allow_nan=False)+s[i+n:]
if __name__=='__main__':
  args=sys.argv[1:]; files={}
  for flag in ('--macro','--carry'):
    if flag in args: i=args.index(flag); files[flag]=args[i+1]; del args[i:i+2]
  xlsx,html=args[:2]; df=load(xlsx)
  end=args[2] if len(args)>2 else str(df.index[-1].date())
  df=df.loc[:end]; end=str(df.index[-1].date())
  s=open(html,encoding='utf-8').read()
  s=write_block(write_block(s,'HISTORY',history(df)),'MOMENTUM',momentum(df,end))
  if '--macro' in files:
    from macro import macro
    s=write_block(s,'MACRO',macro(df,files['--macro'],end))
  recent=df.loc[windows(end)['6m']-pd.Timedelta(days=6):]  # a few days before the window, so the first change exists
  if '--carry' in files:
    from carry import carry
    s=write_block(s,'CARRY',carry(df.attrs['fly'],files['--carry'],recent.index[0],end))
  s=write_block(write_block(write_block(s,'DATA',build(recent,end)),'DATA_ALT',build(recent,end,ALT)),'CHECKS',checks(df,recent,end))
  open(html,'w',encoding='utf-8').write(s); print('Updated to',end)
