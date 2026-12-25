# TENSORA Studio Look for Unity 6 (Experimental)

**Status: Experimental — awaiting Unity 6 URP/HDRP in-editor verification.** Do not treat this tool as production-verified until both pipelines are tested in Unity Editor.

This optional editor tool targets URP and HDRP. It uses a camera-relative unlit shader for the photographic Studio view. Test on a copy before production use.

1. Copy this folder to `Assets/TensoraStudio`, keeping the C# file under `Editor` and the shader outside it. Import a **standard textured or rigged GLB** with your Unity glTF importer. Keep material names, normals, UV0, vertex colors, skinning and blend shapes. Use persistent imported material assets. A portable preview with baked lighting would be lit twice.
2. Put an instance in a scene and select only its root in the Hierarchy. In edit mode, open **Tools → TENSORA → Studio Look**. Choose shadow relief and press **Apply to original slots**. The default is 0. Try 0.53 for softer shadows or 1 for the unlit photograph. Corneal reflections remain separate. Check the Console for the changed slot count and texture warnings.
3. **Frame in orthographic Scene view** frames the selection without editing any camera. Match the Studio orientation, pose and crop by hand. For a comparison in Game view use a separate orthographic camera and neutral exposure without tone mapping or color grading. The tool changes no global settings.
4. Adjust Shadow relief on generated materials or restore before reapplying. **Restore original materials** resolves the original asset IDs on the current selection. Keep source assets and their .meta files intact. Undo works for the slot changes. Generated materials remain in `Assets/TensoraStudioMaterials` after restore so other instances and Undo stay valid.

The tool recognizes Body, Eyes, Irises, Pupils, Lips, Corneal surface, Portrait, GNM Head, Mouth and Clear cornea. It also reads face vertex colors on single-material Eyes and Mouth nodes. Other slots are skipped. No meshes, animations or source textures are rewritten. Reused texture references preserve imported resolution and UV scale/offset. Verify full source size, sRGB, compression and UV orientation in your importer, especially for embedded textures. Importer-specific UV rotations and property blocks are outside this mapping.

The standard GLB omits Studio’s ambient visibility field. This shader uses zero occlusion, so creases and cavities may appear brighter. Exposure, antialiasing and texture import can also affect the match. Verify each pipeline separately by checking shader errors, front and 30° views, eye highlights, a moving joint, a blend shape, an unrelated material and restore after reopening the scene.
