import sys; sys.path.insert(0,"src")
import numpy as np, io, contextlib
from styleengine import calibrate as c
from styleengine.movematch import ci
p=sys.argv[1]
with contextlib.redirect_stdout(io.StringIO()): x,m,real,_=c.fit(p,temps=(.3,))
g=np.unique(x.game_id,return_inverse=True)[1]
hi={k:ci(np.asarray(v,float),g) for k,v in real.items()}
for T in (.05,.1,.15,.2,.25,.3,.35,.4,.5,.6,.65,.7,.75):
    s=c.summary(x,m,c.distribution(x,m,T))
    ok={k:hi[k][1]<=v.mean()<=hi[k][2] for k,v in s.items()}
    d={k:ci(v-np.asarray(real[k],float),g) for k,v in s.items()}
    print(p,T,"  ".join(f"{k} {v.mean():.3f}{'' if ok[k] else ' OUT'}" for k,v in s.items()),"| engine-real loss %+.2f [%+.2f, %+.2f] blunders %+.2f [%+.2f, %+.2f]"%(*d["loss"],*d["blunders"]))
for T in dict(fischer=(.6,.7),kasparov=(.3,.35),carlsen=(.1,.2,.3))[p]:
    print("T",T); c.guard_table(x,m,T)
