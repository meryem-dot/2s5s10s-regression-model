"""Rolling 6-month test over the whole file. Imported by update_model.py; run alone to print the table:
python scripts/long_test.py data.xlsx [END_DATE]

Every day the betas are refitted on the previous 126 trading days, then price that day from that day's factors.
Needs more than 126 + 63 days; update_model.py skips this block when the file is shorter.
"""
import sys
import numpy as np, pandas as pd, statsmodels.api as sm
import update_model as um
from compare_specs import dm, rmse
WINDOW=126
# Label and factors. One duration factor (1y1y 6s) per model, the rest are curve factors; the last row is the model on the first tab.
# The first row has the lowest error of the 148 one-duration combinations tried (1y1y, 1y, fixing or ECB as duration), Dec 2024 to Dec 2026.
MODELS=[('1y1y + forward fly + 1y1y/3y1y + US',('F','A5','Q','U')),
  ('1y1y + 1y1y/2y1y + US from the previous day',('F','P','U1')),
  ('1y1y + 1y1y/2y1y + US',('F','P','U')),
  ('1y1y + forward fly + US',('F','A5','U')),
  ('1y1y + 1y1y/2y1y, no US',('F','P')),
  ('Slope + fixing + forward fly + US',('S','X','A5','U'))]
PICK=2         # simplest model close to the lowest error: its fair value and betas are drawn
LINES=[2,0,5]  # models drawn as lines
r=um.r
def walk(d,c):
  M=np.c_[np.ones(len(d)),d[list(c)]]; y=d.y.values; e,s,b=[],[],[]
  for t in range(WINDOW,len(d)):
    m,v=M[t-WINDOW:t],y[t-WINDOW:t]; q=np.linalg.lstsq(m,v,rcond=None)[0]; u=v-m@q
    e.append(y[t]-M[t]@q); s.append(np.sqrt(u@u/(WINDOW-len(q)))); b.append(q[1:])
  i=d.index[WINDOW:]; return pd.Series(e,i),pd.Series(s,i),pd.DataFrame(b,i,columns=list(c))
def pnl(y,z,k=2,exit_at=.5):
  """Same rules as compare_specs.trade, with the running P&L marked every day."""
  y,z=y.values,z.values; pos=0; tot=np.zeros(len(y)); done=[]
  for j in range(1,len(y)):
    tot[j]=tot[j-1]+pos*(y[j]-y[j-1])
    if pos:
      if z[j]*pos>=-exit_at or z[j]*pos<=min(-3,-abs(z0)-1) or j-i>=10: done.append(pos*(y[j]-y[i])); pos=0
    elif abs(z[j])>=k>abs(z[j-1]): pos=-1 if z[j]>0 else 1; i,z0=j,z[j]
  op=bool(pos)
  if op: done.append(pos*(y[-1]-y[i]))
  return tot,dict(n=len(done),won=int(sum(v>0 for v in done)),pnl=r(tot[-1],1),open=op)
def long_test(df):
  R=[]; E=[]; halves=lambda e:[(k,v) for k,v in e.groupby([e.index.year,e.index.month>6]) if len(v)>=40]  # skip a stub half-year
  for name,c in MODELS:
    e,s,b=walk(df,c); E.append(e); tot,t=pnl(df.y.reindex(e.index),e/s)
    q=pd.DataFrame({'d':df.y.diff().shift(-1).reindex(e.index),'e':e}).dropna(); m=sm.OLS(q.d,sm.add_constant(q.e)).fit(cov_type='HAC',cov_kwds={'maxlags':5})
    o=dict(name=name,id='+'.join(c),rmse=r(rmse(e),2),half=[r(rmse(v),2) for _,v in halves(e)],dm=None if len(E)==1 else r(dm(e,E[0]),1),
      flip=r(float((np.sign(b)!=np.sign(b.median())).mean().max()),2),close=r(-m.params.e,2),close_t=r(-m.tvalues.e,1),trades=t,z=r((e/s).iloc[-1],2),fair=r(df.y.iloc[-1]-e.iloc[-1],2))
    if len(R) in LINES: o.update(err=[r(v,2) for v in e],pnl=[r(v,1) for v in tot])
    if len(R)==PICK: o['betas']=[dict(term=um.NAMES[k],v=[r(v,3) for v in b[k]]) for k in c]
    R.append(o)
  i=E[0].index; h=[f"{'H2' if m else 'H1'} {y}" for (y,m),_ in halves(E[0])]
  return dict(window=WINDOW,dates=[str(x.date()) for x in i],actual=[r(v,2) for v in df.y.reindex(i)],halves=h,lines=LINES,pick=PICK,models=R)
if __name__=='__main__':
  df=um.load(sys.argv[1]); df=df.loc[:sys.argv[2]] if len(sys.argv)>2 else df
  for o in long_test(df)['models']: print({k:v for k,v in o.items() if k not in('err','pnl','betas')})
