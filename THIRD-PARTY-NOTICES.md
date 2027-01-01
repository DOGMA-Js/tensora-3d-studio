# Third-party notices

TENSORA 3D Studio is independent of Google. The [TENSORA 3D Studio Community License](LICENSE) applies to the project's own work. The terms below continue to govern their respective components, including when the components appear in a compiled file. Preserve the [copyright notices](NOTICE) and all applicable license texts when sharing a copy.

## In this repository

| Component | Terms and notices included here |
| --- | --- |
| [Google GNM single-image fitter](engine/fit_one.py), including the changes described in its header | [Apache License 2.0](LICENSES/Apache-2.0.txt) and [Google notice](NOTICE). This file stays under Apache 2.0. |
| Three.js and viewer helpers | MIT notice at the start of [the viewer](static/viewport/index.js) and [supplemental credits](docs/dependencies-notices.txt) |
| MCP bundle dependencies | [MIT, ISC, BSD-3-Clause and CC BY-SA notices](mcp/NOTICES.txt), [Zod credits and other notices](docs/dependencies-notices.txt) and [Apache 2.0](LICENSES/Apache-2.0.txt) for the credited mapOnSchema material |
| Lucide and Feather icons | [ISC and MIT](static/Lucide-LICENSE) and [earlier credits](docs/dependencies-notices.txt) |
| Manrope and Noto Sans KR font files | SIL Open Font License 1.1 for [Manrope](static/files/Manrope-LICENSE) and [Noto Sans KR](static/files/Noto-LICENSE) |
| [TENSORA Rig through A13](NOTICE), including the embedded V2.7.4 CPU solver, A12-F and the listed viewer modules | [MIT License](engine/tensora_rig/LICENSE) for the original TENSORA Rig contributions. Google GNM Body v4 material in the seven A12-F tables retains [Apache 2.0](LICENSES/Apache-2.0.txt). See [attribution, changes and file list](NOTICE). |

The [component guide](docs/dependencies.md) identifies the affected snippets, authors, source links and share-alike requirements. Check the [JavaScript inventory](docs/dependencies-node.md) when rebuilding. Separately licensed material remains available on its own terms. The Community License's commercial restrictions do not apply to those components.

### Optional MCP bridge

The main application can run without the Node.js bridge. Keep the [MCP credits](mcp/NOTICES.txt), [additional notices](docs/dependencies-notices.txt) and [Apache text](LICENSES/Apache-2.0.txt) with any copy of the bundle. Its packaging does not decide the legal scope of ShareAlike. Before modifying or redistributing covered validators, review the actual changes under [CC BY-SA 2.5 §4](https://creativecommons.org/licenses/by-sa/2.5/legalcode.en#s4) and [CC BY-SA 3.0 §4](https://creativecommons.org/licenses/by-sa/3.0/legalcode.en#s4). Keep attribution, the applicable license URI, change notices and compatible terms for adaptations. If a future commercial build needs incompatible terms, omit the optional bridge or replace affected code with an independently implemented or compatibly licensed alternative and verify the rebuilt bundle.

## Installed or downloaded separately

The [Python inventory](docs/dependencies-python.md) covers the reference environment. The Google GNM, GMR and GLR model files come from the [pinned model repositories](docs/dependencies.md#model-files). Their terms and the licenses of installed runtimes and dependencies remain in effect. Packaging a complete environment requires reviewing the actual files being shipped.

Google GNM includes tongue animation mesh material credited to Salvador Medina. If a distributed asset contains a copy or substantial portion of that component, include its [MIT copyright and permission notice](docs/dependencies-notices.txt). See [output rights](OUTPUT-LICENSE.md) and the [demo and input notes](docs/dependencies.md#demo-media-inputs-and-exports) before sharing models or reusing examples.

## Expression demo

The speech movement in [the facial animation](docs/media/clean-expressions.mp4) was adapted from [Tears of Steel](https://www.youtube.com/watch?v=uyitxA-FExQ&t=383s), (CC) Blender Foundation | [mango.blender.org](https://mango.blender.org/sharing/), licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). See the [motion study and preset credits](docs/dependencies.md#demo-media-inputs-and-exports) for the changes and the separate source of the static expressions. The same adapted movement is included in `presets/demo-motion.json` and in the optional Demo and Speech clips. Keep the Tears of Steel credit in the exported NOTICE.txt with either clip.

We tracked facial movement across 55 frames, smoothed and adjusted the values, and applied them to three synthetic characters. The demo includes no footage or audio from the film. Blender Foundation does not sponsor or endorse this project.

## Synthetic reference images

CHIEFLEE generated the adult characters A, B and C with ChatGPT. This includes the [12 example C inputs](docs/media/example-c/photos.zip). See [reference terms and credits](docs/dependencies.md#demo-media-inputs-and-exports). These examples do not imply endorsement by the service provider.

## Walking comparison

CHIEFLEE generated the fictional runway reference with [Google Flow](https://labs.google/flow/about). The [comparison](docs/media/tracked-walk.mp4) and [animated preview](docs/media/tracked-walk.gif) label the edited reference as AI-generated. The [orbit](docs/media/tracked-orbit.mp4) shows character C with motion derived from that reference. See the [demo credits](docs/dependencies.md#demo-media-inputs-and-exports).

## Humanoit

The fitted nail and toe assets in `presets/limbs` were prepared with Studio's local sculpting tools, which adapt corrective and nail-bed routines from Humanoit revision `7c9c8984a696cb7cc65d9bc0a5bf421b79cc6da4`. Copyright (c) 2026 Avetis Zakharyan and Humanoit contributors. See [the MIT notice](LICENSES/Humanoit-MIT.txt).
