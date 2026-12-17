"""Show anatomical chains without changing Raven's authored rest axes."""
import math
import re

import bpy
from mathutils import Vector, Quaternion

_SHAPE = ".Alchemy joint display"
_FORWARD = Vector((0, 1, 0))


def _shape():
    # Keep one shared widget outside all scene collections and exports.
    widget = bpy.data.objects.get(_SHAPE)
    if widget and widget.get("mua_joint_widget") and not widget.users_collection:
        return widget
    mesh = bpy.data.meshes.new(_SHAPE)
    mesh.from_pydata([(0, 0, 0), (.1, .1, .1), (.1, .1, -.1),
                      (-.1, .1, -.1), (-.1, .1, .1), (0, 1, 0)], [],
                     [(0, 2, 1), (0, 3, 2), (0, 4, 3), (0, 1, 4),
                      (5, 1, 2), (5, 2, 3), (5, 3, 4), (5, 4, 1)])
    mesh.update()
    widget = bpy.data.objects.new(_SHAPE, mesh)
    widget["mua_joint_widget"] = True
    return widget


def _part(name):
    name = re.sub(r'[ _.-]', '', name.casefold())
    return re.sub(r'^bip0*1', '', name)


def _anatomical_child(bone):
    # Only use a real child. Never point a head at its ponytail or an arm
    # at an effect helper, even when it happens to be the first child.
    part = _part(bone.name)
    if not part:
        return None
    children = [(_part(c.name), c) for c in bone.children
                if (c.head_local - bone.head_local).length > 1e-6]
    if not children:
        return None
    side = part[:1] if part[:1] in ('l', 'r') else ''
    key = part[len(side):]
    chain = {'clavicle': 'upperarm', 'upperarm': 'forearm', 'forearm': 'hand',
             'thigh': 'calf', 'calf': 'horselink|foot', 'horselink': 'foot',
             'foot': 'toe0?', 'neck': 'head', 'head': 'headnub',
             'pelvis': 'spine[0-9]*'}
    if key == 'hand':
        # The central digit is a better palm direction than the thumb.
        for finger in ('finger20', 'finger2', 'finger1', 'finger10'):
            matches = [c for n, c in children if n == side + finger]
            if len(matches) == 1:
                return matches[0]
        return None
    if key in chain:
        pattern = side + '(?:' + chain[key] + ')'
    elif re.fullmatch('spine[0-9]*', part):
        pattern = 'spine[0-9]*|neck'
    else:
        stem = re.fullmatch(r'((?:l|r)?(?:finger|toe)|.*tail|.*wing)[0-9]*', part)
        if not stem:
            return None
        pattern = re.escape(stem[1]) + r'[0-9]*(?:nub)?'
    matches = [c for n, c in children if re.fullmatch(pattern, n)]
    return matches[0] if len(matches) == 1 else None


def _helper(name):
    return (re.fullmatch(r"(?:preserve)?(?:fx|dummy|null|helper|socket|attach|motion|footsteps|gun)\d*", name)
            or name.endswith(("snap", "helper", "socket", "lookat")))


def destinations(bone):
    child = _anatomical_child(bone)
    if child is not None:
        return [child]
    part = _part(bone.name)
    if part in {"motion", "root", "actorroot", "footsteps"} or _helper(part):
        return []
    children = [c for c in bone.children if not _helper(_part(c.name))
                and (c.head_local - bone.head_local).length > 1e-6]
    if not part:
        # Keep the biped control distinct from the deforming skeleton.
        if len(children) < 2 or any(_part(c.name) in ("lthigh", "rthigh") for c in children):
            return []
    if part == "head":
        children = [c for c in children if not re.search(
            "ponytail|hattail|jaw|brow|lip|nose|cheek|eye|forehead|mouth", _part(c.name))]
    if part == "jaw":
        return []
    # Creature rigs can have completely unrelated joint names. At a fork
    # show each real outgoing link, rather than picking an arbitrary limb.
    return children


def _branch_shape(vectors):
    import hashlib
    coordinates = tuple(tuple(v) for v in vectors)
    suffix = hashlib.sha256(repr(coordinates).encode()).hexdigest()[:20]
    name = _SHAPE + "." + suffix
    widget = bpy.data.objects.get(name)
    if widget and widget.get("mua_joint_widget") and not widget.users_collection:
        return widget
    vertices, faces = [], []
    template = _shape().data
    for v in vectors:
        offset = len(vertices)
        rotation = _rotation(v)
        vertices.extend((rotation @ point.co) * v.length for point in template.vertices)
        faces.extend(tuple(offset + i for i in poly.vertices) for poly in template.polygons)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    widget = bpy.data.objects.new(name, mesh)
    widget["mua_joint_widget"] = True
    return widget


def _rotation(vector):
    axis = _FORWARD.cross(vector)
    angle = math.atan2(axis.length, vector.y)
    if axis.length < 1e-10:
        axis = Vector((1, 0, 0))
    return Quaternion(axis, angle)


def apply(obj):
    widget = None
    for pb in obj.pose.bones:
        b = pb.bone
        targets = destinations(b)
        if not targets or pb.custom_shape is not None:
            continue
        inverse = b.matrix_local.to_3x3().inverted()
        vectors = [inverse @ (c.head_local - b.head_local) for c in targets]
        if len(vectors) > 1:
            pb.custom_shape = _branch_shape(vectors)
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (1, 1, 1)
            continue
        vector = vectors[0]
        if (vector - _FORWARD * b.length).length <= max(1e-6, b.length * .00002):
            continue
        if widget is None:
            widget = _shape()
        pb.custom_shape = widget
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (vector.length,) * 3
        pb.custom_shape_rotation_euler = _rotation(vector).to_euler()
