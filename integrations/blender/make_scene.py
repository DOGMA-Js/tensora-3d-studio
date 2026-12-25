"""Offline worker invoked by Studio on its own intermediate GLB only."""
import math
import json
import struct
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tensora_look import apply_look


def create_scene(source, destination, relief):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with source.open('rb') as stream:
        stream.seek(12)
        size, kind = struct.unpack('<I4s', stream.read(8))
        if kind != b'JSON' or size > 32 * 1024**2:
            raise RuntimeError("Invalid intermediate GLB")
        header = json.loads(stream.read(size))
    clips = header.get('animations', [])
    if clips:
        bpy.context.scene.render.fps = 24
        bpy.context.scene.render.fps_base = 1
    if bpy.ops.import_scene.gltf(filepath=str(source), import_pack_images=True) != {"FINISHED"}:
        raise RuntimeError("GLB import failed")
    scene = bpy.context.scene
    if clips:
        actions = [bpy.data.actions.get(clip['name']) for clip in clips]
        if not all(actions) or not any(key.animation_data for key in bpy.data.shape_keys):
            raise RuntimeError("Missing facial animation")
        scene.frame_start = 0
        scene.frame_end = round(max(action.frame_range[1] for action in actions))
        scene.frame_set(0)
        credit = header['asset']['extras'].get('motionCredit')
        if credit:
            scene['motionCredit'] = credit
            bpy.data.texts.new("Motion credit.txt").write(credit)
    meshes = [o for o in scene.objects if o.type == 'MESH']
    if not apply_look(meshes, relief=relief):
        raise RuntimeError("No Studio materials")
    for img in bpy.data.images:
        if img.source == 'FILE':
            if not img.packed_file:
                img.pack()
            if not img.packed_file:
                raise RuntimeError("Texture packing failed")
            img.filepath_raw = "//textures/" + bpy.path.clean_name(img.name) + ".png"

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 1280
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.world = bpy.data.worlds.new("Studio backdrop")
    if not scene.world.node_tree:
        scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs[0].default_value = (
        .80695, .83077, .85499, 1)
    scene.render.filepath = "//render/"
    scene["tensora_shadow_relief"] = relief
    bpy.context.view_layer.update()
    points = [o.matrix_world @ Vector(p) for o in meshes for p in o.bound_box]
    lo, hi = [Vector([f(p[i] for p in points) for i in range(3)]) for f in (min, max)]
    center, span = (lo + hi) * .5, hi - lo
    scale = max(span.x, span.z)
    if scale <= 0:
        raise RuntimeError("Invalid dimensions")

    def camera(name, target, width):
        data = bpy.data.cameras.new(name)
        data.type = 'ORTHO'
        data.ortho_scale = width
        data.clip_start = .001
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = target + Vector((0, -max(2, scale * 2), 0))
        obj.rotation_euler = (math.pi / 2, 0, 0)
        obj.hide_select = False
        return obj

    main = camera("TENSORA • Full view", center, scale * 1.12)
    target = center
    cam = main
    # Follow current posed pupils, even when the hands are raised above the head.
    deps = bpy.context.evaluated_depsgraph_get()
    eyes = []
    for obj in meshes:
        eval_obj = obj.evaluated_get(deps)
        for slot in eval_obj.material_slots:
            mat = slot.material
            original = mat.get("_tensora_look_source_v1") if mat else None
            if original and original.name.split('.')[0].lower() in ('pupils', 'irises'):
                skin = eval_obj.data
                indices = {i for p in skin.polygons if p.material_index == slot.slot_index for i in p.vertices}
                eyes.extend(eval_obj.matrix_world @ skin.vertices[i].co for i in indices)
    if eyes:
        target = (Vector([min(v[i] for v in eyes) for i in range(3)]) +
                  Vector([max(v[i] for v in eyes) for i in range(3)])) * .5
        # The model's neutral height is independent of the currently exported pose.
        rest = max(max(v.co.z for v in o.data.vertices) -
                   min(v.co.z for v in o.data.vertices) for o in meshes)
        target.z -= rest * .003
        cam = camera("TENSORA • Portrait", target, rest * .189)
    scene.camera = cam
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != 'VIEW_3D':
                continue
            view = area.spaces.active
            view.shading.type = 'MATERIAL'
            view.overlay.show_overlays = False
            view.clip_start = .001
            view.region_3d.view_location = target
            view.region_3d.view_rotation = cam.rotation_euler.to_quaternion()
            view.region_3d.view_distance = cam.data.ortho_scale * 1.05
            view.region_3d.view_perspective = 'CAMERA'
            view.region_3d.view_camera_zoom = 0
    bpy.ops.object.select_all(action='DESELECT')
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = max(meshes, key=lambda o: len(o.data.vertices))
    bpy.context.preferences.filepaths.save_version = 0
    if bpy.ops.wm.save_as_mainfile(filepath=str(destination), relative_remap=False,
                                   compress=True, check_existing=True) != {'FINISHED'}:
        raise RuntimeError("Cannot save Blender project")


if __name__ == '__main__':
    source, destination, relief = sys.argv[sys.argv.index('--')+1:]
    create_scene(Path(source), Path(destination), float(relief))
