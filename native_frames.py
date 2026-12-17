"""Preserve source joint axes that a rotation-only edit bone cannot represent."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import numpy as np
from .native_import import bind_signature


def orientation(frame):
    # The visible bone follows Alchemy +X. Keep +Y as the roll reference,
    # rebuilding the third axis when the file has a reflection or shear.
    x = frame[:, 0]
    if np.linalg.norm(x) < 1e-10:
        return np.eye(3)
    x = x / np.linalg.norm(x)
    z = np.cross(x, frame[:, 1])
    if np.linalg.norm(z) < 1e-10:
        z = np.cross(x, np.eye(3)[np.argmin(np.abs(x))])
    z = z / np.linalg.norm(z)
    return np.column_stack((x, np.cross(z, x), z))


def fingerprint(records):
    digest = hashlib.sha256()
    for name, parent, head, frame in sorted(records, key=lambda item: item[0]):
        digest.update(json.dumps([name, parent]).encode())
        for data in (head, frame):
            digest.update(np.rint(np.asarray(data) * 1e5).astype('<i8').tobytes())
    return digest.hexdigest()


@lru_cache(maxsize=1)
def references():
    return json.loads((Path(__file__).parent / 'data/native_frame_ids.json').read_text())


def remember(obj, model):
    by_index = {b.index: b.name for b in model.bones}
    key = fingerprint((b.name, by_index.get(b.parent), b.pos_world, b.rot_world) for b in model.bones)
    if key not in references():
        return
    obj['mua_native_frame_id'] = key
    obj['mua_frame_signature'] = bind_signature(obj)
    # Store only non-rigid matrices and frames subject to Blender roll loss.
    from .pose_math import joint_frame_from_blender
    extra = {}
    for b in model.bones:
        current = joint_frame_from_blender(np.asarray(obj.data.bones[b.name].matrix_local)[:3, :3])
        if np.max(np.abs(current - b.rot_world)) > 2e-5:
            extra[b.name] = b.rot_world.tolist()
    obj['mua_frame_extras'] = json.dumps(extra, separators=(',', ':'))


def restore(obj, skin):
    # Never overwrite an edited rest pose or apply one game's special bind
    # to another target. Posing and weight painting leave the rest data intact.
    key = obj.get('mua_native_frame_id')
    if not key or skin.game not in references().get(key, ()):
        return False
    if obj.get('mua_frame_signature') != bind_signature(obj):
        return False
    extra = json.loads(obj.get('mua_frame_extras', '{}'))
    for b in skin.bones:
        if b.name in extra:
            b.native_frame = np.asarray(extra[b.name], dtype=float)
    return True
