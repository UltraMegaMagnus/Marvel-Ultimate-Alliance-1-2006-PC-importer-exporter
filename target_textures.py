"""DXT3 and native Wii tiled images. Color swapping remains caller-controlled."""
import numpy as np
from . import dxt


def _area_axis(image, axis, length):
    data = np.moveaxis(image, axis, 0)
    size = len(data)
    if size == length:
        return image
    if size % length == 0:
        reduced = data.reshape(length, size // length, *data.shape[1:]).mean(axis=1)
    else:
        edges = np.linspace(0, size, length + 1)
        reduced = np.empty((length, *data.shape[1:]), dtype=np.float32)
        for i, (start, end) in enumerate(zip(edges, edges[1:])):
            ids = np.arange(int(start), int(np.ceil(end)))
            weights = np.minimum(end, ids + 1) - np.maximum(start, ids)
            reduced[i] = np.einsum("i,ijk->jk", weights / (end - start), data[ids])
    return np.moveaxis(reduced, 0, axis)


def console_texture(tex, limit):
    """Resize an export copy before encoding its base and mip levels."""
    from copy import copy
    h, w = tex.rgba.shape[:2]
    longest = max(h, w)
    if not limit or longest <= limit:
        return tex
    dims = [max(1, round(limit * side / longest)) for side in (h, w)]
    image = tex.rgba
    normal = getattr(tex, "no_swap", False) and tex.kind == "dxt5"
    if normal:
        xy = image[..., [3, 1]] * 2 - 1
        image = np.dstack((xy, np.sqrt(np.maximum(0, 1 - (xy * xy).sum(axis=2)))))
    for axis in ((1, 0) if w >= h else (0, 1)):
        image = _area_axis(image, axis, dims[axis])
    if normal:
        image /= np.maximum(np.linalg.norm(image, axis=2, keepdims=True), 1e-10)
        packed = np.zeros((*dims, 4), dtype=np.float32)
        packed[..., [3, 1]] = image[..., :2] * 0.5 + 0.5
        image = packed
    result = copy(tex)
    # Reuse a matching native mip when present, never the oversized base level.
    levels = getattr(tex, "native_levels", None)
    if levels:
        result.native_levels = next((levels[i:] for i, level in enumerate(levels)
                                     if (level["h"], level["w"]) == tuple(dims)), None)
    result.rgba = np.ascontiguousarray(image)
    return result


def encode_dxt3(rgba):
    blocks = dxt._blocks(rgba)
    alpha = np.rint(np.clip(blocks[:, :, 3], 0, 1)*15).astype(np.uint8)
    packed = alpha[:, ::2] | (alpha[:, 1::2] << 4)
    return np.concatenate((packed, dxt._encode_color(blocks[:, :, :3])), axis=1).tobytes()


def _pad(rgba, size):
    h, w = rgba.shape[:2]
    return np.pad(rgba, ((0, (-h) % size), (0, (-w) % size), (0, 0)), mode="edge")


def encode_wii(rgba, format):
    if format == 34:
        image = _pad(rgba, 8)
        h, w = image.shape[:2]
        blocks = dxt._blocks(image)
        data = dxt._encode_color(blocks[:, :, :3])
        # DXT1's transparent mode uses two endpoints and three opaque colors.
        transparent = blocks[:, :, 3] < 0.5
        selected = transparent.any(axis=1)
        if selected.any():
            rgb = blocks[selected, :, :3]
            c0 = data[selected, 0].astype(np.uint16) | (data[selected, 1].astype(np.uint16) << 8)
            c1 = data[selected, 2].astype(np.uint16) | (data[selected, 3].astype(np.uint16) << 8)
            low, high = np.minimum(c0, c1), np.maximum(c0, c1)
            a, b = dxt._from565(low), dxt._from565(high)
            palette = np.stack([a, b, (a+b)/2], axis=1)
            indices = ((rgb[:, :, None]-palette[:, None])**2).sum(axis=3).argmin(axis=2)
            indices[transparent[selected]] = 3
            bits = (indices.astype(np.uint32) << (2*np.arange(16, dtype=np.uint32))).sum(axis=1).astype(np.uint32)
            data[selected, 0], data[selected, 1] = low & 255, low >> 8
            data[selected, 2], data[selected, 3] = high & 255, high >> 8
            for i in range(4):
                data[selected, 4+i] = (bits >> (8*i)) & 255
        return data.reshape(h//4, w//4, 8).reshape(h//8, 2, w//8, 2, 8).transpose(0,2,1,3,4).tobytes()
    image = np.rint(np.clip(_pad(rgba, 4), 0, 1)*255).astype(np.uint8)
    h, w = image.shape[:2]
    tiles = image.reshape(h//4,4,w//4,4,4).transpose(0,2,1,3,4).reshape(-1,16,4)
    if format == 21:
        # GX RGB5A3, big-endian 4x4 tiles. Opaque pixels have 5 bits per color.
        rgba16 = tiles.astype(np.uint16)
        r, g, b, a = rgba16.transpose(2, 0, 1)
        def quant(channel, maximum):
            return (channel * maximum + 127) // 255
        rgb5 = 0x8000 | (quant(r, 31) << 10) | (quant(g, 31) << 5) | quant(b, 31)
        a3rgb4 = (quant(a, 7) << 12) | (quant(r, 15) << 8) | (quant(g, 15) << 4) | quant(b, 15)
        return np.where(a >= 254, rgb5, a3rgb4).astype(">u2").tobytes()
    # GX RGBA8 stores the AR plane followed by the GB plane in each tile.
    return np.concatenate((tiles[:, :, [3,0]].reshape(-1,32),
                           tiles[:, :, [1,2]].reshape(-1,32)),axis=1).tobytes()


def decode_wii(pfmt, data, w, h):
    if pfmt == 35:
        tiles = np.frombuffer(data, np.uint8).reshape(-1,64)
        pixels = np.empty((len(tiles),16,4), np.uint8)
        pixels[:, :, [3,0]] = tiles[:, :32].reshape(-1,16,2)
        pixels[:, :, [1,2]] = tiles[:, 32:].reshape(-1,16,2)
        image = pixels.reshape((h+3)//4,(w+3)//4,4,4,4).transpose(0,2,1,3,4).reshape((h+3)//4*4,(w+3)//4*4,4)
        return image[:h,:w].astype(np.float32)/255
    values = np.frombuffer(data, ">u2").reshape((h+3)//4,(w+3)//4,4,4).transpose(0,2,1,3).reshape((h+3)//4*4,(w+3)//4*4)[:h,:w]
    if pfmt == 22:
        out = np.dstack(((values>>11)/31, ((values>>5)&63)/63, (values&31)/31, np.ones((h,w))))
    else:
        opaque = (values & 0x8000) != 0
        out = np.dstack((np.where(opaque,(values>>10)&31,(values>>8)&15)/np.where(opaque,31,15),
                         np.where(opaque,(values>>5)&31,(values>>4)&15)/np.where(opaque,31,15),
                         np.where(opaque,values&31,values&15)/np.where(opaque,31,15),
                         np.where(opaque,1,((values>>12)&7)/7)))
    return out.astype(np.float32)


def image_level(B, tex, rgba, name):
    h, w = rgba.shape[:2]
    swap = bool(getattr(B, "swap_rb", False)) and not tex.no_swap
    pixels = rgba[..., [2,1,0,3]] if swap else rgba
    if B.game == "MUA2_WII":
        alpha = tex.rgba[...,3]
        smooth_alpha = np.any((alpha > 1/255) & (alpha < 254/255)) or (getattr(B, "generate_mipmaps", False) and np.any(alpha < 0.5))
        pf = 35 if smooth_alpha else 34
        if smooth_alpha and getattr(B, "texture_limit", 0):
            pf = 21
        data = encode_wii(pixels, pf)
        bits, pitch, image_order = ((8, w*4, 101) if pf == 35 else (1, max(1,w//4)*8, 100))
        if pf == 21:
            bits, pitch, image_order = 4, w*2, 101
        elif pf == 34 and getattr(B, "texture_limit", 0):
            pitch = max(1, (w+3)//4)*8
    else:
        pf, bits, pitch, image_order = 15, 2, max(1,(w+3)//4)*16, 100
        data = encode_dxt3(pixels)
    return B.obj("igImage", {2:w, 3:h, 4:4, 5:1, 6:image_order, 7:bits, 8:bits, 9:bits,
                            10:bits, 11:pf, 12:len(data), 13:B.mem("igImage",13,data),
                            14:None, 15:1, 16:0, 17:None, 18:0, 19:pitch, 20:int(pf in (15,34)),
                            21:0, 22:name})
