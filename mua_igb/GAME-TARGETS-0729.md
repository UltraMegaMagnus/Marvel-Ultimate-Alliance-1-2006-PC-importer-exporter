# Version 0.7.29: game export targets

The add-on name is unchanged. Game is now the first control in model and animation export:
MUA1 PC (default), XML1 Xbox, XML2 PC, MUA2 Wii. Actor, Model and Mannequin keep their existing controls.

Changing Game converts only the exported representation. It does not edit Blender materials,
textures, mesh weights, rest bones or actions. Swap color remains an explicit, independent setting.

ZIP install, reinstall, enable and re-enable were tested in an isolated Blender 4.5.3 profile.

## Target output

- MUA1 PC keeps the existing export path, joint repairs, root-pivot fix, manual color swapping,
  vertex blend behavior, UV animation and animation defaults.
- XML1 Xbox and XML2 PC use native v6 class tables, typed memory references, legacy vertex
  arrays and DXT3 textures. Wii uses native v8 layouts, vertex streams and tiled textures.
- Native environment shaders replace MUA1 Ether shader constants on the other targets.
  Diffuse textures, six-face/sphere reflections, material colors, alpha, blend, depth,
  vertex color, UV animation and supported texture-stage controls are retained.
  MUA1 normal/specular/emissive texture slots, reflection masks and Ether constants are
  omitted on these fixed-function target paths; self-illumination color is retained.
- Target material conversion operates on a copy. No new material UI is required.
- Native skin exports use skeleton/skin databases. Embedded animation and actor-free
  mannequin animation use the target class layouts.
- Other-game skin exports retain the authored rig frames instead of applying the
  MUA1 humanoid repairs. Duplicate engine bone names receive separate Blender aliases;
  native export retains their original names and binding indices.
- Wii RGB5A3/RGB565/RGBA8 tiled texture decoding and newer cube-map field layouts are
  supported. Mipmap chains keep one pixel format throughout.
- A scaled rigid animation that cannot be flattened without shear uses the full
  skeletal hierarchy on new targets. This leaves the MUA1 path unchanged.

## Validation (Blender 4.5.3)

- 40 MUA1 exports are byte-identical to 0.7.28: native/custom skins, materials, FX,
  helper nodes, Model/Mannequin, manual color swap, mipmaps, raw/Enbaya animation.
- 80 native skin cases and 79 matching animation cases passed, covering all available
  special NPC skin variants selected from the supplied definitions, XML2 5305,
  Hellhound, Xbox spider/sentinels and large Wii characters.
- Raw animation comparisons checked scene frame ranges, translations and evaluated
  bone matrices. Largest sampled matrix difference: 0.000007153.
- 17 native/cross-game material and prop cases passed Model and Mannequin export.
- Eight evaluated mesh deformation checks passed after export/re-import, including
  the Wii katana, Wii Wolverine, XML2 5305 and Xbox spider.
- Texture tests cover DXT3 alpha, Wii tile ordering, tiny mip levels, alpha-preserving
  formats, mip chains and manual red/blue swapping.
- 322 generated test files passed load/save through the installed Alchemy 5 tool.

These are Blender, binary-layout and Alchemy-tool checks, not in-game execution.
XML1 Xbox and Wii hardware/emulator playback still need user verification. Thirteen
Wii NPC skin references were absent from the supplied extraction and are recorded
as skipped, not passed. The Wii Hulk set also contains an unreadable oldhulk.bak
animation; its active idle animation passed. Cutscene-specific camera/event behavior
is not claimed as validated by character/prop export tests.

The validation folder contains test results. The source ZIP also contains the test
scripts and local path configuration. No original game assets are included there.
