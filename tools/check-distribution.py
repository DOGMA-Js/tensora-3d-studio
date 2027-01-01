"""Read-only preflight for the TENSORA 3D Studio 1.2.0 source distribution."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import sys

# Pins use LF endings so Windows checkouts preserve the same review boundary.
PINNED = {
    "static/lumi/runner.js": "cb08c8733cb3d0686b12bea74f6a987590644729e8142d7ccd697f1383bde1a4",
    "LICENSES/atelier/LICENSES/Apache-2.0.txt": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "LICENSES/atelier/LICENSES/MIT-Salvador-Medina.txt": "5c6feb419e58c201bda10c2e678ab05bb263b99b54f94469da9249d9d0295120",
    "LICENSES/atelier/LICENSES/Three.txt": "bfe119ea4fd413f5f7ca3fcd63adb0c4a073ed39daa2fe7d3e6b769e21272601",
    "LICENSES/atelier/LICENSES/fflate.txt": "805f6cb28bb8b6d3a0badd83c93bccd9671fa01a3b4b92b7042b0743325ac243",
    "LICENSES/atelier/NOTICE.txt": "e90fe5e84609c4ee9ed5efb1adf6ce71f5fd3a03638bfe975ac0ec4bab9b456b",
    "LICENSES/atelier/OUTPUT-LICENSE.md": "ba228a005d1d3e5862b6b47ceb7547e03f4ba638954f103941b0f369db933671",
    "static/atelier/editor.js": "290185e6864cde41d2faef39322e1bf27e4198d47a52cb008fa0c3684b96de35",
    "presets/demo-motion.json": "0d01b7168b5fa3975554f66381cc050add1b5721d6d303fdabd43f4101d77fc8",
    "presets/expressions.json": "59cc0bcec3acb5ad4046e5eabb591a4a7c46730f30c618bb872144122512753f",
    "engine/fit_one.py": "90ec0158455731bf2f36fd09ed1f30998ee19a44fb2409954ca74a5d1b8efb78",
    "mcp/server.mjs": "77be951010f5728126590b34319d9ce5aef7052dcde4af03bf5f26db6a7c98f7",
    "mcp/NOTICES.txt": "015fc785485b7055d41fa4d923b84715e9a99e6cff40b81364e8fce0a06a2841",
    "static/viewport/index.js": "c0cd2134cafbaac03795bb8897416b4f1ae1c0c19f768b66b4362d5bff1756b1",
    "static/Lucide-LICENSE": "b495047bd93a9b06913511076f504daba17d5bbeb3e0650f3bb53a4220329c57",
    "static/files/Noto-LICENSE": "18aabf190848725e2576eefb5c29ba06aac1029d02132252a7f312eac2e50cf3",
    "static/files/Manrope-LICENSE": "638bcd49dc65d44e9b7c427147ace7929dce7f1b51ea36c841c00c1fd500df21",
    "LICENSES/Humanoit-MIT.txt": "9383f48cce69ddbcb58f54a24a61bb4b6a9602b239a4b60c7ef98a276a7b7a5e",
    "LICENSES/Apache-2.0.txt": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "engine/tensora_rig/LICENSE": "b48afda0d12fcd829660dfc6d9c396aa53c319a5fb0cd940fec59d31aaec0c7b",
}
# SHA-256 over sorted "<file sha256>  <relative POSIX path>\n" lines.
ASSETS = {
    "docs/media/v120": "f1647f2b97b766322c4a71385b735f1aca8cf8340e6a2ac1e48e8fe2111c7b94",
    "static/lab-examples": "e8fb4e4775cb5eb76721ad457bca408d97c757626ec6e62df17b282d5a58a7ef",
    "presets/body-motion": "065bf860f9606d93681dfe59bd5a09b839d42e1c7992e74dd5f3ae5b144c0c57",
    "docs/media/example-c": "4446836b1fccfced223859c370f79781a90d905c7624016bc2ebbb314280fe43",
    "static/files": "ec159e3eecb7edaf6315aa0ba174deae9eb9e1abd1b6efa8f3b08b6c7aea97f1",
    "docs/media": "2d2561bcee5610f5ec92f9043e8d8ebfb1770b53b2575358fb08aa66e2f9853e",
}
BINARIES = {
    "engine/native_f/refit_mask.npz": "24db94d4ae8213b8c3ab0ece2603d6591c60ceac9002d9f00aecab6ff3e51eb0",
    "engine/native_f/a10_f.npz": "5b56e27adcdb9abc4b437e611e0a629f027bd87449d7fb106558d42b277bd6da",
    "engine/native_f/a11_f.npz": "64a52cc4dc66ccf4fccbc18407b0323b4630836c81ec05a144fc938fe6e93cf4",
    "engine/native_f/a12_f.npz": "6c3f4ed898e765a68e037bd92fe58f69c49b55667d7e406de9026ca7bff67657",
    "engine/native_f/a23_reference.npz": "1477e5ae24bbfeea4b34f5d3b77466b5eeb5af88a710c583efdc31ff30065b40",
    "engine/native_f/a78.npz": "bdd4499d4fefece1b48161ffb833176ebb1401bb96117bab595f11772b7f5c26",
    "engine/native_f/a9_f.npz": "b200365abe601537ead3e3041b9beaf96efa40a0d8a989247d7ec529ac9d778b",
    "static/lumi/twill.png": "2a81d844a400e3ab3414cbad5d12eb9479b506362617479deb698e6d5541cf08",
    "src/atelier/editor/lookbook.webp": "51b2c9b544cd92dc662b35fb08db842ab0d9ea9b3fedb43c92eaf2bbb87af59d",
    "src/atelier/editor/roots.bin": "ff438e738d4cd8731e9716fa528bccea4184dc77c465a108aabab7e89519678b",
    "src/atelier/editor/surface.bin": "650a2ecb642cc19e06ddfca23e8625d14ffbe03e971fb5294dc92643b47cdbce",
    "src/atelier/editor/thumbs/0.webp": "8947959ca66df81ec66e779aed27ec7830544f4da8110f9224d1547beed038a6",
    "src/atelier/editor/thumbs/1.webp": "7d3a67360ed651eee54938f5cdf289aebd0f7aa59b16514c5e6d77b621c53f79",
    "src/atelier/editor/thumbs/12.webp": "6443876034fcdb1f7857d99eeedfcaf5bdaaab260d3f7c94c9345d1ca463179b",
    "src/atelier/editor/thumbs/13.webp": "96eded356395df1cca0246c19ec946f9b8450872c4ef7ba9570db60a3ec12943",
    "src/atelier/editor/thumbs/14.webp": "71985f3c11ccc1cf2ed49f2456f2f685a0397d2a9a78d84ffe140ba263d2925c",
    "src/atelier/editor/thumbs/15.webp": "1309338b42881763c0fbd97233ce017e603157a73d79e04fd77ecd3d6163287b",
    "src/atelier/editor/thumbs/16.webp": "56de6b12e1c913596898268c3f943f17e78a1aa5593f39515732538e91d724be",
    "src/atelier/editor/thumbs/17.webp": "24c31a62cdb236ef6ac92f8db475d3fd34f105a273ec8caaa436d02eda6e5a9d",
    "src/atelier/editor/thumbs/4.webp": "1861ea3984cf0821d466207a5de24accb8483ef485d98ff4d406214671e13e2d",
    "src/atelier/editor/thumbs/5.webp": "dd24808d52c716950d5cdb017ab71e63264969ba2f60d5209e5fa7fdf7e28a0d",
    "src/atelier/editor/thumbs/8.webp": "0c37dc555f50046d13072beef4b94e94297e42f47a2c61c22af42b417c8e2215",
    "src/atelier/head.glb": "f0be7c4b7a8455774ebc7e27f3d12f83159fad74e4800f98c33bf9a911c38e5a",
    "engine/atlas_v5.npz": "d74d7f0936339cee600b63b2b7720fff65e0d5f8edea831fcafd07e94a3d4f94",
    "engine/bust_anchor.npz": "ff36fbb6af47027a3c8c60817d6ca20be66f5798fd83876706f389b6bc1b6c1e",
    "engine/bust_topology.npz": "386d00ffd3b9db85c7f60524ded97cd196ad8440012ccc73ec6f9a352eebce55",
    "presets/skin/arms.png": "e1e59d7951255884240314e1f7f1a48ab60806ac1639898342c825e46f7a5344",
    "presets/skin/crown.png": "5cfe22365a58f67363a310dd3092ea7bc5a4e46d4125864e01db12f3c6e5fd46",
    "presets/skin/legs.png": "1badfc327a6364a7d7eb7ee1bdf2bf36cca4defedd96099ab0df294b948330cb",
    "presets/limbs/forefoot.npz": "b5b29721c6a136aba99709f432254e5c01dd9dc1720bebdbc26ed8530d90f136",
    "presets/limbs/female-feet.npz": "79ff0ed6e41f729343363dd9bc8879bff6826a2beb6e9bb2eb95ea2e8c23efb8",
    "presets/limbs/female-hands.npz": "3a52955b1a912f119dee5e2e538aabb27d888b023ca24b9e36e184c53f36001e",
    "presets/limbs/male-feet.npz": "18bd833d247b97f91bce107c3edf9d3c097d161721bc1ef18c4131703b87c59d",
    "presets/limbs/male-hands.npz": "62fd4aaca5a82acbdd5df47f33867a41e4b8676b76b63c1ba1655353d01f34ea",
    "presets/hair/v10-scalp.npz": "a5cb16e05b81beea14f45c361184a48a1b6c51c16af16e7a22d2cf36758fa284",
    "static/tensora.ico": "071d0fd2f633731b251f4672396a1e26f50953de7c480e8119654b2880175900",
}
REQUIRED = set("""
    .github/cla.mjs .github/cla.test.mjs .github/pull_request_template.md .github/workflows/cla.yml
    VERSION
    engine/atlas_v5.py engine/atlas_v5_export.py engine/atlas_v5_service.py engine/atlas_v5_brush.py
    static/reset-confirm.js tests/test_reset_confirm.mjs
    static/atlas-v5-motion.js static/atlas-v5-gait.js static/atlas-v5-brush.js tests/test_atlas_motion.mjs tests/test_atlas_brush.mjs
    static/atlas-v5.js static/atlas-v5.css docs/atlas-v5.md
    engine/finish_tools.py static/finish-tools.js static/finish-tools.css tests/test_finish_tools.py
    tools/atlas_v5/build_atlas.py tools/atlas_v5/recover_map.py
    tests/test_atlas_v5.py tests/test_atlas_v5_export.py tests/test_atlas_v5.mjs
    engine/chest_depth_lab.py engine/human_delight.py engine/photo_depth.py
    engine/photo_depth_raster.py tests/test_axilla_texture.py tests/test_chest_lab.mjs
    tests/test_chest_lab.py tests/test_human_delight.py tests/test_human_delight_lab.mjs
    tests/test_human_delight_lab.py tests/test_multiview_depth.py tests/test_photo_depth_lab.mjs
    tests/test_photo_depth_lab.py tests/test_photo_depth_raster.py
    engine/build_bust_topology.py engine/bust_export.py engine/bust_refit.py engine/bust_service.py
    engine/bust_target.py engine/bust_topology.py tests/test_bust_topology.py tests/test_bust_topology_lab.mjs
    LICENSE NOTICE THIRD-PARTY-NOTICES.md COMMERCIAL.md CLA.md OUTPUT-LICENSE.md
    index.html docs/landing.css docs/landing.js docs/media/example-c/photos.zip
    README.md README.ko.md CONTRIBUTING.md requirements.txt constraints-win-cp312.txt package.json package-lock.json build.mjs
    requirements-win-cp312-wheels.lock
    requirements-win-cp312-artifacts.json requirements-win-cp312-gnm-build.lock
    studio.py local_session.py pipeline.py review.py rig_service.py setup_models.py Start-TENSORA-3D-Studio.cmd Start-GNM-Studio.cmd
    docs/dependencies.md docs/dependencies-node.md docs/dependencies-python.md
    docs/dependencies-notices.txt docs/distribution.md
    mcp/bridge.mjs mcp/review.mjs tools/check-distribution.py tools/install-packages.py tools/python-lock-from-report.py tools/check-windows-lock.py
""".split()).union(PINNED).union(BINARIES)
for folder, names in {
    "docs": "body-motion.md mesh-editing.md head-prompt.ko.md photo-guide.ko.md photo-guide.md requirements.ko.md requirements.md",
    "engine/native_head": """alar_fit.py combined.py ear_detail.py ear_fit.py expression_fit.py face_detail.py face_texture.py face_views.py front_color.py jaw_fit.py neck_pose.py nostril_texture.py photo_camera.py photo_contours.py portrait.py portrait_surface.py rear_profile.py side_tracks.py t_face.py""",
    "engine": """adaptive_rig.py body.py body_auto.py body_silhouettes.py body_views.py chest.py combined.py glute.py
        arm_curve.py body_camera.py body_guard.py body_pose_guard.py body_projection.py chest_profile.py
        shoulder_profile.py upper_atlas.py upper_contours.py waistband.py
        ear_detail.py face.py face_auto.py face_outline.py face_texture.py face_views.py hair_v10.py
        identity.py mesh_edit.py region.py sculpt_detail.py photo_hull.py ear_trace.py ear_projection.py photo_reproject.py portrait.py portrait_surface.py profile_lips.py
        profile_symmetry.py rig.py rig_delivery.py expression_motion.py studio_look.py blender_path.py export_folder.py runtime.py side_tracks.py views_fit.py skin_base.py photo_skin.py photo_layer.py texture_transfer.py limb_texture.py forefoot.py surface_detail.py toe_caps.py t_face.py
        alar_fit.py body_ear_detail.py body_head_camera.py body_portrait.py body_portrait_surface.py
        neck_width.py body_pitch.py body_posture.py body_skull.py bridge_fit.py dental_shading.py ear_fit.py
        expression_fit.py eyelid_contact.py eyelid_fit.py face_detail.py feature_fit.py
        front_color.py jaw_fair.py jaw_fit.py lip_curve.py lip_fit.py
        mandible.py neck_pose.py nose_fit.py nostril_fit.py nostril_texture.py
        oral_alignment.py oral_atlas.py oral_clearance.py oral_contact.py photo_camera.py
        photo_contours.py profile_color.py profile_light.py rear_profile.py skull_guard.py
        skull_mask.py""",
    "engine/tensora_rig": """__init__.py anatomical_corrective.py axis_optimizer.py contracts.py gnm_loader.py
        kinematics.py metrics.py model_file.py pipeline.py skeleton_estimator.py weight_generator.py""",
    "integrations/blender": "README.md tensora_look.py make_scene.py",
    "integrations/unity": "README.md TensoraStudio.shader Editor/TensoraStudioLook.cs",
    "launcher_app": "__init__.py README.md updater.py startup.py startup-errors.json",
    "src/viewport": "adaptive-rig.js ambient.js body-contact.js heel-shoes.js pocket-fit.js finish.js model.js rig.js sculpt.js region.js viewer.js photo-hull.js",
    "static": """body-motion.js motion-panel.js motion-panel.css app.js connect.js combined.js fonts.css i18n.js icons.js index.html inspector.js mark.svg
        photo-guide.css photo-guide.js photo-zip.js region-ui.js region.css photo-hull.css photo-hull.js review-text.js review.css rig-ui.js sculpt-ui.js sculpt-live.js sculpt-icons.js sculpt.css style.css theme.js ui-motion.js lab.js workbench.css workbench.js""",
    "tests": """__init__.py test_adaptive_rig.mjs test_adaptive_rig.py test_blender_path.py test_export_folder.py test_motion_i18n.mjs test_body_camera.py test_upper_contours.py test_body_motion.py test_body_motion.mjs test_updater.py test_sculpt.py test_region.py test_sculpt_detail.py test_sculpt_live.mjs test_photo_hull.py test_local_session.py test_pipeline_integrity.py test_review_sources.py test_dependency_pins.py test_camera_distance.py test_portrait_options.py test_rig_normals.mjs test_connection_ui.mjs test_rig_export_ui.mjs test_rig_morph_export.py test_workbench_ui.mjs test_ui_motion.mjs test_lab.mjs test_hair_v10.py test_hair_v10_lab.mjs test_surface_detail.py test_limb_texture.py test_skin_base.py test_photo_skin.py test_photo_layer.py test_texture_transfer.py test_toe_caps.py test_reference_prompts.mjs
        photo_cornea.test.mjs hair_shader.test.mjs profile_light.test.mjs test_nose_bake.py test_neck_width.py test_texture_projection.py test_body_pitch.py test_body_posture.py test_body_skull.py test_combined_camera.py test_skull_transition.py test_bridge_fit.py
        test_ear_fit.py test_eyelid_contact.py test_eyelid_fit.py test_feature_fit.py test_lip_curve.py
        test_lip_fit.py test_nose_fit.py test_oral_alignment.py test_oral_atlas.py test_oral_clearance.py
        test_oral_contact.py test_shared_portrait.py""",
}.items():
    REQUIRED.update(f"{folder}/{name}" for name in names.split())
# Only the paired renders are shipped, never the underlying job folders or reference photos.
REQUIRED.update({
    "engine/a13_surface.py",
    "src/viewport/a13-axis.js",
    "src/viewport/a13-export.js",
    "src/viewport/a13-muscles.js",
    "src/viewport/a13-runtime.js",
    "tests/generate_a13_fixture.py",
    "tests/test_a13_axis.mjs",
    "tests/test_a13_live.mjs",
    "tests/test_a13_muscles.mjs",
    "tests/test_a13_state.py",
    "tests/test_a13_surface.py",
    "tests/test_a13_integration.py",
    "tests/test_a13_integration.mjs",
    "tests/test_native_shoulder.py", "tests/test_native_shoulder.mjs",
    "engine/native_f/live.py", "src/viewport/refit-driver.js",
    "tests/test_live_a12.py", "tests/test_live_a12.mjs", "tests/test_a12_export.mjs",
    "engine/native_f/refit.py", "engine/native_f/sheet.py", "engine/native_f/barrier.py",
    "engine/native_f/contacts.py", "tests/test_native_refit.py",
    "docs/a12-native.md",
    "src/viewport/native-a12.js",
    "tests/test_native_a12.py",
    "engine/native_f/__init__.py",
    "engine/native_f/a10.py",
    "engine/native_f/a11.py",
    "engine/native_f/a12.py",
    "engine/native_f/a9.py",
    "engine/native_f/anatomical_corrective.py",
    "engine/native_f/axilla_a2.py",
    "engine/native_f/axilla_a3.py",
    "engine/native_f/axis_optimizer.py",
    "engine/native_f/contracts.py",
    "engine/native_f/gnm_loader.py",
    "engine/native_f/kinematics.py",
    "engine/native_f/metrics.py",
    "engine/native_f/pose_library.py",
    "engine/native_f/a23_reference.py",
    "engine/native_f/reference.py",
    "engine/native_f/shoulder_a4.py",
    "engine/native_f/shoulder_a5.py",
    "engine/native_f/shoulder_a6.py",
    "engine/native_f/skeleton_estimator.py",
    "engine/native_f/solver.py",
    "engine/native_f/weight_generator.py",
    "static/character-export.js", "static/character-export.css",
    "src/viewport/pose-driver.js", "src/viewport/character.js",
    "src/viewport/strand-export.js", "src/viewport/character-credits.js",
    "tests/test_character_export.mjs",
    "static/lumi/outfit.js", "static/lumi/outfit.css",
    "src/viewport/lumi.js", "src/viewport/lumi-stride.js",
    "tests/test_lumi_wear.mjs",
    "src/atelier/README.ko.md",
    "src/atelier/build.mjs",
    "src/atelier/editor/app.css",
    "src/atelier/editor/contacts.js",
    "src/atelier/editor/coverage.js", "src/atelier/editor/fibers.js",
    "src/atelier/editor/cuts.js",
    "src/atelier/editor/data.js",
    "src/atelier/editor/density.js",
    "src/atelier/editor/export.js",
    "src/atelier/editor/fflate-LICENSE.txt",
    "src/atelier/editor/french.js",
    "src/atelier/editor/groom.js",
    "src/atelier/editor/groomTools.js",
    "src/atelier/editor/hairline.js",
    "src/atelier/editor/index.html",
    "src/atelier/editor/lumi-clearance.js",
    "src/atelier/editor/lumi.js",
    "src/atelier/editor/main.js",
    "src/atelier/editor/mechanics.js",
    "src/atelier/editor/motion.js",
    "src/atelier/editor/palm.js",
    "src/atelier/editor/profiles.js",
    "src/atelier/editor/rebind.js",
    "src/atelier/editor/sculpt.js",
    "src/atelier/editor/short.js",
    "src/atelier/editor/snapshot.js",
    "src/atelier/editor/straight.js",
    "src/atelier/editor/surface.js",
    "src/atelier/editor/view.js",
    "src/atelier/editor/waves.js",
    "src/viewport/hair-overlay.js",
    "static/atelier-shell.css",
    "static/atelier-shell.js",
    "tests/test_stable_rig_loading.py",
    "src/viewport/rig-tools.js",
    "tests/test_rig_tools.mjs",
    "tests/test_continuous_region.py",
    "static/applied-hair.js",
    "tests/test_keep_applied_hair.mjs",
    "tests/test_hair_atelier.mjs", "tests/test_hair_optics.mjs",
    "tests/test_history_delete.py",
    "feature-registry.json", "feature_registry.py",
    "tools/feature-manager.js", "static/feature-layout.js", "static/feature-layout.css",
    "tests/test_feature_registry.py", "tests/test_feature_layout.mjs",
})
LAB_EXAMPLES = (
    "adaptiveRig autoEars axillaGuard bustTopo deferEars earTrace guide "
    "hairAtelier hairV10 humanDelight light limbs photoDepth region"
).split()
for name in LAB_EXAMPLES:
    REQUIRED.add(f"static/lab-examples/{name}-0.jpg")
    extension = "png" if name == "bustTopo" else "jpg"
    REQUIRED.add(f"static/lab-examples/{name}-1.{extension}")
REQUIRED.update(f"docs/media/v120/{name}" for name in """
    braid.webp
    brush.webp
    expression-presets.webp
    expressions.mp4
    expressions.webp
    hair-cut.webp
    hair-motion.webp
    heels-075.webp
    joint-control.webp
    limb-correction-woman.webp
    male-360.webp
    male-body.webp
    male-head.webp
    muscle-closeup.webp
    panel-after.webp
    panel-before.webp
    reconstruction-body-detail.webp
    reconstruction-body.webp
    reconstruction-face.webp
    reproject.webp
    rig-tracking.webp
    sculpt-neutral-front.webp
    sculpt-neutral-left.webp
    sculpt-neutral-three.webp
    sculpt-reference-front.webp
    sculpt-reference-left.webp
    sculpt-reference-three.webp
    shoulder-comparison.webp
    soft-motion-050.webp
    studio-dark.webp
    studio-light.webp
    tracked-walk-b.webp
    trio.webp
    walk-075.webp
    woman-a-360.webp
    woman-a-body.webp
    woman-a-head.webp
    woman-b-360.webp
    woman-b-body.webp
    woman-b-head.webp
""".split())
REQUIRED.add("presets/body-motion/catalog.json")
REQUIRED.update(f"presets/body-motion/rw{i:03d}.bin" for i in range(366))
ALLOWED = re.compile(
    r"\.gitignore|\.github/FUNDING\.yml"
    r"|(?:LICENSES|mcp)/[A-Za-z0-9_-][\w.-]*\.(?:md|txt)"
    r"|static/files/[\w-]+\.woff2|docs/media/[\w-]+\.(?:gif|png|mp4)"
)
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|hf_)[A-Za-z0-9_]{20,}"
    r"|AKIA[A-Z0-9]{16}|https?://[^/\s:@]+:[^/\s@]+@"
    r"""|(?i:\b(?:api[_-]?key|password|access[_-]?token|client[_-]?secret)['"]?\s*[:=]\s*['"][^'"\r\n]{8,}['"])"""
)


def check(root):
    errors, seen = [], set()
    assets = {folder: [] for folder in ASSETS}
    pending = [root]
    while pending:
        for path in pending.pop().iterdir():
            name = path.relative_to(root).as_posix()
            if name == ".git" and root == Path(__file__).resolve().parents[1]:
                continue
            if path.is_symlink() or path.is_junction():
                errors.append(f"link or junction: {name}")
                continue
            if path.is_dir():
                pending.append(path)
                continue
            if not path.is_file() or not (name in REQUIRED or ALLOWED.fullmatch(name)):
                errors.append(f"unexpected file: {name}")
                continue
            seen.add(name)
            folder = path.parent.relative_to(root).as_posix()
            data = path.read_bytes()
            if folder in ASSETS and name not in PINNED:
                assets[folder].append((name, sha256(data).hexdigest()))
                continue
            if name in BINARIES:
                if sha256(data).hexdigest() != BINARIES[name]:
                    errors.append(f"review changed binary asset: {name}")
                continue
            data = data.replace(b"\r\n", b"\n")
            if name in PINNED and sha256(data).hexdigest() != PINNED[name]:
                errors.append(f"review changed bundle or notice: {name}")
            if name == "docs/dependencies-notices.txt":
                # The first line is the Studio product title.
                body = data.partition(b"\n")[2]
                if sha256(body).hexdigest() != "28a0aa591ea951d134a6f243d6ad01399997229de4ad1abbdc212a544b6f65e8":
                    errors.append(f"review changed supplemental credits: {name}")
            try:
                source = data.decode("utf-8")
            except UnicodeDecodeError:
                errors.append(f"unexpected binary: {name}")
                continue
            if not source.strip() or "\0" in source or source.startswith("version https://git-lfs.github.com/"):
                errors.append(f"empty, binary or unresolved file: {name}")
            if SECRET.search(source):
                errors.append(f"possible credential: {name}")
    for folder, entries in assets.items():
        manifest = "".join(f"{digest}  {name}\n" for name, digest in sorted(entries))
        if sha256(manifest.encode()).hexdigest() != ASSETS[folder]:
            errors.append(f"review changed or missing assets: {folder}")
    errors.extend(f"missing: {path}" for path in sorted(REQUIRED - seen))
    return errors, len(seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="unpacked candidate directory")
    args = parser.parse_args()
    try:
        errors, count = check(args.root.resolve(strict=True))
    except OSError as exc:
        parser.error(str(exc))
    if errors:
        print("\n".join(sorted(errors)), file=sys.stderr)
        sys.exit(1)
    print(f"Source preflight passed for {count} files. Review rights and contents separately.")
