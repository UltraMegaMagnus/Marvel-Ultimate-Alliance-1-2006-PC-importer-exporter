# 0.7.21 - converted models and native special-character animation import

Export behavior is unchanged. This release does not implement a new skin-export bind/mesh rebake for the Injustice pelvis issue.

## Converted model imports
IGB version 4 has no separate info-index word after its object directory, even when its high flag bit is set. The importer previously consumed the first object's type as that index and parsed every object four bytes late. Version 5 and later retain their existing header handling.

The three supplied converted models now import directly, with textures: 0000 1301 mannequin wont import list index out of range.igb, 24705.igb, and 24706.igb. Geometry, topology and decoded textures agree with copies loaded and saved by native Alchemy 5. The fix is based on format version, not filenames.

## Special-character animations
Support for all skeletons no longer fits a nonhumanoid body hierarchy to the humanoid reference. It retains the native rotations, translations and scales. It also keeps native transforms for an unchanged imported Raven rig paired with its own numbered character animation family. This selection uses the authored skeleton identity and an import-time rest-rig fingerprint; an edited humanoid bind does not qualify. The supplied NPC definitions provide the explicit Apocalypse/Apocalypse-dummy cross-family alias. Existing custom humanoid retargeting remains the fallback; Support for Vanilla skeleton remains literal import.

Hellhound's previous humanoid fitting displaced vertices by up to 0.49 metres and raised its idle foot minimum by about 8 cm. Native playback of the supplied 6604 skin now keeps the idle foot minimum near ground (-0.008 to -0.009 m), matching the source animation rather than applying a floor offset.

## Validation
Blender 4.5.3: all supplied models import with textures; all 11 Hellhound clips import through the normal operator; 33 representative skin/animation pairs selected from 61 distinct NPC pairs (XML2 and MUA) match literal native playback at beginning/middle/end; edited-rig guard verified. The audit includes nonhumanoid and large characters, including Brood, Hellhound, Fenris Wolf, Apocalypse, Ymir and Mephisto's Pet. Intentionally airborne animation is preserved: Mephisto's Pet has alwaysflying=true and an elevated native root track.

Existing checks pass: 14 MUA/XML/PSP/Wii parser samples; Lupin, Digimon World 4, Yu-Gi-Oh, Zentrix, Gundam and Spider-Man 3 imports; Max original-pose and custom-rig Actor export checks; root-pivot regressions; alpha/depth controls; Wii/environment textures; FX geometry/UV animation; blended models and custom mannequins; animation playback, Motion and RemovePos combinations. Exporter and unrelated implementation modules remain byte-for-byte identical to 0.7.20.

Fresh installation and enabled upgrade over 0.7.20 are checked in an isolated E: profile. The prior ZIP and all supplied files are preserved. This is Blender/file/native-loader validation, not a new in-game test.
