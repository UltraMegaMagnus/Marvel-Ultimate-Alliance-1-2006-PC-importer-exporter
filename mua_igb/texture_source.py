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

def reuse(image, kind, role, options):
    """Never override Swap color: a cache miss uses the normal encoder instead."""
    if getattr(options,'game','MUA1_PC')!='MUA1_PC' or KEY not in image:return None
    try:
        record=json.loads(zlib.decompress(base64.b64decode(image[KEY])))
        normal=role=='normal'
        if (record['variant']=='normal')!=normal:return None
        if normal and record['flip_green']!=bool(options.flip_green):return None
        if record['swap']!=(bool(options.swap_rb) and not normal):return None
        if list(image.size)!=record['size'] or image.colorspace_settings.name!=record['colorspace']:return None
        if FORMATS[record['levels'][0]['pf']]!=kind:return None
        pixels=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(pixels)
        if fingerprint(pixels)!=record['hash']:return None
        return record['levels']
    except (ValueError,KeyError,TypeError,zlib.error):return None

def write_level(builder, level, name):
    data=base64.b64decode(level['data']);pf=level['pf'];sub=1 if pf==14 else 2 if pf==16 else 4
    return builder.obj('igImage',{2:level['w'],3:level['h'],7:sub,8:sub,9:sub,10:sub,11:pf,
        12:len(data),13:builder.mem('igImage',13,data),14:None,19:level['pitch'],22:name})
