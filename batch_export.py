"""Export one scene or active action using each game's sidebar preset."""
from pathlib import Path
from tempfile import TemporaryDirectory
import bpy
from bpy.props import BoolProperty, StringProperty
from bpy_extras.io_utils import ExportHelper
from . import sidebar

GAMES = ("MUA1_PC", "XML1_XBOX", "XML2_PC", "MUA2_WII")


def options(scene, tool, game):
    key, _, fields = sidebar.TOOLS[tool]
    settings = getattr(scene, key)
    values = {field: getattr(settings, field) for field in fields}
    values["game"] = game
    if tool == 2:
        values.update(skin_bounds=sidebar.skin_bounds_for(settings, game),
                      piece_bounds=settings.get("pieces_" + game, True),
                      texture_limit=str(sidebar.limit_for(settings, game)))
    return values


def publish(files, overwrite):
    # All four exports have succeeded. Retain backups until the full set is in place.
    backups = []
    installed = []
    try:
        for src, dst in files:
            if dst.exists():
                if not overwrite or not dst.is_file():
                    raise FileExistsError(dst)
                backup = src.with_suffix(".backup")
                dst.rename(backup)
                backups.append((backup, dst))
            src.rename(dst)
            installed.append((dst, src))
    except OSError:
        for dst, src in reversed(installed):
            dst.rename(src)
        for backup, dst in backups:
            backup.rename(dst)
        raise


class BatchExport(ExportHelper):
    filename_ext = ".igb"
    filter_glob: StringProperty(default="*.igb", options={"HIDDEN"})
    check_existing: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})
    overwrite: BoolProperty(name="Replace existing game files", default=False, options={"SKIP_SAVE"},
                            description="Allow replacement of the four suffixed output files")

    def draw(self, context):
        self.layout.prop(self, "overwrite")
        for game in GAMES:
            self.layout.label(text="_" + game + ".igb")

    def execute(self, context):
        base = Path(bpy.path.abspath(self.filepath))
        stem = base.stem if base.suffix.lower() == ".igb" else base.name
        if not stem or stem.lower() == ".igb":
            self.report({"ERROR"}, "Choose a base filename")
            return {"CANCELLED"}
        paths = {game: base.with_name(f"{stem}_{game}.igb") for game in GAMES}
        for path in paths.values():
            if path.exists() and not self.overwrite:
                self.report({"ERROR"}, f"{path.name} exists. Choose another name or enable Replace existing game files")
                return {"CANCELLED"}
        op = getattr(bpy.ops.export_scene, sidebar.TOOLS[self.tool][1].split(".")[1])
        game = "output folder"
        try:
            with TemporaryDirectory(prefix=".igb-", dir=base.parent) as tmp:
                files = []
                for game, dst in paths.items():
                    src = Path(tmp) / dst.name
                    result = op(filepath=str(src), **options(context.scene, self.tool, game))
                    if "FINISHED" not in result or not src.is_file() or not src.stat().st_size:
                        raise RuntimeError(f"No file produced for {game}")
                    files.append((src, dst))
                game = "saving files"
                publish(files, self.overwrite)
        except Exception as exc:
            self.report({"ERROR"}, f"Batch export failed for {stem} ({game}): {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Exported four game files for {stem} in {base.parent}")
        return {"FINISHED"}


class EXPORT_OT_mua_batch_model(bpy.types.Operator, BatchExport):
    bl_idname = "export_scene.mua_igb_batch_model"
    bl_label = "Batch export model .igb"
    bl_description = "Export the chosen geometry type for all four games using current settings and each target's size and bounds"
    tool = 2


class EXPORT_OT_mua_batch_anim(bpy.types.Operator, BatchExport):
    bl_idname = "export_scene.mua_igb_batch_anim"
    bl_label = "Batch export animation .igb"
    bl_description = "Export the active action and scene frame range for all four games using current animation settings"
    tool = 3


CLASSES = (EXPORT_OT_mua_batch_model, EXPORT_OT_mua_batch_anim)
