"""Conservative target-native bind preparation for static Actor exports."""
from functools import lru_cache
from pathlib import Path
import json
import numpy as np
from .bind_axes import _swing
from .root_motion import normalize_actor_root

@lru_cache(maxsize=1)
def profiles():
    return json.loads((Path(__file__).parent/'data/target_bind_profiles.json').read_text())

def topology(bones):
    return tuple(sorted((b.name,bones[b.parent].name if b.parent>=0 else None) for b in bones))

def reference_topology(reference):
    return tuple(sorted((b['name'],b['parent']) for b in reference))

def equivalent(bones, reference):
    """Native rest pose, invariant to a uniform global object transform."""
    actual={b.name:b for b in bones};ref={b['name']:b for b in reference}
    if set(actual)!=set(ref):return False
    anchor='Bip01' if 'Bip01' in ref else next(iter(ref))
    a=actual[anchor];rr=np.asarray(ref[anchor]['frame']);rh=np.asarray(ref[anchor]['head'])
    names=sorted(ref)
    ah=np.array([a.frame.T@(actual[n].head-a.head) for n in names])
    bh=np.array([rr.T@(np.asarray(ref[n]['head'])-rh) for n in names])
    denom=float((bh*bh).sum());scale=float((ah*bh).sum()/denom) if denom>1e-12 else 1
    if scale<=0:return False
    if not np.allclose(ah,bh*scale,atol=max(1e-3,abs(scale)*1e-3),rtol=0):return False
    return all(np.allclose(a.frame.T@actual[n].frame,rr.T@np.asarray(ref[n]['frame']),atol=2e-4,rtol=0) for n in names)

def prepare(skin):
    game=skin.game;available=profiles().get(game,[]);shape=topology(skin.bones)
    matching=[r for r in available if reference_topology(r['bones'])==shape]
    for r in matching:
        if equivalent(skin.bones,r['bones']):
            skin.native_bind_preserved=r['sample'];return [],[]
    by={b.name:i for i,b in enumerate(skin.bones)}
    # Prefer the same target hierarchy; otherwise use its ordinary biped.
    candidates=matching or [r for r in available if r['sample'].lower()=='0101.igb']
    if not candidates:return [],[]
    reference={b['name']:b for b in candidates[0]['bones']}
    fixed=[]
    for name,ref in reference.items():
        i=by.get(name)
        if i is None:continue
        children=[(n,c) for n,c in reference.items() if c['parent']==name and n in by and skin.bones[by[n]].parent==i]
        if len(children)!=1:continue
        cname,child=children[0]
        # Only infer axes confirmed as longitudinal in every matching profile.
        valid=True
        for candidate in candidates:
            cb={b['name']:b for b in candidate['bones']}
            if name not in cb or cname not in cb:valid=False;break
            delta=np.asarray(cb[cname]['head'])-np.asarray(cb[name]['head']);length=np.linalg.norm(delta)
            if length<1e-6 or np.linalg.norm(np.asarray(cb[name]['frame']).T@(delta/length)-[1,0,0])>.02:valid=False;break
        if not valid:continue
        bone=skin.bones[i];delta=skin.bones[by[cname]].head-bone.head;length=np.linalg.norm(delta)
        if length<1e-6:continue
        direction=delta/length
        if float(bone.frame[:,0]@direction)>=np.cos(np.deg2rad(45)):continue
        frame=np.asarray(ref['frame']);bone.frame=_swing(frame[:,0],direction)@frame;fixed.append(name)
    # Special native hierarchies with consistently nonzero root offsets keep
    # that convention. Unknown non-bipeds and weighted roots are never moved.
    def pivot_distance(r):
        b={v['name']:v for v in r['bones']}
        if 'Bip01' not in b or 'Bip01 Pelvis' not in b:return None
        return float(np.linalg.norm(np.asarray(b['Bip01']['head'])-b['Bip01 Pelvis']['head']))
    offsets=[v for r in matching if (v:=pivot_distance(r)) is not None]
    humanoid={'Bip01','Bip01 Pelvis','Bip01 Spine','Bip01 L Thigh','Bip01 R Thigh','Bip01 L UpperArm','Bip01 R UpperArm'}.issubset(by)
    warnings=[]
    if humanoid and (not offsets or any(v<1e-3 for v in offsets)):
        warnings=normalize_actor_root(skin)
    elif offsets and any(v>1e-3 for v in offsets):
        warnings=['note: retained the nonzero root/pelvis convention of this target-native special skeleton.']
    if fixed:skin.repaired_bind_axes=tuple(fixed)
    return fixed,warnings
