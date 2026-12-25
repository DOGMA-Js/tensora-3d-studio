# TENSORA 3D Studio 1.0.1 distribution checklist

## Product identity and release approval

- [ ] Identify the local edition as **TENSORA 3D Studio by CHIEFLEE**. Credit Google GNM as a dependency. Do not imply sponsorship or use Google branding as the product identity.
- [ ] For a paid service or plug-in, review independent naming, trademark clearance and third-party notices before launch. A commercial software license alone grants no Google trademark rights.
- [ ] Review the exact release with counsel. Check the licensor's identity, chain of title, consumer protections, choice of court and ShareAlike scope. Keep personal details in private records.
- [ ] Confirm the reviewed release history contains only intended commits and references. Keep any historical repository private. Verify repository permissions, the [contribution policy](../CONTRIBUTING.md) and the maintainer's explicit release approval before making the source public.

## Source release

This release includes Studio source, the modified Google fitter, a prebuilt viewer, a separate optional MCP bundle, icons, fonts and demo media. The Windows launcher can fetch Python, packages, a verified GNM source archive and the [eight model files](dependencies.md#model-files) directly. Git is optional. Node.js is needed for the optional MCP server or a frontend rebuild. A mirror, wheel cache or download served by the distributor may itself be redistribution.

- [ ] Keep the [ten built-in expression presets](../presets/expressions.json) and verify that Studio can select a preset and save its values. The Studio Look scripts are optional. Verify that importing a rigged GLB still works without them. Test the exported GLB with Blender’s standard glTF importer and inspect the shape keys.
- [ ] From the extracted folder, open the root `index.html` in a browser. Check English and Korean, video playback, the result and theme selectors, the ZIP link and the license notices. Stage only the page and its static dependencies for any separate web deployment. Never serve an installed Studio folder as a website.
- [ ] Start with an empty history and confirm example C loads 8 body views and 4 head views. Check that no job starts until you select **Create mesh**. Test clearing the example, loading your own photos and reopening a saved project.
- [ ] Export the exact reviewed revision into an empty directory. Check the unpacked contents, including hidden files. From a trusted checkout, run `python tools/check-distribution.py PATH_TO_UNPACKED_ROOT` with Python 3.12 or newer. Use `.` only for an early working-tree check. Exclude Git metadata from the final archive.
- [ ] Resolve each nonzero exit before release. The local check reads files without running candidate code. It restricts paths, checks bundled assets and notices, and flags common credential patterns. It skips root Git metadata in a working tree. Review the full file list, changes, secrets and media rights separately. This check cannot detect every secret, prove rights or inspect history.
- [ ] Keep [NOTICE](../NOTICE), [third-party texts](../THIRD-PARTY-NOTICES.md), the Google modification header, viewer header, font and icon licenses, [supplemental credits](dependencies-notices.txt) and [MCP notices](../mcp/NOTICES.txt) with the files. After any rebuild, compare exact dependencies and changes before updating fingerprints. Record the revision, archive hash, check result and reviewer outside the archive.

## Delivering a rigged model

- [ ] Save a rigged GLB and reopen it to check the pose and expression. In a fresh directory, extract the matching ZIP and compare its GLB byte for byte with the saved file. Verify the source and change notices in `NOTICE.txt` and the full texts in `LICENSES/Apache-2.0.txt` and `LICENSES/MIT-Salvador-Medina.txt`.
- [ ] Inspect the embedded textures, confirm permission to share the inputs and likenesses, and check [output rights](../OUTPUT-LICENSE.md). Deliver the ZIP with the model and its notices. Keep private jobs and client exports out of the Studio source package.

## Optional MCP server

Keep [the server](../mcp/server.mjs) and its notices together as a separate optional component. Do not copy its validators into Studio core. The source check pins the reviewed bundle and credits. Preserve authors, source links, changes and license links for the covered snippets under [CC BY-SA 2.5 §4](https://creativecommons.org/licenses/by-sa/2.5/legalcode.en) and [3.0 §4](https://creativecommons.org/licenses/by-sa/3.0/legalcode.en).

For a commercial bundle, review any modification or integration before shipping. Identify adaptations and their scope, keep the required credits, apply an allowed share-alike license to covered adaptations and exclude them from conflicting contract or technical restrictions. Separate packaging alone cannot settle the scope of share-alike. If the terms cannot be met, omit the optional component and its imports, obtain permission or use an independently licensed replacement. Recheck the resulting artifact and notices. A Studio commercial agreement cannot waive third-party terms.

## Offline installers and container images

A separate review is required for an EXE, Docker image, preinstalled runtime or offline cache. The source check does not approve these formats.

- [ ] Start with a minimal tested runtime. Omit JupyterLab, Notebook and development tools when unused and verify startup, fitting and export after removal. Inventory each target OS, CPU, wheel, DLL, base image and image layer, including files deleted in later layers. Record versions, hashes, build options, modifications and source revisions. Exclude credentials, local jobs, exports and model caches.
- [ ] For each shipped component, collect the actual license, notices and applicable source or valid source-access instructions in `licenses-bundle/`. Use the [wheel and asset checklist](dependencies.md#before-redistributing-a-runtime) and [reference inventory](dependencies-python.md) as leads. Include the matching source, patches and build details when required. Verify recipient access from a clean machine.
- [ ] For OpenCV, check the exact [FFmpeg build](https://ffmpeg.org/legal.html) and flags, including GPL and nonfree options. For an [LGPL 2.1](https://spdx.org/licenses/LGPL-2.1-only.html) DLL, document matching source delivery, test compatible replacement and preserve applicable modification and debugging rights. Resolve static linking or different license terms separately.
- [ ] Check [MPL 2.0 §§3.1–3.3](https://www.mozilla.org/en-US/MPL/2.0/) for covered files in certifi, fqdn, tqdm and the ZeroMQ library shipped with some pyzmq wheels. Preserve tqdm’s MIT notices too. Check the GCC runtime exception for NumPy and SciPy builds, TensorFlow notices, Pillow codecs and Matplotlib fonts. If keeping notebook assets, review elkjs under [EPL 2.0 §3](https://www.eclipse.org/org/documents/epl-2.0/EPL-2.0.txt), Font Awesome and DOMPurify separately.
- [ ] Verify notices and source access against the delivered installer or pulled image. Record the final artifact digest and resolve outstanding license questions before release. This checklist is a packaging aid. Applicable license texts and the files actually distributed determine obligations.

## Studio appearance review (local candidate)

Use the standard textured or rigged GLB with the optional Blender or Unity tools in integrations/. Both use camera-relative studio lighting, an orthographic comparison view, sRGB base color at source resolution and a 0–1 shadow relief control (default 0), matching src/viewport/finish.js. Do not change the installed scene, project-wide quality, or original files automatically. Make tools explicitly invoked and reversible. Standard GLB and rig bundle contents remain backwards compatible. The optional Blender export runs a trusted local Blender in a separate background process. Confirm session, output scope, packed images, camera framing, shape keys, notice bundle and restoration before release. Compare using the same source, pose and frame. Preserve non-studio materials, joints and morphs. Test generated models on an isolated copy before release.
