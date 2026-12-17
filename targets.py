"""Target-specific class tables and material lowering for Raven IGB exports."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace

from .igb import Obj, MetaObject, MetaField
from .igb_write import NewMem, pack_meta, meta_tuples, write_igb
from .template import Builder, Template, RefMem, _default

DEFAULT = "MUA1_PC"
TARGETS = ("XML1_XBOX", "XML2_PC", "MUA2_WII")


def make_builder(game=DEFAULT):
    return Builder() if game == DEFAULT else TargetBuilder(game)


def material_for_target(builder, source):
    # These changes affect the export representation only.
    mat = copy.copy(source)
    stage_image = source.normal_tex
    mat.normal_tex = (stage_image if stage_image is not None and not stage_image.no_swap
                      and (1, "function") in getattr(source, "stage_attrs", {}) else None)
    mat.specular_tex = mat.emissive_tex = mat.reflection_mask = None
    mat.shader_parameters_enabled = False
    mat.global_color = None
    available = builder.native["schemas"]
    mat.stage_attrs = {key: value for key, value in getattr(source, "stage_attrs", {}).items()
                       if ("igTextureCoordSourceAttr" if key[1] == "coord" else "igTextureFunctionAttr") in available}
    if "igMaterialModeAttr" not in available:
        mat.material_mode = None
    if "igDepthWriteStateAttr" not in available:
        mat.depth_write = None
    return mat


class TargetBuilder(Builder):
    def __init__(self, game):
        if game not in TARGETS:
            raise ValueError("Unknown export game: " + str(game))
        self.game = game
        self.environment_strength = {}
        self.native = json.loads((Path(__file__).parent / "data" / ("target_" + game + ".json")).read_text())
        template = copy.deepcopy(Template.get())
        native_fields = [MetaField(*v) for v in self.native["metafields"]]
        for field in native_fields:
            if field.short not in template.kind_of:
                template.kind_of.append(field.short)
                template.g.metafields.append(field)
        schemas = self.native["schemas"]

        def add_schema(name):
            if name in template.meta:
                return
            spec = schemas[name]
            if spec["parent"]:
                add_schema(spec["parent"])
            fields = [(template.kind_of.index(kind), slot, size) for kind, slot, size in spec["fields"]]
            parent = template.meta.get(spec["parent"])
            meta = MetaObject(len(template.g.metaobjs), name, fields, parent.index if parent else -1,
                              spec["major"], spec["minor"], spec["sc"])
            meta.parent = parent
            template.g.metaobjs.append(meta)
            template.meta[name] = meta
        for name in schemas:
            # Include native base classes required by legacy inheritance.
            if name not in template.meta:
                add_schema(name)
        for key, role in self.native["roles"].items():
            name, slot = key.split("|")
            template.roles[(name, int(slot))] = tuple(role)
        for key in self.native["roles"]:
            name, slot = key.split("|")
            tag, align, refs = template.roles[(name, int(slot))]
            template.roles[(name, int(slot))] = (template.kind_of.index(tag), align, refs)
        super().__init__(template)

    def _environment_nodes(self):
        for node in list(self.items):
            if not isinstance(node, Obj) or node.type != "igAttrSet":
                continue
            attrs = node.get(8)
            memory = attrs.get(4) if isinstance(attrs, Obj) else None
            if not isinstance(memory, RefMem):
                continue
            binds = [a for a in memory.refs if a.type == "igTextureBindAttr"]
            env = next((a for a in binds if a.get(5) == 3), None)
            if env is None:
                continue
            cube = env.get(4)
            diffuse = next((a for a in binds if a.get(5) == 0), None)
            shader = self.obj("igEnvironmentMapShader2", {
                2: node.get(2), 3: node.get(3), 5: 0, 7: node.get(7), 8: cube,
                9: diffuse, 10: 0, 11: 1.0, 12: 0, 13: None, 14: 0})
            # Preserve the existing reflectance strength without emitting Ether constants.
            shader.fields[11] = self.environment_strength.get(id(cube), 1.0)
            memory.refs = [a for a in memory.refs if a is not env and
                           not (a.type == "igTextureStateAttr" and a.get(5) == 3)]
            attrs.fields[2] = attrs.fields[3] = len(memory.refs)
            node.fields[7] = self.objlist("igNodeList", [shader])

    def finish(self, path, info):
        self._environment_nodes()
        # Native files register only the objects and class definitions they use.
        # This also removes the unused actor wrapper from standalone skins.
        reachable = set()
        def visit(value):
            if isinstance(value, (list, tuple)):
                for item in value:
                    visit(item)
            elif isinstance(value, (Obj, NewMem)) and id(value) not in reachable:
                reachable.add(id(value))
                if isinstance(value, Obj):
                    for slot, kind in value.kinds.items():
                        if kind in ("ObjectRef", "MemoryRef", "RawRef", "ObjectRefArray"):
                            visit(value.get(slot))
                elif isinstance(value, RefMem):
                    visit(value.refs)
        visit(info)
        items = [item for item in self.items if id(item) in reachable]
        schemas = self.native["schemas"]
        names = set()
        def parent_chain(name):
            if name in names:
                return
            names.add(name)
            old = self.t.meta[name]
            parent = schemas.get(name, {}).get("parent", old.parent.name if old.parent else None)
            if parent:
                parent_chain(parent)
        for item in items:
            if isinstance(item, Obj):
                parent_chain(item.type)
        # Directory classes are required even though they have no graph objects.
        for name in ("igObjectDirEntry", "igMemoryDirEntry"):
            parent_chain(name)
        # Memory directory tags are metafield table indices, not fixed enums.
        fields_out = [MetaField(*v) for v in self.native["metafields"]]
        kinds_out = [m.short for m in fields_out]
        def field_index(kind):
            if kind not in kinds_out:
                raise ValueError("Target has no native field type: " + kind)
            return kinds_out.index(kind)
        for item in items:
            if isinstance(item, NewMem):
                item.tag = field_index(self.t.kind_of[item.tag])
        metas = {}
        def build_meta(name):
            if name in metas:
                return metas[name]
            old = self.t.meta[name]
            spec = schemas.get(name)
            pname = spec["parent"] if spec else (old.parent.name if old.parent else None)
            parent = build_meta(pname) if pname else None
            fields = ([(field_index(k), s, z) for k, s, z in spec["fields"]]
                      if spec else [(field_index(self.t.kind_of[t]), s, z) for t,s,z in old.fields])
            meta = MetaObject(len(metas), name, fields, parent.index if parent else -1,
                              spec["major"] if spec else old.major, spec["minor"] if spec else old.minor,
                              spec["sc"] if spec else old.sc)
            meta.parent = parent
            metas[name] = meta
            return meta
        for name in sorted(names):
            build_meta(name)
        for item in items:
            if not isinstance(item, Obj):
                continue
            name = item.type
            if name == "igJoint" and self.game in ("XML1_XBOX", "XML2_PC"):
                item.fields[13] = item.get(12)
                item.fields[12] = item.get(11)
                item.fields[11] = item.fields.pop(10, None)
            # Wii moved these fields in its newer native class layouts.
            if self.game == "MUA2_WII":
                if name == "igTransform":
                    item.fields[10] = item.fields.pop(11, None)
                elif name == "igTextureCubeAttr":
                    item.fields[22] = item.get(21, 0)
                    item.fields[21] = item.get(20, 1)
                    item.fields[20] = item.get(19)
                    item.fields[19] = None
            item.meta = metas[name]
            item.kinds = {s: kinds_out[t] for t, s, _ in item.meta.fields}
            item.fields = {s: item.fields.get(s, _default(kinds_out[t], z))
                           for t, s, z in item.meta.fields}
            item.nf, item.tail = None, b""
        graph = SimpleNamespace(metaobjs=list(metas.values()), metafields=fields_out,
                                version=self.native["version"], flags_raw=self.native["flags"],
                                raw_align=bytes.fromhex(self.native["align"]),
                                raw_ext=bytes.fromhex(self.native["ext"]),
                                raw_pool=bytes.fromhex(self.native["pool"]), names_raw=[])
        graph.raw_mf, graph.raw_mo = pack_meta(*meta_tuples(graph))
        write_igb(path, graph, items, info)
