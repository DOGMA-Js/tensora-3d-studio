# TENSORA 3D Studio 1.2.0 by CHIEFLEE

[Download Studio ZIP](https://github.com/DOGMA-Js/tensora-3d-studio/archive/refs/heads/main.zip) · [Windows setup](#setup) · [한국어](README.ko.md)

Open **index.html** from the extracted folder for the interactive tour.

Create high-resolution 3D meshes from photos, pose the skeleton and animate facial expressions with [Google GNM](https://github.com/google/GNM). This independent project by CHIEFLEE is not affiliated with or endorsed by Google.

CHIEFLEE generated the reference images of fictional adults A, B and C using ChatGPT. The download includes [all 12 input images for example C](docs/media/example-c/photos.zip).

[![Examples A, B and C smiling, reacting and winking](docs/media/clean-expressions.gif)](docs/media/clean-expressions.mp4)

[Watch the facial expressions · 15 s · 1080p, 60 fps](docs/media/clean-expressions.mp4) · [Try the ten presets](#expression-presets)

At 00:10, all three characters perform the same short passage of tracked speech. We transferred facial movement from [Tears of Steel](https://www.youtube.com/watch?v=uyitxA-FExQ&t=383s) without including the original footage or audio. (CC) Blender Foundation | [mango.blender.org](https://mango.blender.org/sharing/) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). [How the demo was made](docs/dependencies.md#demo-media-inputs-and-exports).

[System requirements](docs/requirements.md) · [12-view guide and prompts](docs/photo-guide.md) · [AI editing](#ai-editing)

[Community license](LICENSE) · [Output rights](OUTPUT-LICENSE.md) · [Commercial licensing](COMMERCIAL.md) · [☕ Buy Me a Coffee](https://buymeacoffee.com/dogmajs)

Fit a textured 3D head or a full character from photos on your own computer. Inspect the surface and wireframe in the browser, then export geometry, a textured GLB or a rigged GLB for Blender. Studio runs on a local Python server.

| 360° runway walk | 360° run |
|:---:|:---:|
| [![Character C taking long crossover steps on the runway](docs/media/clean-walk.gif)](docs/media/clean-walk.mp4) | [![Example C running barefoot](docs/media/clean-run.gif)](docs/media/clean-run.mp4) |
| [Watch the walk · 9 s · 1080p, 120 fps](docs/media/clean-walk.mp4) | [Watch the run · 8 s · 1080p, 120 fps](docs/media/clean-run.mp4) |

The camera circles character C as she takes twelve long steps. Each foot lands just across the center line. The arms swing past the hips, the shoulders counterturn, and the head follows with a slight delay. For the run, we adapted Lumi’s stride and corrected the thigh surface as the knee lifts.

**A runway walk, from first step to turn**

[![AI-generated Google Flow runway reference beside character C, with facial motion, body landmarks and a side view of the stride](docs/media/tracked-walk.gif)](docs/media/tracked-walk.mp4)

[Compare the walk and smile · 8 s · 1080p, 60 fps](docs/media/tracked-walk.mp4) · [Orbit character C · 8 s · 1080p, 120 fps](docs/media/tracked-orbit.mp4)

Watch the smile form, then follow the footfalls in profile as the model turns. CHIEFLEE created the **AI-generated motion reference in Google Flow**. We used its timing and expressions to animate a fresh rig built from the twelve example C images.

We lengthened the steps and added hip rotation for a runway walk. Off-screen steps are estimates. The hands follow the arm swing without hand tracking. We produced these motion studies outside Studio. [Method and credits](docs/dependencies.md#demo-media-inputs-and-exports).

[![Body and face of character C. Reference image, clay mesh and textured result](docs/media/clean-pipeline.png)](docs/media/clean-pipeline.png)

**From twelve reference images to a rigged character**

We used eight full-body views and four head views of the same synthetic adult. The demo keeps the original backless design and dark fabric. After fitting, we cleaned up the garment edges and the soles and refined the shape of the bare feet. We left the face and body proportions unchanged. [Example C below](#reference-photos-and-3d-results) shows the original Studio output before those finishing touches.

| [![Finished character C rotating through 360 degrees](docs/media/clean-360.gif)](docs/media/clean-360.mp4) | [![Front, three-quarter, side and back views](docs/media/clean-views.png)](docs/media/clean-views.png) |
|:---:|:---:|
| [Watch the 360° turntable · MP4](docs/media/clean-360.mp4) | [Inspect four views](docs/media/clean-views.png) |

[![Rest pose, joint controls and pose from the rigged GLB](docs/media/clean-rig.png)](docs/media/clean-rig.png)

The full-body GLB contains 64 control joints, 24 helpers and 735 morph targets.

| Light mode | Dark mode |
|:---:|:---:|
| [![Studio in light mode](docs/media/clean-studio-light.png)](docs/media/clean-studio-light.png) | [![Studio in dark mode](docs/media/clean-studio-dark.png)](docs/media/clean-studio-dark.png) |

## More turntables

| A · Male | B · Female | C · Female |
|:---:|:---:|:---:|
| [![A · Male · 360°](docs/media/male-360.gif)](docs/media/male-360.mp4) | [![B · Female · 360°](docs/media/female-360.gif)](docs/media/female-360.mp4) | [![C · Female · 360°](docs/media/female-02-360.gif)](docs/media/female-02-360.mp4) |
| [MP4 · 8 s](docs/media/male-360.mp4) | [MP4 · 8 s](docs/media/female-360.mp4) | [MP4 · 8 s](docs/media/female-02-360.mp4) |

## Reference photos and 3D results

Each pair shows the front reference on the left and the textured mesh from that run on the right. Open either image for a larger view. All three subjects are synthetic adults.

| Example | Full body | Face |
|:---|:---:|:---:|
| **A · Male** | [![A · Male · body comparison](docs/media/male-body.png)](docs/media/male-body.png) | [![A · Male · face comparison](docs/media/male-face.png)](docs/media/male-face.png) |
| **B · Female** | [![B · Female · body comparison](docs/media/female-body.png)](docs/media/female-body.png) | [![B · Female · face comparison](docs/media/female-face.png)](docs/media/female-face.png) |
| **C · Female** | [![C · Female · body comparison](docs/media/female-02-body.png)](docs/media/female-02-body.png) | [![C · Female · face comparison](docs/media/female-02-face.png)](docs/media/female-02-face.png) |

The turntables rotate the saved meshes through 360°. Face comparisons use a close camera and preserve the mesh proportions. The viewer’s shadow relief is set to 53%. A and B use the newer profile fitting. C preserves an earlier fit with chest correction off. Differences around the ears, jaw, hands and clothing remain visible.

## Setup

On first launch, Studio loads all 12 photos of **example C**. Select **Create mesh** to try it, or **Clear example** to use your own photos.

### Start on Windows

**Required** · Windows x64, built-in Windows PowerShell 5.1 for automatic setup, internet access for the first installation and a WebGL 2 browser. You can start without installing Python or Git yourself.

1. Extract the **entire ZIP** to a private, writable folder. A short path such as `C:\TS` is recommended.
2. Double-click **`Start-TENSORA-3D-Studio.cmd`**. Review the [component notices](NOTICE) and press **Y** once to start the downloads.
3. Keep the window open through all five steps. During **[2/5]**, pip can take several minutes to install packages. The launcher shows elapsed time and new package records. It then checks all eight model files. Wait for **Studio is ready** and the local address. Studio opens in its own window without tabs or an address bar when it finds Aside, Microsoft Edge or Google Chrome in a standard Windows installation folder. Otherwise it uses your default browser. If no window opens, check the WebGL 2 default browser and run the launcher again. Double-click the same file to reopen Studio.
4. Select **Open Studio** on the welcome screen. The editor opens in the same window.

The launcher reuses 64-bit CPython 3.12 if available. Otherwise it downloads the official Python 3.12.10 Windows x64 ZIP from python.org, checks the archive’s SHA-256 and the executable’s digital signature, and installs Python in the selected setup folder under `runtime`. It creates `.venv` without administrator access or changes to your system `PATH`. It downloads the packages, a pinned Google GNM source archive verified by SHA-256 and eight model files (about 3.6 GB).

**Interrupted setup?** Run the launcher again and press **Y**. For a long or non-ASCII path, or if the existing Python environment cannot start, the launcher uses a short folder under `%LOCALAPPDATA%\TS3D`. It preserves the old environment and your projects. Check free space on the drive shown by the launcher. [Path troubleshooting](docs/requirements.md#setup-and-runtime)

**Recommended for one character** · An AVX2-capable x64 CPU with six or more logical processors, 16 GiB of RAM and 20 GiB of free disk space. Allow 32 GiB of RAM if you also run a 3D editor. The fitting processes peaked at about 9.4 GiB in one 12-view run. Fitting runs on the CPU without CUDA or a dedicated GPU. See [measurement details and storage estimates](docs/requirements.md).

### Manual setup

For these commands, install 64-bit CPython 3.12 with the `py` launcher separately. Open PowerShell in the folder containing `studio.py`. You do not need administrator access.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -I -B tools\install-packages.py
.\.venv\Scripts\python.exe setup_models.py
.\.venv\Scripts\python.exe setup_models.py --verify-only
.\Start-TENSORA-3D-Studio.cmd
```

The installer checks model file hashes and the head-to-body mapping. The repository contains no model weights. The verification command reads the local installation without downloading models.

- **Launcher** · The default address is [127.0.0.1:18462/welcome/](http://127.0.0.1:18462/welcome/). The separate preview configuration uses port `18468`. The legacy `Start-GNM-Studio.cmd` only calls `Start-TENSORA-3D-Studio.cmd` for older shortcuts. To run in the foreground, use the environment’s Python with `python studio.py --port 18462`.
- **Local session and lifetime** — The launcher opens a two-minute, one-use ticket protected by the current OS user's account. Neither the local address nor a cookie alone can reissue the request key. The current tab retains the key in session storage, including ordinary tab reloads. If a session expires, preserve unsaved edits and run the launcher to open a new window. Closing or sleeping browser windows does not stop the server; use **Stop server** in Settings when finished. For a foreground server, run `python studio.py --port 18462 --open` in a second console. Keep the installation in a private folder: same-user applications and administrators remain trusted.
- **Dependency pins** — Automatic and manual setup on Windows x64 CPython 3.12 use `constraints-win-cp312.txt`. The installer pins the LiteRT dependency `backports-strenum` to 1.2.8 for Python 3.12 compatibility. Run `python -I -B tools/check-windows-lock.py` offline to compare metadata and recorded hashes for 154 wheels. The installer does not enforce wheel hashes. Node builds use `npm ci`.
- **Existing installation** — set `GNM_HOME` to the parent of the `models` directory before setup and startup. The default is the Studio folder. Set `GNM_PYTHON` to the full path of a separate environment’s Python executable when using the Windows launcher.
- **Language** — English is the initial language. In **Settings**, choose 한국어, English, 日本語 or 简体中文. Language and theme preferences are saved in the browser.

## Make a model

1. Choose **Face** for a front portrait with up to three matching views. Choose **Body + Head** for eight T-pose views and four head close-ups. The [photo guide](docs/photo-guide.md) includes filenames, angles and copyable prompts. Choose **Load ZIP** or drop the 12-photo ZIP into Studio without extracting it.
2. Check the subject, pose and left/right assignment. In 02 the nose points to screen left. In 06 it points to screen right. Keep the face close-ups consistent with the full-body front view.
3. Generate the mesh. Inspect it from several angles using texture, clay and wireframe views. Compare the automatic correction report, then adjust the profile choice and shape strength if needed. A setting of 100% uses the maximum fitted change and cannot guarantee an exact likeness.
4. Save **OBJ** for geometry, **GLB** for the textured mesh or **rigged GLB** for joints and expression targets. A tested full-character export retained 88 joints and 735 morph targets.

**Blender · Studio Look** saves a rigged .blend with packed textures, camera-relative materials and the current shadow relief setting. A local Blender installation runs in the background for this option only. Tested on Blender 5.2.6. Set TENSORA_BLENDER to the absolute executable path before launch for a portable installation. The project and a ZIP with attribution are saved in exports.

**Unity · Blender** saves a separate ZIP of [Blender](integrations/blender/README.md) and [Unity](integrations/unity/README.md) tools for existing GLBs. Restore the original materials to use scene lighting. Unity integration awaits in-editor verification.

**Delivering a rig** · In `exports/`, each new rigged GLB has a matching ZIP with the same base name. Send the ZIP to your client. It includes the identical GLB, `NOTICE.txt`, the Apache 2.0 license and the MIT notice for Salvador Medina’s mesh material. Before sharing, inspect the embedded textures and confirm you can share the images and likenesses. See [output rights](OUTPUT-LICENSE.md).

The body fit uses the GNM body template and Studio’s silhouette and texture processing. It estimates obscured surfaces. Perspective, inconsistent reference images, loose clothing and shadows can cause visible seams or distortions. Treat dimensions as estimates.

### Generation and sculpting tools

Use **Create mesh** for ear contours, automatic pointed ears and underarm shadow protection. Enable photo matching in **Settings → Lab → Sculpt**. Compare texture lighting at the upper left of the viewer without changing the saved model.

**Sculpt** contains hand and foot presets, Shape Atlas V5, local texture repair, body de-lighting and the symmetry guide. On a completed Body + Head job, select hands and feet independently to preview changes. Turn off shape for texture-only changes. Save a copy to keep the original. Set defaults for future jobs under **Sculpt → New model settings**.

### Apply preset textures

Under **Create mesh**, expand **Preset textures** to switch all three areas on or off or select arm surfaces, inner legs and crown separately. All three start enabled. Preferences are saved in this browser for future jobs. **Regenerate from these photos** creates a new result and keeps the old one in History.

New meshes place the photo layer above the preset layer. Clear areas keep their photographed colors. The underlay shows through where the subject is hidden or the camera samples the background. When the photos cannot resolve individual fingers or toes, the selected limb presets supply detail.

Body + Head uses smooth detail from synthetic reference plates with locally matched skin tone. The inner legs use a vein-free skin swatch. The crown adds the subtle grain of a close-shaved scalp. Only the crown applies in Face mode. Geometry stays the same.

**Skin gradient** adjusts the color variation on the selected areas and any active hand or foot presets. It starts at 70%. After projecting the photos, Studio measures local skin color, brightness and contrast from well-observed areas. It estimates directional lighting and excludes strong shadows and glare before matching nearby presets. Hidden skin is an estimate and some shadows may remain. Regions with insufficient evidence use the previous correction. Setting it to 0% disables the gradient while keeping photos on top. Hands and feet set to Keep photos receive no gradient. Turning off Apply preset textures disables the gradient and keeps the separate hand, foot and Blend hidden skin settings.

### Blend hidden skin

New Body + Head jobs enable this option by default. Studio estimates missing detail from visible skin on the same limb and fades back to the source photos as coverage improves. It targets the shoulders, tops and undersides of the arms, inner thighs and inner calves. It leaves the feet, hand and foot presets, and mesh geometry unchanged.

History restores the previous setting. To update a result, enable **Blend hidden skin** and generate again. If clothing or a pattern is mistaken for skin, turn this option off and compare.

### Hand and foot presets

In Body + Head mode, choose Original, Male or Female separately for hands and feet under **Create mesh → Hand & foot presets**. Generate the model to apply your choices. Original is the default. Clear **Apply preset shape too** to change only the textures. Previous jobs remain available in History.

The presets use eight synthetic hand views and six foot views per adult reference. They adapt to each wrist and ankle without extra input photos. The optional sculpt preserves the native topology and rig, including the shared toe-base joint on each foot. These are generic references rather than individual scans. Use Texture view and GLB export to see the nail and skin details.

## Expression presets

[![Ten expression presets on character C](docs/media/expression-presets.png)](docs/media/expression-presets.png)

1. Open a finished head or full character. Choose **Rigging → Expression** and select a preset.
2. Adjust **Intensity** from 0 to 100%. Each choice replaces the 383 expression values and keeps body shape and joint rotations. Choose **Neutral** to clear the expression. Editing an individual expression channel switches the selector to **Custom**.
3. In addition to 10 basics, there are 8 picks and 82 experimental combinations. The percentage beside an E number is the strength used to build that preset. At 100% intensity you get the original combination. Reduce intensity if the eyelids overlap on presets marked ⚠.
4. Choose **Expression motion**, preview with **Play**, then choose **Save rigged GLB**. The default stores a static pose and expression. **Current expression** moves from neutral to your expression and back in two seconds. **Basics + picks** previews all 18 in sequence and saves them as separate clips.
5. **Demo** follows the 15-second expression sequence from example C. **Speech** contains 2.25 seconds of facial motion. Keep the [credit](docs/dependencies.md#demo-media-inputs-and-exports) in the ZIP's NOTICE.txt when sharing either. Audio, head turns, gaze, walking and running are excluded. Select a clip in a viewer that supports morph target animation. With motion selected, **GLB** also saves a rigged GLB. **Blender · Studio Look** saves materials and facial actions in the .blend file. Play the timeline and switch clips in the NLA Editor. **OBJ** bundles the original static model.obj with an animated GLB in a ZIP. Clear motion to restore the usual export options.

**In Blender** · Extract the ZIP if needed, then choose **File → Import → glTF 2.0** and select the rigged GLB. Select a mesh and open **Object Data Properties → Shape Keys** to adjust its expression values. For a split head, check the eye, cornea and mouth meshes separately. To change one of the [ten presets](presets/expressions.json), select it in Studio and save a new rigged GLB. No Blender add-on is required.

The library contains ten poses. Try a lower intensity if the eyelids or upper teeth look too prominent on a particular character.

**Optional morph normals** — Choose **Rigged GLB · morph normals** to include NORMAL deltas for all expression and shape morphs. The existing standard rigged GLB and Blender Studio Look keep their lightweight behavior. A synthetic full-body-scale benchmark (37,249 native vertices, 73,728 triangles, 735 morphs) increased from approximately 153 MiB of source BIN to a 305 MiB enhanced portable GLB; generation and streaming took about 14.5 s on the cloud CPU, not a GNM/Windows runtime measurement. Combined morph weights and skinning follow glTF's additive approximation; importer support varies. Blender 4.3.2 imported the synthetic enhanced GLB's rig and shape keys but does not directly consume morph NORMAL channels in that importer.

## Privacy and local storage

Use a trusted single-user computer. The server listens on loopback and checks the browser session, request key and origin. The private OS-user launcher ticket is required to establish a new browser session. Same-user programs and administrators remain trusted. Keep the port private and avoid shared or cloud-synced working folders.

Fitting, local corrections and the 3D viewer work locally after setup. Studio retains photos, meshes and any review reports in `jobs/`. Saved files go to `exports/`. Keep these folders, `logs/`, temporary files and model caches out of commits and support attachments. Distribute a clean copy of the source. Only use and share images you have permission to process.

## AI editing

With an MCP client, you can ask an assistant to reshape a finished model and inspect the result. Install Node.js 24.2+ and use an MCP client that supports stdio. Open **AI edit → Set up MCP → Copy settings for this PC**. Paste the copied JSON into your client's MCP settings. Merge the `gnm-studio` entry if you already have other servers.

Studio uses the location of the running copy and its current port. Copy again if you move the folder or change the port. The settings may include your computer username. Keep them private. If the browser blocks copying, choose **Show and select settings**, copy the selected JSON manually, then hide it.

Studio looks for Node.js on its executable search path. If it cannot find it, the client must be able to run `node`. For a portable runtime, set `GNM_NODE` to the absolute path of a local Node.js executable before starting Studio. Copying the settings does not grant access to a job.

1. Restart the client and open a finished model. In **AI edit → Edit a copy**, copy the request. Append a short instruction like the one below and send it to your assistant.
2. Check the job and match the six-digit code within two minutes. Choose **Allow edits on copies**. Choose **Review only** to withhold editing permission. Sharing input thumbnails is a separate opt-in.
3. Keep Studio open. Each edit creates a new entry in **History**. Switch between **Previous mesh** and **Edited mesh** to compare, then export the version you prefer. To undo a change, open the previous entry in History.

> Bring the nose tip forward about 2 mm and shorten the chin slightly. Leave the rest alone. Compare the front and profile views.

The grant covers the selected job and its new revisions for up to 15 minutes. The client receives rendered views, selected measurements and correction settings. Edits do not extend the timer. Revoke access at any time. Submitting a report also ends the grant. See the [control reference and example MCP calls](docs/mesh-editing.md).

Faces may be recognizable. An external AI provider may receive and retain approved images and measurements. Revoking access stops future requests and cannot recall data already received. Review the receiving service’s terms first.

## Development and credits

The viewer and optional MCP server are prebuilt. To rebuild them after changing their sources, run `npm ci` and `npm run build` with Node.js 24. The application uses Python for inference.

TENSORA 3D Studio is created and maintained by **[DOGMA-Js](https://github.com/DOGMA-Js)** (CHIEFLEE) and is independent of Google. The examples show individual runs and do not measure accuracy.

## Contributors

### [JS190-prog](https://github.com/JS190-prog)

**Facial Reconstruction & Texture Enhancement**

- Camera distance-aware perspective correction
- Multi-view facial geometry reconstruction
- Photometric consistency and texture seam reduction
- Neck pose correction and corneal material refinement

Our sincere thanks to JS190-prog for generously sharing their research and implementation, advancing the facial reconstruction capabilities of TENSORA 3D Studio.

## License and support

TENSORA 3D Studio is **source available** under the [TENSORA 3D Studio Community License v1.1](LICENSE). You can use and modify it for your own work, including at a company, and share free noncommercial forks with the required notices.

- **Selling your work.** You can sell models, deliver client projects and use your exports in paid games and films. Check [output rights](OUTPUT-LICENSE.md) for permissions and third-party materials.
- **Providing Studio to customers.** You need a [separate written agreement](COMMERCIAL.md) to distribute Studio commercially or let customers use its fitting, generation, editing or export features through a commercial product, service or API. This includes commercial free tiers, ad- or affiliate-funded generators, services used to gather sales leads or monetize user data, and copies or access bundled with paid training or membership. You can charge for teaching with your own demonstration.
- **Contributing.** We welcome [bug reports and suggestions](https://github.com/DOGMA-Js/tensora-3d-studio/issues). We review [external code contributions](CONTRIBUTING.md) only when the project maintainer has specifically requested them. See [CLA v1.2](CLA.md).

For a source release or offline package, follow the [distribution checklist](docs/distribution.md). See the [project notices](NOTICE), [third-party licenses](THIRD-PARTY-NOTICES.md) and [demo media terms](docs/dependencies.md#demo-media-inputs-and-exports). Google GNM and other dependencies keep their own licenses.

[☕ Support development on Buy Me a Coffee](https://buymeacoffee.com/dogmajs). Support is optional and grants no additional license rights.
