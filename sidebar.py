"""Shared Alchemy sidebar controls and game-specific defaults."""
import bpy
from bpy.props import EnumProperty, PointerProperty


def get_skin_bounds(self):
    return skin_bounds_for(self, self.game)


def skin_bounds_for(settings, game):
    return settings.get("skin_" + game, game in {"XML1_XBOX", "XML2_PC"})


def set_skin_bounds(self, value):
    self["skin_" + self.game] = bool(value)


def get_piece_bounds(self):
    return self.get("pieces_" + self.game, True)


def set_piece_bounds(self, value):
    self["pieces_" + self.game] = bool(value)


TEXTURE_LIMITS = [("0", "Original size", "Keep original dimensions and standard target encoding", 0)] + [
    (str(n), f"Downscale to {n}px", f"Limit the longest edge to {n}px without enlarging smaller images. Keep target-specific encoding", n)
    for n in (1024, 512, 256, 128, 64)]


def _limit_key(mode, game):
    # Preserve the shared Xbox/Wii Actor and Mannequin choices from 0.7.42.
    if mode != "STATIC" and game in ("XML1_XBOX", "MUA2_WII"):
        return "texture_limit_" + game
    return "texture_limit_" + game + "_" + mode


def limit_for(settings, game):
    default = 0
    if settings.mode != "STATIC" and settings.get("downscale_256", True):
        default = {"XML1_XBOX": 128, "MUA2_WII": 256}.get(game, 0)
    return settings.get(_limit_key(settings.mode, game), default)


def get_texture_limit(self):
    return limit_for(self, self.game)


def set_texture_limit(self, value):
    self[_limit_key(self.mode, self.game)] = value


def sync_hull(self, context):
    # Only explicit scene setting changes should edit the objects. Blender
    # also copies these properties onto file-browser buttons during draw.
    if not isinstance(self, bpy.types.PropertyGroup) or self.mode == "SKIN":
        return
    for ob in self.id_data.objects:
        if ob.type == "MESH" and ob.is_editable:
            ob.mua.collidable = self.generate_hull


# Keep the four sets of options independent, including their Game selection.
TOOLS = (
    ("mua_import_model", "import_scene.mua_igb_model", ("scale", "merge_names", "swap_rb", "import_anim")),
    ("mua_import_anim", "import_scene.mua_igb_anim", ("skeleton_support", "transfer_motion")),
    ("mua_export_model", "export_scene.mua_igb_model", (
        "game", "mode", "skin_bounds", "skin_id", "piece_bounds", "generate_hull", "anim_workaround",
        "swap_rb", "generate_mipmaps", "texture_limit", "export_animation", "sample_rate", "force_sample",
        "intervals", "anim_type", "static_frame")),
    ("mua_export_anim", "export_scene.mua_igb_anim", (
        "game", "track_format", "remove_pos", "post_compress", "extract_motion",
        "sample_rate", "force_sample", "intervals", "anim_type")),
)


def remember_dialog(context, operator, tool):
    """Keep edits made inside the file browser without changing scripted defaults."""
    if not operator.options.is_invoke:
        return
    key, _, fields = TOOLS[tool]
    settings = getattr(context.scene, key)
    for field in fields:
        value = getattr(operator, field)
        if getattr(settings, field) != value:
            setattr(settings, field, value)


class _Alchemy:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Alchemy"


class MUA_PT_tabs(_Alchemy, bpy.types.Panel):
    bl_label = "Alchemy"

    def draw(self, context):
        row = self.layout.row(align=True)
        row.scale_y = 1.25
        row.prop(context.scene, "mua_tab", expand=True)


class _Section(_Alchemy):
    @classmethod
    def poll(cls, context):
        return context.scene.mua_tab == ("IMPORT" if cls.tool < 2 else "EXPORT")

    def draw_header(self, context):
        self.layout.label(icon="MESH_DATA" if self.tool % 2 == 0 else "ACTION")

    def draw(self, context):
        key, operator, fields = TOOLS[self.tool]
        settings = getattr(context.scene, key)
        animation = self.tool % 2
        if animation:
            self.layout.separator(factor=1.5, type="LINE")
        header = self.layout.box()
        row = header.row()
        row.operator_context = "INVOKE_DEFAULT"
        row.scale_y = 1.45
        importing = self.tool < 2
        label = "Animation" if animation else "Model"
        button = row.operator(operator, text=("Choose " if importing else "Export ") + label + " .igb",
                              icon="ACTION" if animation else "MESH_DATA")
        for field in fields:
            setattr(button, field, getattr(settings, field))
        if not importing:
            batch = header.row()
            batch.operator_context = "INVOKE_DEFAULT"
            batch.scale_y = 1.15
            batch.operator("export_scene.mua_igb_batch_anim" if animation else "export_scene.mua_igb_batch_model",
                           icon="DUPLICATE")
        self.layout.separator(factor=0.5)
        settings.draw_settings(self.layout)


class MUA_PT_models_in(_Section, bpy.types.Panel):
    bl_label = "MODELS"
    tool = 0


class MUA_PT_animations_in(_Section, bpy.types.Panel):
    bl_label = "ANIMATIONS"
    tool = 1


class MUA_PT_models_out(_Section, bpy.types.Panel):
    bl_label = "MODELS"
    tool = 2


class MUA_PT_animations_out(_Section, bpy.types.Panel):
    bl_label = "ANIMATIONS"
    tool = 3


PANELS = (MUA_PT_tabs, MUA_PT_models_in, MUA_PT_animations_in, MUA_PT_models_out, MUA_PT_animations_out)


def register(settings):
    wm = bpy.types.Scene
    bpy.types.Scene.mua_tab = EnumProperty(name="Alchemy", items=[
        ("IMPORT", "Import", "Load models and animations"),
        ("MATERIALS", "Appearance", "Edit objects and shaders, preview lighting and export textures"),
        ("EXPORT", "Export", "Save models and animations")], default="IMPORT")
    for cls, (key, _, _) in zip(settings, TOOLS):
        bpy.utils.register_class(cls)
        setattr(wm, key, PointerProperty(type=cls))
    for cls in PANELS:
        bpy.utils.register_class(cls)


def unregister(settings):
    for cls in reversed(PANELS):
        old = bpy.types.Panel.bl_rna_get_subclass_py(cls.__name__, None)
        if old is not None and old.__module__ == __name__:
            bpy.utils.unregister_class(old)
    wm = bpy.types.Scene
    if hasattr(bpy.types.Scene, "mua_tab"):
        del bpy.types.Scene.mua_tab
    for key, _, _ in TOOLS:
        if hasattr(wm, key):
            delattr(wm, key)
    for cls in reversed(settings):
        old = bpy.types.PropertyGroup.bl_rna_get_subclass_py(cls.__name__, None)
        if old is not None and old.__module__ == cls.__module__:
            bpy.utils.unregister_class(old)
