"""Opt-in native Alchemy bounds. No scene or rig mutations."""
import numpy as np
from . import pose_math as P


def export_options(model, options):
    model.bounds_mode = options.mode
    model.skin_bounds = bool(getattr(options, 'skin_bounds', False))
    model.piece_bounds = bool(getattr(options, 'piece_bounds', False))


def configure(builder, model, default_mode):
    mode=getattr(model,'bounds_mode',default_mode)
    builder.skin_bounds = mode=='SKIN' and bool(getattr(model,'skin_bounds',False))
    builder.piece_bounds = mode!='SKIN' and bool(getattr(model,'piece_bounds',False))
    builder.motion_bounds = {}
    if not (builder.skin_bounds or builder.piece_bounds):return
    for mesh in model.meshes:
        p=np.asarray(mesh.positions,dtype=float)+np.asarray(getattr(model,'shift',np.zeros(3)))
        builder.motion_bounds[id(mesh)]=(p.copy(),p.copy())
    anim=getattr(model,'animation',None)
    if anim is None or not getattr(model,'bones',None):return
    from .export_core import rest_local
    rest=rest_local(model.bones)
    inverse=[]
    for bone in model.bones:
        matrix=np.eye(4);matrix[:3,:3]=bone.frame;matrix[:3,3]=bone.head
        inverse.append(np.linalg.inv(matrix))
    inverse=np.array(inverse)
    rotations={name:P.quat_to_rows(q).transpose(0,2,1) for name,(q,t) in anim.tracks.items()}
    for frame in range(anim.n):
        world=[]
        for i,bone in enumerate(model.bones):
            local=np.eye(4);r,t=rest[i]
            if bone.name in anim.tracks:
                r=rotations[bone.name][frame]
                trans=anim.tracks[bone.name][1]
                if trans is not None:t=trans[frame]
            sc=anim.scales.get(bone.name)
            local[:3,:3]=r if sc is None else r@np.diag(sc[frame])
            local[:3,3]=t
            world.append(world[bone.parent]@local if bone.parent>=0 else local)
        transforms=np.array(world)@inverse
        for mesh in model.meshes:
            if mesh.joints is None or mesh.weights is None:continue
            p=np.asarray(mesh.positions,dtype=float)+np.asarray(getattr(model,'shift',np.zeros(3)))
            lo,hi=builder.motion_bounds[id(mesh)]
            # Include each positive influence, a conservative enclosure even if
            # the target's palette limit requires pruning/renormalizing weights.
            for k in range(mesh.joints.shape[1]):
                j=mesh.joints[:,k];valid=(j>=0)&(j<len(transforms))&(mesh.weights[:,k]>1e-6)
                matrix=transforms[j[valid]]
                posed=np.einsum('nij,nj->ni',matrix[:,:3,:3],p[valid])+matrix[:,:3,3]
                lo[valid]=np.minimum(lo[valid],posed);hi[valid]=np.maximum(hi[valid],posed)


def box(builder, lo, hi):
    return builder.obj('igAABox',{2:tuple(float(x) for x in lo),3:tuple(float(x) for x in hi)})


def geometry(builder, positions):
    if not getattr(builder,'piece_bounds',False):return None
    return box(builder,np.min(positions,axis=0),np.max(positions,axis=0))


def skin(builder, model):
    if not builder.skin_bounds:return None
    ranges=list(builder.motion_bounds.values())
    if not ranges:return None
    return box(builder,np.min([lo.min(0) for lo,hi in ranges],0),np.max([hi.max(0) for lo,hi in ranges],0))


def animated_piece(builder, geometry_node, mesh, vertices):
    if not builder.piece_bounds:return
    ranges=builder.motion_bounds.get(id(mesh))
    if ranges is not None:
        lo,hi=ranges
        existing=geometry_node.get(3)
        low=tuple(float(x) for x in lo[vertices].min(0))
        high=tuple(float(x) for x in hi[vertices].max(0))
        if existing is not None:
            existing.fields[2],existing.fields[3]=low,high
        else:
            geometry_node.fields[3]=box(builder,low,high)
