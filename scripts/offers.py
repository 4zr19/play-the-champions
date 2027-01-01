# In the same real positions: how often did Tal offer 2+ points of material, and how often would the engine (temperature 0.4)?
import chess,numpy as np,pandas as pd,torch
from styleengine.names import ROOT
from styleengine.fit_calculation import boards,combine
V=[0,1,3,3,5,9,100]
def see(b,sq):
    """Best net gain for the side to move from captures on sq."""
    v=b.piece_type_at(sq); best=0
    m=min((m for m in b.generate_legal_moves(to_mask=chess.BB_SQUARES[sq]) if b.piece_at(sq)),key=lambda m:V[b.piece_type_at(m.from_square)],default=None)
    if m is None: return 0
    b.push(m); g=V[v]-see(b,sq); b.pop()
    return max(0,g)
def offer(b,m):
    got=1 if b.is_en_passant(m) else V[b.piece_type_at(m.to_square) or 0]
    if m.promotion: return 0
    b.push(m)
    g=0 if b.is_checkmate() else max((see(b,s) for s in {x.to_square for x in b.generate_legal_captures()}),default=0)
    b.pop(); return g-got
d=ROOT/'models/tal'
x=pd.read_parquet(d/'judged_positions_val.parquet'); j=pd.read_parquet(d/'judged_moves_val.parquet')
r=pd.concat([pd.read_parquet(f) for f in d.glob('looks_val_*.parquet')]).sort_values('i',kind='stable').reset_index(drop=True)
r['u']=r.full-r.lp
def soft(l,T):
    z=l/T; z=z-pd.Series(z).groupby(r.i).transform('max').to_numpy(); e=np.exp(z); return e/pd.Series(e).groupby(r.i).transform('sum').to_numpy()
P={'complete engine T.4':soft(combine(r,.5,12.,'q64'),.4),'same, T1':soft(combine(r,.5,12.,'q64'),1.),'instinct only T.4':soft(r.lp.to_numpy(),.4),'instinct only T1':soft(r.lp.to_numpy(),1.)}
B=boards(x); r['off']=[offer(B[i],chess.Move.from_uci(m)) for i,m in zip(r.i,r.move)]
# a real offer: at least 2 more than the least material any move leaves hanging, so a piece that is lost anyway does not count
r['net']=r.off-r.groupby('i').off.transform('min').clip(lower=0)
r['sac']=r.net>=2
r['hit']=r.move==r.i.map(x.played)
r=r.merge(j[['i','move','loss']],on=['i','move'],how='left')
r.loc[r.hit,'loss']=r.i.map(x.loss)[r.hit]
games=np.unique(x.game_id,return_inverse=True)[1]; n=games.max()+1; rng=np.random.default_rng(0); W=rng.multinomial(n,np.ones(n)/n,2000)
def per(col): return np.bincount(games,pd.Series(col).groupby(r.i).sum().reindex(range(len(x)),fill_value=0),n)
c=np.bincount(games,minlength=n)
print(len(x),'positions',n,'games; with an offer possible',r.groupby('i').sac.any().mean())
for name,mask in (('all offers',r.sac),('sound offers (loss<.05)',r.sac&(r.loss<.05)),('costing .05-.2',r.sac&(r.loss>=.05)&(r.loss<.2)),('losing (>=.2)',r.sac&(r.loss>=.2)),('not judged',r.sac&r.loss.isna())):
    a=per(r.hit*mask*1.); print(f"\n{name}: Tal {a.sum():.0f} = {1000*a.sum()/len(x):.1f}/1000")
    for k,p in P.items():
        q=per(p*mask); D=1000*(W@(q-a))/(W@c); print(f"   {k:22s} {1000*q.sum()/len(x):5.1f}/1000  minus Tal {1000*(q-a).sum()/len(x):+.1f} [{np.quantile(D,.025):+.1f},{np.quantile(D,.975):+.1f}]  ratio {q.sum()/max(a.sum(),1):.2f}")
s=r[r.sac&r.hit&(r.loss<.05)]; p=P['complete engine T.4'][s.index]
print('\nhis sound offers: engine would play them',p.mean(),'| his other moves',P['complete engine T.4'][r.index[r.hit&~r.sac]].mean())
