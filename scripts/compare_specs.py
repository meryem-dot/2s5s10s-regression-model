"""Compare every 2s5s10s specification on the same dates. Imported by update_model.py; run alone to print the table:
python scripts/compare_specs.py data.xlsx [END_DATE]

Out of sample: every day the betas are refitted on earlier days only, then price that day from that day's factors.
'roll' uses the previous 63 days (3m); 'expand' uses all earlier days, from 63 up to the full 6m.
"""
import json, math, sys
import numpy as np, pandas as pd, statsmodels.api as sm
from statsmodels.tsa.stattools import coint
from statsmodels.stats.outliers_influence import variance_inflation_factor as vif
import update_model as um
ROLLS=um.ROLLS
TRAIN=63
NAMES=um.NAMES
SPECS=[('F',),('E',),('A',),('B',),('F','A'),('F','B'),('E','A'),('E','B'),   # the requested grid
  ('U',),('F','U'),('E','U'),('F','A','U'),('F','B','U'),('E','A','U'),('E','B','U')]   # and the same with US 2s5s10s
EXTRA=[('F','A5'),('F','B5'),('Er',),('Er','A5'),('F','A5','U'),('F','B5','U'),('Er','A5','U'),('F','A5','U1'),('E','A5','U'),('E','B5','U'),('Er','B5','U'),('S','A5'),('S','A5','U')]                             # fixes for quote noise and the ECB roll
WITH_X=[('X',)]+[c+('X',) for c in SPECS+EXTRA]  # every row again with the 6m Euribor fixing
# A forward slope with 1y1y as the level (duration), with or without US or the 1y swap.
FWD=[('F','P','U'),('P','F'),('Q','F'),('P','F','Y'),('Q','F','Y')]
# The same idea with the German fly added.
GER=[('F','A5','U','G'),('F','P','U','G'),('F','A5','G'),('F','G'),('G',)]
# The page's comparison tab: the current model, the 1y1y/2y1y and earlier slope versions, the models with the German fly, then the other forward slopes and 1y1y or ECB with the two forward flies.
PAGE=[('F','A5','U'),('F','A','U')]+FWD[:1]+[('S','A5','U','X')]+GER+FWD[1:]+[(f,a,'U','X') for f in ('F','Er','E') for a in ('A5','B5')]
SHORT={'F':'1y1y','P':'1y1y/2y1y','Q':'1y1y/3y1y','U':'US','G':'Germany','S':'Slope (1y1y − 1y)','X':'fixing','Y':'1y','E':'ECB','Er':'ECB','A5':'1y1y/2y1y/3y1y','A':'1y1y/2y1y/3y1y no avg','B5':'2y1y/3y1y/4y1y'}  # chart labels
r=um.r
def frame(df):
  d=df.copy()
  e=d.E.diff().fillna(0); e[e.index.isin(pd.to_datetime(ROLLS))]=0; d['Er']=d.E.iloc[0]+e.cumsum()
  return d
def ols(Y,c): return sm.OLS(Y.y,sm.add_constant(Y[list(c)])).fit()
def walk(Y,c,expand=False,start=TRAIN):
  """Errors, sigma and betas of the day-by-day refit; start = first priced row."""
  M=np.c_[np.ones(len(Y)),Y[list(c)]]; y=Y.y.values; e,s,b=[],[],[]
  for t in range(start,len(Y)):
    a=0 if expand else t-TRAIN; B=np.linalg.lstsq(M[a:t],y[a:t],rcond=None)[0]; u=y[a:t]-M[a:t]@B
    e.append(y[t]-M[t]@B); s.append(math.sqrt(u@u/(t-a-M.shape[1]))); b.append(B[1:])
  i=Y.index[start:]
  return pd.Series(e,i),pd.Series(s,i),pd.DataFrame(b,i,columns=list(c))
rmse=lambda e: float(np.sqrt((e**2).mean()))
def dm(e1,e2):
  """Diebold-Mariano t-stat with Newey-West errors: positive means e2 is the smaller error."""
  x=(e1**2-e2**2).values
  return float(sm.OLS(x,np.ones(len(x))).fit(cov_type='HAC',cov_kwds={'maxlags':5}).tvalues[0])
def halflife(e):
  a=np.polyfit(e.values[:-1],e.values[1:],1)[0]
  return -math.log(2)/math.log(a) if 0<a<1 else None
def one(d,D,c,wins,end):
  o=dict(id='+'.join(c),name=' + '.join(NAMES[k] for k in c),k=len(c))
  for w,s in wins.items():
    L=d.loc[s:end]; C=L.diff().dropna()
    for tag,Y in (('lev',L),('chg',C)):
      m=ols(Y,c); h=m.get_robustcov_results('HAC',maxlags=5); X=sm.add_constant(Y[list(c)]).values
      q=dict(r2=r(m.rsquared,3),sigma=r(math.sqrt(m.scale),2),b=[r(v,3) for v in m.params.iloc[1:]],nw=[r(v,1) for v in h.tvalues[1:]],
        vif=r(max(vif(X,i) for i in range(1,X.shape[1])),2),n=int(m.nobs),adj=r(m.rsquared_adj,3),f=r(m.fvalue,1),
        coefs=[dict(term='Intercept' if i==0 else NAMES[c[i-1]],b=r(m.params.iloc[i],4),se=r(m.bse.iloc[i],4),t=r(m.tvalues.iloc[i],2),p=r(m.pvalues.iloc[i],4),nw=r(h.tvalues[i],2),hse=r(h.bse[i],4),vif=r(vif(X,i),2) if i else None) for i in range(X.shape[1])])
      if tag=='lev':
        q.update(eg=r(coint(Y.y,Y[list(c)],maxlag=1,autolag=None)[1],2),hl=r(halflife(m.resid),1),fair=r(m.fittedvalues.iloc[-1],2),resid=r(m.resid.iloc[-1],2),z=r(m.resid.iloc[-1]/math.sqrt(m.scale),2),fit=[r(v,2) for v in m.fittedvalues])
      o[tag+w]=q
  # Changes lose the first row, so start one row earlier there: both score the same days.
  e,s,b=walk(d,c,start=TRAIN+1); ex,_,_=walk(d,c,True,start=TRAIN+1); ec,_,bc=walk(D,c)
  assert e.index.equals(ec.index)
  o['oos']=dict(roll=r(rmse(e),2),expand=r(rmse(ex),2),chg=r(rmse(ec),2),z=r(e.iloc[-1]/s.iloc[-1],2),resid=r(e.iloc[-1],2),n=len(e))
  o['stab']=r(float((b.std()/b.mean().abs()).max()),2); o['flips']=int(((np.sign(b)!=np.sign(b.median())).any(axis=1)).sum())
  return o,e,ec,s,ex
def rank(rows):
  g=lambda f: pd.Series([f(o) for o in rows],dtype=float).rank(method='average')
  R=pd.DataFrame({'oos':(g(lambda o:o['oos']['roll'])+g(lambda o:o['oos']['expand'])+g(lambda o:o['oos']['chg']))/3,
    'stab':g(lambda o:o['stab']),'vif':g(lambda o:round(max(o['lev3m']['vif'],o['lev6m']['vif']),1)),
    'nw':g(lambda o:-min(abs(t) for w in ('lev3m','lev6m','chg3m','chg6m') for t in o[w]['nw'])),
    'eg':g(lambda o:(o['lev3m']['eg']+o['lev6m']['eg'])/2),
    'hl':g(lambda o:np.mean([o[w]['hl'] or 0 for w in ('lev3m','lev6m')]))})
  for o,v,p in zip(rows,R.values,R.mean(axis=1)): o['ranks']=[r(x,1) for x in v]; o['score']=r(p,2)
def loadings(rate):
  """bp move in 2s5s10s for +1bp in each 1y forward (0y1y..9y1y), annual swaps on a flat curve."""
  def fly(f):
    df=np.cumprod(1/(1+f)); S=lambda n:1e4*(1-df[n-1])/df[:n].sum(); return 2*S(5)-S(2)-S(10)
  f=np.full(10,rate); return np.array([fly(f+1e-4*np.eye(10)[i])-fly(f) for i in range(10)])
def overlap(d,wins,end):
  L=d.loc[wins['6m']:end]; w=loadings(float(L.F.mean())/1e4); e=np.eye(10)
  legs={'F':e[1],'A':-e[1]+2*e[2]-e[3],'B':-e[2]+2*e[3]-e[4]}; legs['A5'],legs['B5']=legs['A'],legs['B']
  def half(f):  # same fly on half-year forwards, to bump only the first 6 months
    df=np.cumprod(1/(1+f/2)); S=lambda n:1e4*(1-df[2*n-1])/df[1:2*n:2].sum(); return 2*S(5)-S(2)-S(10)
  h=np.full(20,float(L.F.mean())/1e4); fix=half(h+1e-4*np.eye(20)[0])-half(h)
  out=dict(fix=r(fix,2),load=[r(v,3) for v in list(w[:5])+[w[5:].sum()]],pairs=[])
  for c in (('F','A'),('F','B'),('E','A'),('E','B'),('F','A5')):
    f,a=c; q=dict(id='+'.join(c),name=' + '.join(NAMES[k] for k in c)); C=L.diff().dropna()
    j=ols(L,c); u=sm.OLS(L[a],sm.add_constant(L[f])).fit().resid; O=pd.DataFrame({'y':L.y,'f':L[f],'u':u}); o=ols(O,('f','u'))
    jd=ols(C,c)
    q.update(corr=r(L[f].corr(L[a]),2),corr_chg=r(C[f].corr(C[a]),2),vif=r(1/(1-L[f].corr(L[a])**2),2),
      f_alone=r(ols(L,(f,)).params.iloc[1],3),f_joint=r(j.params.iloc[1],3),f_orth=r(o.params.iloc[1],3),
      a_alone=r(ols(L,(a,)).params.iloc[1],3),a_joint=r(j.params.iloc[2],3),a_orth=r(o.params.iloc[2],3),a_chg=r(jd.params.iloc[2],3),
      r2_f=r(ols(L,(f,)).rsquared,3),r2_add=r(j.rsquared-ols(L,(f,)).rsquared,3))
    if f=='F':
      b=np.linalg.lstsq(np.array([legs[f],legs[a]]).T,w,rcond=None)[0]; mech=L[list(c)].values@b; g=L.y-mech; g=g-g.mean()
      q.update(mech=[r(v,3) for v in b],mech_r2=r(1-(g**2).sum()/((L.y-L.y.mean())**2).sum(),2),
        strip=[r(v,3) for v in ols(L.assign(y=L.y-mech),c).params.iloc[1:]])
    out['pairs'].append(q)
  return out
def trade(y,z,k,exit_at=.5):
  """Backtest-tab rules on walk-forward z: first close past k sigma, exit inside 0.5 sigma, stop 1 sigma further, 10-day cap."""
  pos=0; t=[]; y,z=y.values,z.values
  for j in range(1,len(y)):
    if pos:
      out=z[j]*pos>=-exit_at or z[j]*pos<=min(-3,-abs(z0)-1) or j-i>=10
      if out: t.append(pos*(y[j]-y[i])); pos=0
    elif abs(z[j])>=k>abs(z[j-1]): pos=-1 if z[j]>0 else 1; i,z0=j,z[j]
  if pos: t.append(pos*(y[-1]-y[i]))
  return dict(k=k,n=len(t),won=int(sum(v>0 for v in t)),pnl=r(sum(t),1),open=bool(pos))
def compare(df,end):
  d=frame(df).loc[:end]; D=d.diff().iloc[1:]; wins=um.windows(end); rows,err={},{}
  if len(d)<2*TRAIN: raise SystemExit(f'compare_specs needs at least {2*TRAIN} days of history')
  for c in SPECS+EXTRA+WITH_X+FWD+GER:
    o,e,ec,s,ex=one(d,D,c,wins,end); o['asked']=c in SPECS or c[:-1] in SPECS+[()]; rows[o['id']]=o; err[o['id']]=(e,ec,s,ex)
  allrows=list(rows.values()); rank(allrows)
  best,base='+'.join(um.MODEL),'F+A5'; e,ec,s,ex=err[best]; ea,_,sa,_=err['+'.join(um.ALT)]; f=(d.y.diff().shift(-1)).reindex(e.index)
  q=pd.DataFrame({'d':f,'e':e}).dropna(); m=sm.OLS(q.d,sm.add_constant(q.e)).fit(cov_type='HAC',cov_kwds={'maxlags':5})
  g=d.y.diff().shift(-2).reindex(e.index); q2=pd.DataFrame({'d':g,'e':e}).dropna(); m2=sm.OLS(q2.d,sm.add_constant(q2.e)).fit(cov_type='HAC',cov_kwds={'maxlags':5})
  tests=dict(dm_vs_F=r(dm(err['F'][0],e),1),dm_chg=r(dm(err['F'][1],ec),1),
    revert=r(m.params.e,2),revert_t=r(m.tvalues.e,1),revert2=r(m2.params.e,2),revert2_t=r(m2.tvalues.e,1),zero_chg=r(rmse(D.y.reindex(e.index)),2),
    ac={k:r(D[k].autocorr(1),2) for k in ('y','F','A','B','E')},
    smooth=[dict(k=k,roll=r(rmse(walk(d,('F','A' if k==1 else f'A{k}','X'),start=TRAIN+1)[0]),2)) for k in (1,)+um.LENGTHS],
    trades=[trade(d.y.reindex(e.index),e/s,k) for k in (1.5,2)],
    alt=dict(z=r(ea.iloc[-1]/sa.iloc[-1],2),trades=[trade(d.y.reindex(ea.index),ea/sa,k) for k in (1.5,2)]),  # the same without the 5-day average
    below=int((lambda v: next((i for i,x in enumerate(v[::-1]) if x>-1),len(v)))(list(e/s))))
  # t-stat of each model's extra error against the page's model: above 2, the page's model is clearly better.
  for o in allrows: o['dm']=None if o['id']==best else [r(dm(err[o['id']][j],err[best][j]),1) for j in (0,3,1)]
  return dict(end=end,start6=str(d.loc[wins['6m']:].index[0].date()),start3=str(d.loc[wins['3m']:].index[0].date()),oos_from=str(e.index[0].date()),oos_n=len(e),best=best,base=base,specs=sorted(allrows,key=lambda o:o['score']),overlap=overlap(d,wins,end),tests=tests)
def page(R):
  """The part of compare() that the page draws."""
  ids=['+'.join(c) for c in PAGE]; ids=ids if R['best'] in ids else [R['best']]+ids; by={o['id']:o for o in R['specs']}; specs=[]
  for i in ids:
    o=by[i]
    specs.append(dict(id=i,label=' + '.join(SHORT.get(x,NAMES[x]) for x in i.split('+')),
      **{x:o[x] for x in ('name','oos','dm','stab','flips','lev3m','lev6m','chg3m','chg6m')}))
  return {**{x:R[x] for x in ('end','start6','start3','oos_from','oos_n','best','tests')},'specs':specs}
if __name__=='__main__':
  df=um.load(sys.argv[1]); end=sys.argv[2] if len(sys.argv)>2 else str(df.index[-1].date()); R=compare(df,end)
  for o in R['specs']:
    print(f"{o['score']:5} {o['name']:48} asked={o['asked']!s:5} oos {o['oos']} stab {o['stab']} flips {o['flips']} ranks {o['ranks']}")
    for w in ('lev6m','lev3m','chg6m','chg3m'): print('       ',w,{k:v for k,v in o[w].items() if k!='fit'})
  print(json.dumps(R['overlap'],indent=0)); print(json.dumps(R['tests']))
