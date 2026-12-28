"""Read-only preflight for the TENSORA 3D Studio 1.0.1 source distribution."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import sys

# Pins use LF endings so Windows checkouts preserve the same review boundary.
PINNED = {
    "presets/demo-motion.json": "0d01b7168b5fa3975554f66381cc050add1b5721d6d303fdabd43f4101d77fc8",
    "presets/expressions.json": "59cc0bcec3acb5ad4046e5eabb591a4a7c46730f30c618bb872144122512753f",
    "engine/fit_one.py": "224eee76f380280241c8fe3c80b7cbd142c957e0d77b05a3c5c8628db9fc625d",
    "mcp/server.mjs": "77be951010f5728126590b34319d9ce5aef7052dcde4af03bf5f26db6a7c98f7",
    "mcp/NOTICES.txt": "015fc785485b7055d41fa4d923b84715e9a99e6cff40b81364e8fce0a06a2841",
    "static/viewport/index.js": "a8614c0d8c79d69910a4bd6079312f288e6bd0005df936614a9fc71457709ab4",
    "static/Lucide-LICENSE": "b495047bd93a9b06913511076f504daba17d5bbeb3e0650f3bb53a4220329c57",
    "static/files/Noto-LICENSE": "18aabf190848725e2576eefb5c29ba06aac1029d02132252a7f312eac2e50cf3",
    "static/files/Manrope-LICENSE": "638bcd49dc65d44e9b7c427147ace7929dce7f1b51ea36c841c00c1fd500df21",
    "LICENSES/Humanoit-MIT.txt": "9383f48cce69ddbcb58f54a24a61bb4b6a9602b239a4b60c7ef98a276a7b7a5e",
    "LICENSES/Apache-2.0.txt": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
}
# SHA-256 over sorted "<file sha256>  <relative POSIX path>\n" lines.
ASSETS = {
    "static/lab-examples": "d7e5e138213749048ebb24882e4423c2159cf4a8a71e0e3b0513b50b16bc4759",
    "presets/body-motion": "8ff5529da7bfdbbe8a2421d880c637b579e88bbcc0de1a759bd4bf24efe9ce64",
    "docs/media/example-c": "4446836b1fccfced223859c370f79781a90d905c7624016bc2ebbb314280fe43",
    "static/files": "ec159e3eecb7edaf6315aa0ba174deae9eb9e1abd1b6efa8f3b08b6c7aea97f1",
    "docs/media": "2d2561bcee5610f5ec92f9043e8d8ebfb1770b53b2575358fb08aa66e2f9853e",
}
BINARIES = {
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
    "engine": """body.py body_auto.py body_silhouettes.py body_views.py chest.py combined.py glute.py
        arm_curve.py body_camera.py body_guard.py body_pose_guard.py body_projection.py chest_profile.py
        shoulder_profile.py upper_atlas.py upper_contours.py waistband.py
        ear_detail.py face.py face_auto.py face_outline.py face_texture.py face_views.py hair_v10.py
        identity.py mesh_edit.py region.py sculpt_detail.py photo_hull.py ear_trace.py ear_projection.py photo_reproject.py portrait.py portrait_surface.py profile_lips.py
        profile_symmetry.py rig.py rig_delivery.py expression_motion.py studio_look.py runtime.py side_tracks.py skin_base.py photo_skin.py photo_layer.py texture_transfer.py limb_texture.py forefoot.py surface_detail.py toe_caps.py t_face.py
        alar_fit.py body_ear_detail.py body_head_camera.py body_portrait.py body_portrait_surface.py
        body_posture.py body_skull.py bridge_fit.py dental_shading.py ear_fit.py
        expression_fit.py eyelid_contact.py eyelid_fit.py face_detail.py feature_fit.py
        front_color.py jaw_fair.py jaw_fit.py lip_curve.py lip_fit.py
        mandible.py neck_pose.py nose_fit.py nostril_fit.py nostril_texture.py
        oral_alignment.py oral_atlas.py oral_clearance.py oral_contact.py photo_camera.py
        photo_contours.py profile_color.py profile_light.py rear_profile.py skull_guard.py
        skull_mask.py""",
    "integrations/blender": "README.md tensora_look.py make_scene.py",
    "integrations/unity": "README.md TensoraStudio.shader Editor/TensoraStudioLook.cs",
    "launcher_app": "__init__.py README.md updater.py startup.py startup-errors.json",
    "src/viewport": "ambient.js body-contact.js heel-shoes.js pocket-fit.js finish.js model.js rig.js sculpt.js region.js viewer.js photo-hull.js",
    "static": """body-motion.js motion-panel.js motion-panel.css app.js connect.js combined.js fonts.css i18n.js icons.js index.html inspector.js mark.svg
        photo-guide.css photo-guide.js photo-zip.js region-ui.js region.css photo-hull.css photo-hull.js review-text.js review.css rig-ui.js sculpt-ui.js sculpt-live.js sculpt-icons.js sculpt.css style.css theme.js ui-motion.js lab.js workbench.css workbench.js""",
    "tests": """__init__.py test_body_camera.py test_upper_contours.py test_body_motion.py test_body_motion.mjs test_updater.py test_sculpt.py test_region.py test_sculpt_detail.py test_sculpt_live.mjs test_photo_hull.py test_local_session.py test_pipeline_integrity.py test_review_sources.py test_dependency_pins.py test_rig_normals.mjs test_connection_ui.mjs test_rig_export_ui.mjs test_rig_morph_export.py test_workbench_ui.mjs test_ui_motion.mjs test_lab.mjs test_hair_v10.py test_hair_v10_lab.mjs test_surface_detail.py test_limb_texture.py test_skin_base.py test_photo_skin.py test_photo_layer.py test_texture_transfer.py test_toe_caps.py test_reference_prompts.mjs
        photo_cornea.test.mjs hair_shader.test.mjs profile_light.test.mjs test_body_posture.py test_body_skull.py test_bridge_fit.py
        test_ear_fit.py test_eyelid_contact.py test_eyelid_fit.py test_feature_fit.py test_lip_curve.py
        test_lip_fit.py test_nose_fit.py test_oral_alignment.py test_oral_atlas.py test_oral_clearance.py
        test_oral_contact.py test_shared_portrait.py""",
}.items():
    REQUIRED.update(f"{folder}/{name}" for name in names.split())
# Only the paired renders are shipped, never the underlying job folders or reference photos.
LAB_EXAMPLES = (
    "autoEars axillaGuard bustTopo deferEars earTrace guide "
    "hairV10 humanDelight light limbs photoDepth region"
).split()
for name in LAB_EXAMPLES:
    REQUIRED.add(f"static/lab-examples/{name}-0.jpg")
    extension = "png" if name == "bustTopo" else "jpg"
    REQUIRED.add(f"static/lab-examples/{name}-1.{extension}")
REQUIRED.add("presets/body-motion/catalog.json")
REQUIRED.update(f"presets/body-motion/rw{i:03d}.bin" for i in range(365))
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
