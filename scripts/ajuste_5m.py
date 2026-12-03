"""3-dic-2026: intento de ajustar el experimento de 5m (falsa ruptura del rango asiático, BTC/ETH, 1 año).
Ninguna variante gana tras comisiones; sin comisiones queda en ~0R (la idea no tiene ventaja). Se apagó.
Uso: python scripts/ajuste_5m.py"""
import sys; from pathlib import Path; sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import numpy as np, pandas as pd
from analizador.indicadores import atr as A, rsi as RS
R=str(Path(__file__).resolve().parent.parent/'data')
def carga(m):
    a=pd.read_csv(f'{R}/intradia/{m}_5m.csv.gz',index_col='fecha'); b=pd.read_csv(f'{R}/{m}/5m.csv',index_col='fecha')
    df=pd.concat([a,b]); df.index=pd.to_datetime(df.index,utc=True); df=df[~df.index.duplicated(keep='last')].sort_index()
    return df[['open','high','low','close','volume']].astype(float)
def rs(df,rule):
    return df.resample(rule,label='left',closed='left').agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'}).dropna()
TAKER=0.0008; MAKER=0.0002
def sim(df, ent, limite=False, obj_maker=False):
    """ent: (t, d, precio_entrada|None, stop, obj, t_fin). None = mercado en open[t+1]. Limite: orden límite en precio, se llena si el precio lo cruza antes de t_fin_lim (ent[6])."""
    o,h,l,c=(df[x].to_numpy() for x in ('open','high','low','close')); n=len(df); idx=df.index
    out=[]; libre=0
    for en in ent:
        t,d,pe,stop,obj,tf=en[:6]
        if t+1>=n or t<libre: continue
        if pe is None:
            e=o[t+1]; ce=TAKER; i0=t+1
        else:
            tlim=en[6]; i0=None
            for i in range(t+1,min(tlim,n-1)+1):
                if (l[i]<pe if d>0 else h[i]>pe): i0=i; break
                if (h[i]>=obj if d>0 else l[i]<=obj): break
            if i0 is None: continue
            e=pe; ce=MAKER
        R_=(e-stop)*d
        if R_<=0 or (obj-e)*d<=0: continue
        res=None
        for i in range(i0,min(tf,n-1)+1):
            if (l[i]<=stop if d>0 else h[i]>=stop):
                x=o[i] if ((o[i]<stop) if d>0 else (o[i]>stop)) and i>i0 else stop; res=(x,TAKER,'stop'); break
            if i>i0 or pe is not None or True:
                if (h[i]>=obj if d>0 else l[i]<=obj): res=(obj,MAKER if obj_maker else TAKER,'obj'); break
        else:
            i=min(tf,n-1); res=(c[i],TAKER,'tiempo')
        bruto=(res[0]-e)*d/R_; neto=bruto-(ce*e+res[1]*res[0])/R_
        out.append((idx[t],d,bruto,neto,R_/e*100,i-t,res[2])); libre=i+1
    return pd.DataFrame(out,columns=['fecha','d','bruto','neto','stop_pct','velas','motivo'])
def linea(nombre,res):
    s=[]
    tot=[]
    for m,r in res.items():
        if r.empty: s.append(f'{m}: 0'); continue
        corte=pd.Timestamp('2026-05-25',tz='UTC')
        a=r[r.fecha<corte].neto; b=r[r.fecha>=corte].neto
        s.append(f'{m}: n={len(r):3} gana={(r.neto>0).mean()*100:3.0f}% br={r.bruto.mean():+.2f} ne={r.neto.mean():+.2f} [{a.mean():+.2f}/{b.mean():+.2f}] tot={r.neto.sum():+5.1f} st={r.stop_pct.median():.2f}%')
        tot.append(r.neto.sum())
    print(f'{nombre:44}', ' | '.join(s), f'|| T={sum(tot):+.1f}', flush=True)
D={m:carga(m) for m in ('btc','eth')}
def prep(df):
    x=df.copy(); x['atr']=A(df); x['rsi']=RS(df['close']); x['vm']=df.volume.rolling(20).mean()
    x['dia']=x.index.floor('D'); x['hora']=x.index.hour+x.index.minute/60
    h4=df['close'].resample('4h',label='right',closed='left').last().dropna()
    x['t4']=np.sign(h4-h4.rolling(50).mean()).reindex(x.index,method='ffill').fillna(0)
    return x
X={m:prep(d) for m,d in D.items()}
def gen(x, fin_asia=8, ini=8, fin=20, perf_max=0.5, stop_min=0.4, colchon=0.1, obj='opuesto', rsi=None, entrada='mercado', vol=None, tend=False, rmin=0, unaxdia=False):
    h,l,c=x.high.to_numpy(),x.low.to_numpy(),x.close.to_numpy(); hr=x.hora.to_numpy(); a=x.atr.to_numpy(); r=x.rsi.to_numpy(); v=x.volume.to_numpy(); vm=x.vm.to_numpy(); o=x.open.to_numpy(); t4=x.t4.to_numpy()
    ent=[]
    for dia,g in x.groupby('dia'):
        pos=x.index.get_indexer(g.index); hh=hr[pos]; asi=pos[hh<fin_asia]
        if len(asi)<fin_asia*12*0.9: continue
        H,L=h[asi].max(),l[asi].min(); W=H-L
        hechos=set(); ext={1:None,-1:None}; rx={1:100,-1:0}; t0={1:None,-1:None}
        for t in pos[(hh>=ini)&(hh<fin)]:
            for d in (1,-1):
                if d in hechos: continue
                if d==1 and l[t]<L:
                    ext[1]=min(ext[1] or l[t],l[t]); rx[1]=min(rx[1],r[t]); t0[1]=t0[1] or t
                if d==-1 and h[t]>H:
                    ext[-1]=max(ext[-1] or h[t],h[t]); rx[-1]=max(rx[-1],r[t]); t0[-1]=t0[-1] or t
                e=ext[d]
                if e is None: continue
                if abs(e-(L if d==1 else H))>perf_max*W: hechos.add(d); continue
                if (c[t]>L if d==1 else c[t]<H):
                    hechos.add(d)
                    if unaxdia: hechos.update((1,-1))
                    if rsi is not None and not (rx[d]<=rsi if d==1 else rx[d]>=100-rsi): continue
                    if vol is not None and not (v[t]>=vol*vm[t]): continue
                    if tend and t4[t]==-d: continue
                    lvl=L if d==1 else H
                    o_={'opuesto':H if d==1 else L,'medio':(H+L)/2}.get(obj)
                    if entrada=='mercado':
                        pe=None; ref=c[t]
                    else:  # límite en el nivel recuperado
                        pe=lvl; ref=lvl
                    stop=e-d*colchon*a[t]
                    if (ref-stop)*d<ref*stop_min/100: stop=ref-d*ref*stop_min/100
                    if isinstance(obj,(int,float)): o_=ref+d*obj*(ref-stop)*d
                    if rmin and (o_-ref)*d<rmin*(ref-stop)*d: continue
                    ent.append((t,d,pe,stop,o_,pos[-1],pos[-1]))
    return sorted(ent)
def run(nombre, **kw):
    linea(nombre,{m:sim(D[m],gen(X[m],**{k:v for k,v in kw.items() if k!='obj_maker'}),obj_maker=kw.get('obj_maker',False)) for m in D})
if __name__=='__main__':
    run('base (lo que corre)')
    for sm in (0.6,0.8,1.0,1.5): run(f'stop min {sm}%',stop_min=sm)
    run('obj medio',obj='medio'); run('obj 2R',obj=2.0); run('obj 3R stop0.8',obj=3.0,stop_min=0.8)
    for rv in (30,25): run(f'rsi<= {rv}',rsi=rv); run(f'rsi<= {rv} stop0.8',rsi=rv,stop_min=0.8)
    run('vol>=1.5',vol=1.5); run('tend4h',tend=True)
    run('entrada limite en nivel',entrada='limite'); run('limite stop0.8',entrada='limite',stop_min=0.8)
    run('13-20 UTC',ini=13); run('8-13 UTC',fin=13); run('perf max 0.25',perf_max=0.25)
    run('rmin 1.5',rmin=1.5); run('rmin 2 stop0.8',rmin=2,stop_min=0.8)
