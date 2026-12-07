"""Native legacy vertex arrays and Wii triangle strips."""
import struct
import numpy as np
from .template import RefMem


def build(B, name, pos, nrm, uv, ntris, flags, weights, joints, indexed, normals, texcoords, colors):
    from .export_core import _weld
    index = None
    if indexed and B.game != "MUA2_WII":
        arrays = [pos] + ([nrm] if normals else []) + ([uv] if texcoords else [])
        arrays += [weights, joints] if weights is not None else []
        arrays += [colors] if colors is not None else []
        inverse, first = _weld(arrays)
        if len(first) <= 65535:
            index = inverse.astype("<u2")
            pos, nrm, uv = pos[first], nrm[first], uv[first]
            if weights is not None:
                weights, joints = weights[first], joints[first]
            if colors is not None:
                colors = colors[first]
    lengths = B.obj("igPrimLengthArray1_1", {
        2: B.mem("igPrimLengthArray1_1", 2, np.full(ntris, 3, "<u4").tobytes()),
        3: ntris, 4: 32})
    if B.game == "MUA2_WII":
        specs = [(1, "igVec3fList", pos, "<f4", 1)]
        if normals:
            specs.append((3, "igVec3fList", nrm, "<f4", 1))
        if texcoords:
            specs.append((4, "igVec2fList", uv, "<f4", 1))
        if colors is not None:
            specs.append((2, "igVec4ucList", np.rint(np.clip(colors, 0, 1)*255), "u1", 1))
        if weights is not None:
            specs.extend([(5, "igFloatList", weights, "<f4", weights.shape[1]),
                          (6, "igUnsignedCharList", joints, "u1", joints.shape[1])])
        streams = [B.obj("igVertexData", {2: "", 3: B.numlist(cls, arr, dtype), 4: usage, 6: count})
                   for usage, cls, arr, dtype, count in specs]
        va = B.obj("igVertexArray2", {2: "", 3: B.objlist("igObjectList", streams),
                                     4: B.obj("igVertexStream", {5: None, 6: 3, 7: 0, 8: 0})})
        ga = B.obj("igGeometryAttr2", {2: 0, 4: va, 5: None, 6: lengths, 7: 4, 8: ntris})
    else:
        streams = [None] * 20
        def stream(slot, values, dtype="<f4"):
            from .igb_write import NewMem
            streams[slot] = B.add(NewMem(np.asarray(values, dtype=dtype).tobytes(), B.t.kind_of.index("Char"), -1, 1))
        stream(0, pos)
        fmt = 1
        if normals:
            stream(1, nrm)
            fmt |= 2
        if colors is not None:
            stream(2, colors)
            fmt |= 4
        if texcoords:
            stream(11, uv)
            fmt |= 0x10000
        fields = {2: B.add(RefMem(streams, *B.t.role("igVertexArray1_1", 2))),
                  3: len(pos), 4: 0, 5: 0, 7: None, 8: None, 10: None}
        if weights is not None:
            fmt |= (weights.shape[1] << 4) | (joints.shape[1] << 8)
            fields[7] = B.mem("igVertexArray1_1", 7, np.asarray(weights, "<f4").tobytes())
            fields[8] = B.mem("igVertexArray1_1", 8, np.asarray(joints, "u1").tobytes())
        fields[6] = struct.pack("<I", fmt)
        va = B.obj("igVertexArray1_1", fields)
        ia = B.obj("igIndexArray", {2: B.mem("igIndexArray", 2, index.tobytes()), 3: len(index)}) if index is not None else None
        ga = B.obj("igGeometryAttr1_5", {2: 0, 4: va, 5: ia, 6: 4, 7: ntris,
                                        8: 0, 9: None, 10: 0, 11: None, 12: None, 13: lengths})
    bound = B.obj("igAABox", {2: tuple(np.min(pos, axis=0)), 3: tuple(np.max(pos, axis=0))})
    return B.obj("igGeometry", {2: name, 3: bound, 5: flags, 7: B.objlist("igNodeList", []),
                                8: B.objlist("igAttrList", [ga])})
