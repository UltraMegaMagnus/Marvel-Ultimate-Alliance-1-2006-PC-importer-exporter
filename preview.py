"""Opt-in MUA1 look-development preview. Never read by the IGB exporter."""
import json
import uuid
import bpy
from mathutils import Vector
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty

TAG = "_mua_preview_0732"
GROUP = "MUA1 captured lighting 0.7.32"
AOV = "MUA1 Bloom Source"
PREFIX = "MUA Preview "
# Team-stage frame 1000, call 4269826. Position registers are component-packed.
# Rotate stage-facing +Y to Blender model-facing +X for this studio preset.
LIGHTS = [
    ((29.5, .5, 84.5), (.996,.996,1.52),11250.0),
    ((18.5,-.5,22.5), (.996,.996,1.52),5000500000.0),
    ((-31.5,-86.5,71.5),(1.798,1.296,1.02),2812.5),
    ((-36.5,90.5,71.5),(1.898,1.396,1.12),3200.0),
]
WEIGHTS = (.09947645,.1842763,.135691,.07821324,.03528797,.01246086,.006,.003)
OFFSETS = (0,1.476701,3.44581,5.415332,7.385487,9.356479,11.32848,13.30166)

class Builder:
    def __init__(self, tree, compositor=False, token=None):
        self.t=tree;self.comp=compositor;self.token=token;self.count=0
    def node(self, kind, label=""):
        n=self.t.nodes.new(kind)
        if label:n.label=label
        if self.token:n[TAG]=self.token
        n.location=((self.count%8)*190,-(self.count//8)*150)
        self.count+=1
        return n
    def put(self, value, socket):
        if isinstance(value,bpy.types.NodeSocket):self.t.links.new(value,socket)
        else:
            if socket.type in ('RGBA','VECTOR') and isinstance(value,(int,float)):
                value=(value,)* (4 if socket.type=='RGBA' else 3)
            socket.default_value=value
    def math(self, op, a, b=0, clamp=False):
        n=self.node("CompositorNodeMath" if self.comp else "ShaderNodeMath");n.operation=op;n.use_clamp=clamp
        self.put(a,n.inputs[0]);self.put(b,n.inputs[1]);return n.outputs[0]
    def vec(self,op,a,b=(0,0,0)):
        n=self.node("ShaderNodeVectorMath");n.operation=op
        self.put(a,n.inputs[0])
        if op=='SCALE':self.put(b,n.inputs['Scale'])
        elif len(n.inputs)>1:self.put(b,n.inputs[1])
        return n.outputs['Value' if op in ('DOT_PRODUCT','LENGTH','DISTANCE') else 'Vector']
    def mix(self,op,a,b,fac=1,clamp=False):
        n=self.node("CompositorNodeMixRGB" if self.comp else "ShaderNodeMixRGB");n.blend_type=op;n.use_clamp=clamp
        self.put(fac,n.inputs[0]);self.put(a,n.inputs[1]);self.put(b,n.inputs[2])
        return n.outputs[0]
    def split(self,c):
        n=self.node("CompositorNodeSepRGBA" if self.comp else "ShaderNodeSeparateXYZ");self.put(c,n.inputs[0])
        return list(n.outputs)[:3]
    def combine(self,channels):
        n=self.node("CompositorNodeCombRGBA" if self.comp else "ShaderNodeCombineXYZ")
        for i,s in enumerate(channels):self.put(s,n.inputs[i])
        if self.comp:n.inputs[3].default_value=1
        return n.outputs[0]
    def gamma(self,c,encode):
        out=[]
        for x in self.split(c):
            x=self.math("MAXIMUM",x,0)
            if encode:
                low=self.math("MULTIPLY",x,12.92)
                high=self.math("SUBTRACT",self.math("MULTIPLY",self.math("POWER",x,1/2.4),1.055),.055)
                select=self.math("GREATER_THAN",x,.0031308)
            else:
                low=self.math("DIVIDE",x,12.92)
                high=self.math("POWER",self.math("DIVIDE",self.math("ADD",x,.055),1.055),2.4)
                select=self.math("GREATER_THAN",x,.04045)
            out.append(self.math("ADD",low,self.math("MULTIPLY",select,self.math("SUBTRACT",high,low))))
        return self.combine(out)
    def luma(self,c):
        r,g,b=self.split(c)
        return self.math("ADD",self.math("ADD",self.math("MULTIPLY",r,.3),self.math("MULTIPLY",g,.59)),self.math("MULTIPLY",b,.11))

def shader_group():
    label = GROUP
    tree=bpy.data.node_groups.get(label)
    if tree:return tree
    tree=bpy.data.node_groups.new(label,"ShaderNodeTree");tree[TAG]=True
    inputs=[("Diffuse","NodeSocketColor"),("Tint","NodeSocketColor"),("Specular","NodeSocketColor"),
            ("Glow","NodeSocketColor"),("Emission","NodeSocketColor"),("Reflection","NodeSocketColor"),
            ("Normal","NodeSocketVector"),("View","NodeSocketVector"),("Position","NodeSocketVector"),
            ("Occlusion","NodeSocketFloat"),("Light strength","NodeSocketFloat")]
    for name,kind in inputs:tree.interface.new_socket(name=name,in_out='INPUT',socket_type=kind)
    for name in ("Color","Bloom"):tree.interface.new_socket(name=name,in_out='OUTPUT',socket_type="NodeSocketColor")
    B=Builder(tree);inp=B.node("NodeGroupInput");out=B.node("NodeGroupOutput")
    I=inp.outputs
    N=B.vec("NORMALIZE",I["Normal"]);V=B.vec("NORMALIZE",I["View"])
    R=B.vec("SUBTRACT",B.vec("SCALE",N,B.math("MULTIPLY",B.vec("DOT_PRODUCT",N,V),2)),V)
    diffuse=(0,0,0,1);specular=(0,0,0,1)
    for pos,col,radius2 in LIGHTS:
        delta=B.vec("SUBTRACT",pos,I["Position"])
        length2=B.math("MAXIMUM",B.vec("DOT_PRODUCT",delta,delta),.0001)
        L=B.vec("NORMALIZE",delta)
        att=B.math("SUBTRACT",B.math("DIVIDE",radius2,length2),.1,clamp=True)
        lambert=B.math("MULTIPLY",att,B.math("MAXIMUM",B.vec("DOT_PRODUCT",N,L),0))
        phong=B.math("MULTIPLY",att,B.math("POWER",B.math("MAXIMUM",B.vec("DOT_PRODUCT",R,L),0),16))
        color=(*col,1)
        diffuse=B.mix("ADD",diffuse,B.mix("MULTIPLY",color,lambert))
        specular=B.mix("ADD",specular,B.mix("MULTIPLY",color,phong))
    diffuse=B.mix("MULTIPLY",diffuse,I["Light strength"])
    specular=B.mix("MULTIPLY",specular,I["Light strength"])
    diffuse=B.mix("MULTIPLY",diffuse,I["Occlusion"])
    E=B.mix("ADD",I["Glow"],I["Emission"],clamp=True)
    light=B.mix("MULTIPLY",B.mix("ADD",diffuse,E),I["Tint"],clamp=True)
    desat=B.math("MULTIPLY",B.luma(light),.6)
    albedo=B.mix("MIX",I["Diffuse"],B.luma(I["Diffuse"]),desat)
    # Captured fringe direction transformed into the preview's facing basis.
    fringe=B.math("POWER",B.math("MAXIMUM",B.vec("DOT_PRODUCT",N,(-.04706996,-.03431375,.9983021)),0),10)
    spec=B.mix("ADD",B.mix("MULTIPLY",specular,I["Specular"]),fringe)
    scene=B.mix("ADD",B.mix("ADD",B.mix("MULTIPLY",light,albedo),B.mix("MULTIPLY",spec,1,clamp=True)),I["Reflection"],clamp=True)
    mask=B.math("MULTIPLY",B.luma(B.mix("ADD",B.mix("MULTIPLY",E,I["Tint"]),spec)),2,clamp=True)
    B.put(B.gamma(scene,False),out.inputs["Color"])
    B.put(B.mix("MULTIPLY",scene,mask),out.inputs["Bloom"])
    return tree

def _wire(tree,src,dst):
    for l in list(dst.links):tree.links.remove(l)
    if src is not None:tree.links.new(src,dst)

def _preview_scene(mat):
    owner=mat.get(TAG)
    if not owner:return None
    return next((s for s in bpy.data.scenes if s.get(TAG)==owner and s.mua_preview.enabled),None)

def sync_material(mat):
    """Called after normal node synchronization. Export properties stay untouched."""
    scene=_preview_scene(mat)
    if scene is None:return
    p=mat.mua;nt=mat.node_tree
    if not p.active or not p.lighting or p.blend_type=="2":
        for n in list(nt.nodes):
            if n.get(TAG):nt.nodes.remove(n)
        return
    nodes=nt.nodes;out=next((n for n in nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output),None)
    base=nodes.get("DiffuseColor")
    if out is None or base is None:return
    def node(kind,name):
        n=nodes.get(PREFIX+name)
        if n is None:n=nodes.new(kind);n.name=PREFIX+name;n[TAG]=True
        return n
    group=node("ShaderNodeGroup","Lighting");group.node_tree=shader_group()
    group.location=(500,-500)
    B=Builder(nt)
    def color(name,source,default,encode):
        # Dedicated conversion group avoids changing image colour spaces or data.
        label=GROUP+" sRGB" if encode else None
        if encode:
            n=node("ShaderNodeGroup",name)
            tree=bpy.data.node_groups.get(label)
            if tree is None:
                tree=bpy.data.node_groups.new(label,"ShaderNodeTree");tree[TAG]=True
                tree.interface.new_socket(name="Color",in_out="INPUT",socket_type="NodeSocketColor")
                tree.interface.new_socket(name="Color",in_out="OUTPUT",socket_type="NodeSocketColor")
                b=Builder(tree);i=b.node("NodeGroupInput");o=b.node("NodeGroupOutput");b.put(b.gamma(i.outputs[0],True),o.inputs[0])
            n.node_tree=tree
            _wire(nt,source,n.inputs[0]);n.inputs[0].default_value=default
            return n.outputs[0]
        if source is not None:return source
        rgb=node("ShaderNodeRGB",name+" Value");rgb.outputs[0].default_value=default
        return rgb.outputs[0]
    def tex(slot,node_name,default):
        im=getattr(p,slot);n=nodes.get(node_name)
        src=n.outputs["Color"] if n and im else None
        encode=bool(im and im.colorspace_settings.name not in ("Non-Color","Raw"))
        return color(slot,src,default,encode)
    for name,src in (("Diffuse",tex("diffuse_tex","DiffuseTexture",(1,1,1,1))),
                     ("Glow",tex("emissive_tex","EmissiveTexture",(0,0,0,1))),
                     ("Specular",tex("specular_tex","SpecularTexture",(0,0,0,1)))):
        _wire(nt,src,group.inputs[name])
    tint=base.inputs[2]
    _wire(nt,tint.links[0].from_socket if tint.is_linked else None,group.inputs["Tint"])
    group.inputs["Tint"].default_value=tint.default_value
    ec=nodes.get("Emission sum")
    source=ec.inputs[2].links[0].from_socket if ec and ec.inputs[2].is_linked else None
    _wire(nt,source,group.inputs["Emission"])
    reflection=nodes.get("Reflectance")
    _wire(nt,reflection.outputs[0] if reflection else None,group.inputs["Reflection"])
    group.inputs["Reflection"].default_value=(0,0,0,1)
    geo=node("ShaderNodeNewGeometry","Geometry")
    normal=nodes.get("MUA Normal")
    normal_src=normal.outputs["Normal"] if normal and p.normal_tex else geo.outputs["Normal"]
    _wire(nt,normal_src,group.inputs["Normal"])
    # Blender Incoming points from the surface towards the viewer.
    _wire(nt,geo.outputs["Incoming"],group.inputs["View"])
    coords=node("ShaderNodeTexCoord","Coordinates");coords.object=scene.mua_preview.anchor
    _wire(nt,coords.outputs["Object"],group.inputs["Position"])
    ao=node("ShaderNodeAmbientOcclusion","Contact shadows");ao.samples=16
    ao.inputs["Distance"].default_value=max(scene.mua_preview.anchor.scale.x*6,.001)
    _wire(nt,normal_src,ao.inputs["Normal"])
    _wire(nt,ao.outputs["AO"] if scene.mua_preview.contact_shadows else None,group.inputs["Occlusion"])
    group.inputs["Occlusion"].default_value=1
    group.inputs["Light strength"].default_value=scene.mua_preview.light_strength
    emission=node("ShaderNodeEmission","Surface");emission.inputs["Strength"].default_value=1
    _wire(nt,group.outputs["Color"],emission.inputs["Color"])
    bsdf=next((n for n in nodes if n.type=="BSDF_PRINCIPLED"),None)
    alpha=bsdf.inputs["Alpha"] if bsdf else None
    surface=emission.outputs[0]
    if alpha and (alpha.is_linked or alpha.default_value<.999):
        transparent=node("ShaderNodeBsdfTransparent","Transparent")
        mix=node("ShaderNodeMixShader","Alpha")
        _wire(nt,alpha.links[0].from_socket if alpha.is_linked else None,mix.inputs[0])
        mix.inputs[0].default_value=alpha.default_value
        _wire(nt,transparent.outputs[0],mix.inputs[1]);_wire(nt,surface,mix.inputs[2]);surface=mix.outputs[0]
    _wire(nt,surface,out.inputs["Surface"])
    aov=node("ShaderNodeOutputAOV","Bloom output");aov.aov_name=AOV
    _wire(nt,group.outputs["Bloom"],aov.inputs["Color"])

def _blur(B,source,axis):
    # Captured separable 15-tap kernel, including bilinear fractional offsets.
    accum=B.mix("MULTIPLY",source,WEIGHTS[0])
    for offset,weight in zip(OFFSETS[1:],WEIGHTS[1:]):
        for sign in (-1,1):
            t=B.node("CompositorNodeTranslate")
            t.use_relative=False
            B.put(source,t.inputs[0]);t.inputs["X" if axis==0 else "Y"].default_value=offset*sign
            accum=B.mix("ADD",accum,B.mix("MULTIPLY",t.outputs[0],weight))
    return accum

def refresh_passes(scene):
    # A fresh imported material may compile after the viewport render engine has
    # cached its pass list. Refresh both passes and dependency tags before use.
    for layer in scene.view_layers:layer.update_render_passes()
    for mat in materials(scene):
        if mat.node_tree:mat.node_tree.update_tag()
    if scene.node_tree:scene.node_tree.update_tag()
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":area.tag_redraw()


def defer_refresh(scene):
    token=scene.get(TAG);name=scene.name
    def finish():
        current=bpy.data.scenes.get(name)
        if current and current.get(TAG)==token and getattr(current,"mua_preview",None) and current.mua_preview.enabled:
            refresh_passes(current)
        return None
    if not bpy.app.background:bpy.app.timers.register(finish,first_interval=0.1)


def compositor(scene):
    token=scene[TAG]
    scene.use_nodes=True;nt=scene.node_tree;B=Builder(nt,True,token)
    comp=next((n for n in nt.nodes if n.type=="COMPOSITE"),None)
    if comp is None:comp=B.node("CompositorNodeComposite")
    old=[(l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier) for l in nt.links if l.to_node==comp and l.to_socket==comp.inputs["Image"]]
    scene.mua_preview.previous_links=json.dumps(old)
    rl=B.node("CompositorNodeRLayers","MUA preview render");rl.layer=bpy.context.view_layer.name
    bpy.context.view_layer.update()
    if AOV not in rl.outputs:raise RuntimeError("Blender did not expose the MUA bloom pass")
    source=rl.outputs["Image"]
    down=B.node("CompositorNodeScale","Quarter resolution bloom");down.space="RELATIVE"
    B.put(rl.outputs[AOV],down.inputs[0]);down.inputs["X"].default_value=.25;down.inputs["Y"].default_value=.25
    blurred=_blur(B,_blur(B,down.outputs[0],0),1)
    up=B.node("CompositorNodeScale");up.space="RELATIVE";B.put(blurred,up.inputs[0]);up.inputs["X"].default_value=4;up.inputs["Y"].default_value=4
    rgb=B.gamma(source,True)
    ch=B.split(rgb)
    maximum=B.math("MAXIMUM",B.math("MAXIMUM",ch[0],ch[1]),ch[2])
    room=B.math("MAXIMUM",B.math("SUBTRACT",1,maximum),0)
    strength=B.node("CompositorNodeValue","Bloom strength");strength.name=PREFIX+"Bloom strength";strength.outputs[0].default_value=scene.mua_preview.bloom_strength if scene.mua_preview.bloom else 0
    bloom=B.mix("MULTIPLY",up.outputs[0],B.math("MULTIPLY",room,B.math("MULTIPLY",1.5,strength.outputs[0])))
    result=B.gamma(B.mix("ADD",rgb,bloom),False)
    alpha=B.node("CompositorNodeSetAlpha");B.put(result,alpha.inputs["Image"]);B.put(rl.outputs["Alpha"],alpha.inputs["Alpha"])
    _wire(nt,alpha.outputs[0],comp.inputs["Image"])

def materials(scene):
    return {m for o in scene.objects if o.type=="MESH" for m in o.data.materials if m and m.mua.active}

def update(self,context):
    scene=self.id_data
    if not self.enabled:return
    for m in materials(scene):
        if m.get(TAG)==scene.get(TAG):
            from .blender_io import sync_material as sync
            sync(m)
    if scene.node_tree:
        n=scene.node_tree.nodes.get(PREFIX+"Bloom strength")
        if n:n.outputs[0].default_value=self.bloom_strength if self.bloom else 0

def fitted_objects(context):
    """Fit an entire rig/parent assembly even when just one part is selected."""
    visible=[o for o in context.scene.objects if o.type=="MESH" and o.visible_get()]
    selected=[o for o in context.selected_objects if o.type in {"MESH","ARMATURE","EMPTY"}]
    def root(ob):
        arm=ob.find_armature() if ob.type=="MESH" else None
        ob=arm or ob
        while ob.parent is not None:ob=ob.parent
        return ob
    roots={root(o) for o in selected}
    fitted=[o for o in visible if root(o) in roots]
    return fitted or visible


def enable(context):
    scene=context.scene;p=scene.mua_preview
    if p.enabled:return
    mats=materials(scene)
    if not mats:raise ValueError("Import or create an Alchemy material first")
    if any(m.get(TAG) for m in mats):raise ValueError("Restore the MUA preview in the other scene first (materials are shared)")
    obs=fitted_objects(context)
    depsgraph=context.evaluated_depsgraph_get()
    evaluated=[o.evaluated_get(depsgraph) for o in obs]
    points=[o.matrix_world@Vector(v) for o in evaluated for v in o.bound_box]
    if not points:raise ValueError("No visible mesh to fit the preview around")
    lo=Vector(tuple(min(v[i] for v in points) for i in range(3)));hi=Vector(tuple(max(v[i] for v in points) for i in range(3)))
    p.previous_settings=json.dumps({"engine":scene.render.engine,"use_nodes":scene.use_nodes,"view":scene.view_settings.view_transform,"look":scene.view_settings.look,"exposure":scene.view_settings.exposure,"gamma":scene.view_settings.gamma,"compositor_nodes":[n.name for n in scene.node_tree.nodes] if scene.node_tree else []})
    p.previous_world=scene.world
    token=uuid.uuid4().hex;scene[TAG]=token
    # Claim ownership before setup so any exception can be fully rolled back.
    p.enabled=True
    try:
        anchor=bpy.data.objects.new(PREFIX+"Anchor",None);anchor[TAG]=token;scene.collection.objects.link(anchor)
        anchor.location=((lo.x+hi.x)/2,(lo.y+hi.y)/2,lo.z)
        size=max((hi.z-lo.z)/80,.00001);anchor.scale=(size,)*3;anchor.hide_render=True;anchor.hide_set(True);p.anchor=anchor
        scene.render.engine="BLENDER_EEVEE_NEXT"
        scene.view_settings.view_transform="Standard";scene.view_settings.look="None";scene.view_settings.exposure=0;scene.view_settings.gamma=1
        world=bpy.data.worlds.new(PREFIX+"World");world[TAG]=token;world.use_nodes=True
        world.node_tree.nodes.get("Background").inputs[0].default_value=(.025,.025,.025,1);world.node_tree.nodes.get("Background").inputs[1].default_value=1
        scene.world=world
        added=[]
        for layer in scene.view_layers:
            if AOV in layer.aovs:raise ValueError("A render pass named '"+AOV+"' already exists")
            aov=layer.aovs.add();aov.name=AOV;aov.type="COLOR";added.append(layer.name)
            p.added_aovs=json.dumps(added)
        for mat in mats:mat[TAG]=token
        from .blender_io import sync_material as sync
        for mat in mats:sync(mat)
        refresh_passes(scene)
        compositor(scene)
        views=[]
        if context.screen:
            for area in context.screen.areas:
                if area.type=="VIEW_3D":
                    sh=area.spaces.active.shading
                    views.append({"screen":context.screen.name,"area":list(context.screen.areas).index(area),"type":sh.type,"compositor":sh.use_compositor,"world":sh.use_scene_world_render,"lights":sh.use_scene_lights_render})
                    sh.type="RENDERED";sh.use_compositor="ALWAYS";sh.use_scene_world_render=True;sh.use_scene_lights_render=True
        p.previous_views=json.dumps(views)
        refresh_passes(scene)
        context.view_layer.update()
        defer_refresh(scene)
    except Exception:
        disable(scene)
        raise

def disable(scene):
    p=scene.mua_preview;token=scene.get(TAG)
    if not token:return
    p.enabled=False
    from .blender_io import sync_material as sync
    for mat in bpy.data.materials:
        if mat.get(TAG)!=token:continue
        del mat[TAG]
        if mat.node_tree:
            for n in list(mat.node_tree.nodes):
                if n.get(TAG):mat.node_tree.nodes.remove(n)
            sync(mat)
    if scene.node_tree:
        nt=scene.node_tree
        for n in list(nt.nodes):
            if n.get(TAG)==token:nt.nodes.remove(n)
        for fn,fs,tn,ts in json.loads(p.previous_links or "[]"):
            a,b=nt.nodes.get(fn),nt.nodes.get(tn)
            if a and b:
                src=next((s for s in a.outputs if s.identifier==fs),None);dst=next((s for s in b.inputs if s.identifier==ts),None)
                if src and dst:_wire(nt,src,dst)
    for name in json.loads(p.added_aovs or "[]"):
        layer=scene.view_layers.get(name)
        if layer and AOV in layer.aovs:layer.aovs.remove(layer.aovs[AOV])
    p.added_aovs=""
    old=json.loads(p.previous_settings or "{}")
    if old:
        scene.render.engine=old["engine"]
        scene.view_settings.view_transform=old["view"];scene.view_settings.look=old["look"]
        scene.view_settings.exposure=old["exposure"];scene.view_settings.gamma=old["gamma"]
        scene.use_nodes=old["use_nodes"]
        if scene.node_tree and not old.get("compositor_nodes",[]):
            for n in list(scene.node_tree.nodes):scene.node_tree.nodes.remove(n)
    scene.world=p.previous_world;p.previous_world=None
    for item in json.loads(p.previous_views or "[]"):
        screen=bpy.data.screens.get(item["screen"])
        if screen and item["area"]<len(screen.areas):
            area=screen.areas[item["area"]]
            if area.type=="VIEW_3D":
                sh=area.spaces.active.shading;sh.type=item["type"];sh.use_compositor=item["compositor"];sh.use_scene_world_render=item["world"];sh.use_scene_lights_render=item["lights"]
    for ob in list(bpy.data.objects):
        if ob.get(TAG)==token:bpy.data.objects.remove(ob,do_unlink=True)
    for world in list(bpy.data.worlds):
        if world.get(TAG)==token and world.users==0:bpy.data.worlds.remove(world)
    p.anchor=None;p.previous_links="";p.previous_views="";del scene[TAG]

class MUAPreviewSettings(bpy.types.PropertyGroup):
    enabled:BoolProperty(default=False,options={"HIDDEN"})
    bloom:BoolProperty(name="Fullscreen effects",default=True,update=update,description="Preview only: emissive/specular mask and captured blur, not a brightness threshold")
    bloom_strength:FloatProperty(name="Bloom strength",default=1,min=0,max=3,update=update,description="1 uses the captured bloom blend strength; not exported")
    light_strength:FloatProperty(name="Light strength",default=1,min=0,max=3,update=update,description="Adjust the light intensity in the preview only")
    contact_shadows:BoolProperty(name="Object contact shadows",default=True,update=update,description="Preview only: contact shading in creases and where objects meet; does not affect export")
    anchor:PointerProperty(type=bpy.types.Object)
    previous_world:PointerProperty(type=bpy.types.World)
    previous_settings:StringProperty()
    previous_links:StringProperty()
    previous_views:StringProperty()
    added_aovs:StringProperty()

class MUA_OT_preview(bpy.types.Operator):
    bl_idname="mua.preview";bl_label="MUA1 PC preview";bl_options={"REGISTER","UNDO"}
    @classmethod
    def description(cls, context, properties):
        return "Restore previous preview" if properties.restore else "Simulate MUA PC Advanced Lightning"

    restore:BoolProperty(default=False,options={"HIDDEN","SKIP_SAVE"})
    def execute(self,context):
        try:
            if self.restore:disable(context.scene)
            else:enable(context)
        except Exception as exc:
            self.report({"ERROR"},str(exc));return {"CANCELLED"}
        return {"FINISHED"}

class MUA_PT_preview(bpy.types.Panel):
    bl_label="MUA1 PC Preview";bl_idname="MUA_PT_preview";bl_space_type="VIEW_3D";bl_region_type="UI";bl_category="Alchemy"
    @classmethod
    def poll(cls, context):
        return context.scene.mua_tab == "MATERIALS"

    def draw(self,context):
        lay=self.layout;p=context.scene.mua_preview
        if not p.enabled:
            lay.operator("mua.preview",text="Enable MUA preview",icon="SHADING_RENDERED").restore=False
            lay.label(text="Preview only; export unchanged",icon="INFO")
        else:
            lay.prop(p,"bloom")
            sub=lay.column();sub.enabled=p.bloom;sub.prop(p,"bloom_strength")
            lay.prop(p,"light_strength");lay.prop(p,"contact_shadows")
            lay.operator("mua.preview",text="Restore previous preview",icon="LOOP_BACK").restore=True

CLASSES=(MUAPreviewSettings,MUA_OT_preview,MUA_PT_preview)

def unregister():
    # Keep stored preview data through module reloads; explicit Restore handles scene changes.
    if hasattr(bpy.types.Scene,"mua_preview"):del bpy.types.Scene.mua_preview
    for c in reversed(CLASSES):
        base=bpy.types.PropertyGroup if issubclass(c,bpy.types.PropertyGroup) else bpy.types.Panel if issubclass(c,bpy.types.Panel) else bpy.types.Operator
        ident=c.__name__ if base!=bpy.types.Operator else "MUA_OT_preview"
        old=base.bl_rna_get_subclass_py(ident,None)
        if old is not None and old.__module__==__name__:bpy.utils.unregister_class(old)

def register():
    unregister()
    for c in CLASSES:bpy.utils.register_class(c)
    bpy.types.Scene.mua_preview=PointerProperty(type=MUAPreviewSettings)
