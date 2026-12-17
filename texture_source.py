"""Lossless native image reuse, guarded by current pixels and export settings."""
import base64
import hashlib
import json
import zlib
import numpy as np

KEY = 'mua_native_texture_v1'
FORMATS = {14: 'dxt1', 16: 'dxt5', 7: 'rgba8'}

def capture(g, image, mip_list, swap):
    def level(im):
        if im is None or im.get(11) not in FORMATS:return None
        mem=g.ref(im.get(13,-1))
        if mem is None or not getattr(mem,'data',None):return None
        return dict(w=im.get(2),h=im.get(3),pf=im.get(11),pitch=im.get(19),data=base64.b64encode(mem.data).decode('ascii'))
    base=level(image)
    if base is None:return None
    return dict(levels=[base]+[x for im in g.obj_list(mip_list) if (x:=level(im)) is not None],swap=bool(swap))

def fingerprint(pixels):
    # Images imported as byte buffers survive blend/PNG packing at this precision.
    data=np.rint(np.clip(pixels,0,1)*255).astype('u1')
    return hashlib.sha256(data.tobytes()).hexdigest()

def store(image, native, variant, flip_green):
    if native is None:return
    pixels=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(pixels)
    record=dict(native,variant=variant,flip_green=bool(flip_green),size=list(image.size),
                colorspace=image.colorspace_settings.name,hash=fingerprint(pixels))
    image[KEY]=base64.b64encode(zlib.compress(json.dumps(record,separators=(',',':')).encode('utf-8'),6)).decode('ascii')

def _swap_level(level):
    """Exchange red/blue in the stored pixels without a second DXT compression."""
    raw = bytearray(base64.b64decode(level['data']))
    pf = level['pf']
    if pf == 7:
        pitch = level.get('pitch') or level['w'] * 4
        if pitch < level['w'] * 4:
            pitch = level['w'] * 4
        pixels = np.ndarray((level['h'], level['w'], 4), dtype='u1',
                            buffer=raw, strides=(pitch, 4, 1))
        pixels[..., [0, 2]] = pixels[..., [2, 0]]
    elif pf in (14, 16):
        size = 8 if pf == 14 else 16
        count = ((level['w'] + 3) // 4) * ((level['h'] + 3) // 4)
        blocks = np.frombuffer(raw, dtype='u1', count=count*size).reshape(count, size)
        color = blocks[:, -8:]
        ends = color[:, :4].view('<u2')
        rb = (ends & 0x07e0) | ((ends & 31) << 11) | (ends >> 11)
        if pf == 14:
            # DXT1 endpoint order selects transparent versus opaque mode.
            # Reverse the endpoints and remap selectors when that order flips.
            four = ends[:, 0] > ends[:, 1]
            flip = four != (rb[:, 0] > rb[:, 1])
            rb[flip] = rb[flip, ::-1]
            selectors = color[:, 4:]
            selectors[flip & four] ^= 0x55
            three = flip & ~four
            selectors[three] ^= (~(selectors[three] >> 1)) & 0x55
        ends[:] = rb
    else:
        raise ValueError("Unsupported cached texture format")
    return dict(level, data=base64.b64encode(raw).decode('ascii'))


def pc_storage_swap(swap_color, normal):
    # PC color textures use the opposite R/B order to displayed RGB.
    # The user option operates in display space. Normals are packed data.
    return not normal and not bool(swap_color)


def reuse(image, kind, role, options):
    """Never override Swap color: a cache miss uses the normal encoder instead."""
    if getattr(options,'game','MUA1_PC')!='MUA1_PC' or KEY not in image:return None
    try:
        record=json.loads(zlib.decompress(base64.b64decode(image[KEY])))
        normal=role=='normal'
        if (record['variant']=='normal')!=normal:return None
        if normal and record['flip_green']!=bool(options.flip_green):return None
        if normal and record['swap']:return None
        if list(image.size)!=record['size'] or image.colorspace_settings.name!=record['colorspace']:return None
        if FORMATS[record['levels'][0]['pf']]!=kind:return None
        pixels=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(pixels)
        if fingerprint(pixels)!=record['hash']:return None
        # The cache contains file bytes, while the checkbox acts on Blender
        # pixels. Only reuse the bytes unchanged if they already match.
        if bool(record['swap']) != pc_storage_swap(options.swap_rb, normal):
            return [_swap_level(level) for level in record['levels']]
        return record['levels']
    except (ValueError,KeyError,TypeError,zlib.error,BufferError):return None

def write_level(builder, level, name):
    data=base64.b64decode(level['data']);pf=level['pf'];sub=1 if pf==14 else 2 if pf==16 else 4
    return builder.obj('igImage',{2:level['w'],3:level['h'],7:sub,8:sub,9:sub,10:sub,11:pf,
        12:len(data),13:builder.mem('igImage',13,data),14:None,19:level['pitch'],22:name})
