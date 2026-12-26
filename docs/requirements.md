# TENSORA 3D Studio system requirements

[한국어](requirements.ko.md) · [Installation](../README.md#setup) · [Photo guide](photo-guide.md)

## Required for the Windows ZIP

- **System** · Windows x64 with built-in Windows PowerShell 5.1 for automatic setup. Other operating systems and CPU architectures have not been validated.
- **Folder** · Use a private, writable folder. Automatic setup can use a separate short path for Python. For manual installation, use only ASCII characters throughout the virtual environment path so LiteRT 2.5.0 can load.
- **Connection** · First setup needs internet access to download packages, Google GNM source, eight model files (about 3.6 GB) and Python if needed. Fitting and viewing can then run offline.
- **Viewer** · Use a WebGL 2 browser and compatible graphics driver. Allow JavaScript, first-party cookies and connections to `127.0.0.1`.

## Planning for one full character

| Component | Recommendation | Basis |
| --- | --- | --- |
| CPU | x86-64 with AVX2 and at least 6 logical processors | The fitting workers use the CPU. A test run completed with the process tree limited to 6 logical processors. Older processors may lack instructions used by the Python packages. |
| System memory | 16 GiB for one job, 32 GiB if you also run a 3D editor | The server and workers reached about 9.4 GiB in one test. Leave room for Windows, the browser and other applications. |
| Storage | Start with 20 GiB free, preferably on an SSD | Allow for the Python environment, model files, download caches, temporary files and saved work. Keep additional space for each character and export. |
| Graphics | A browser and graphics driver that can run WebGL 2 | The interactive viewer uses WebGL 2. CPU fitting does not require a dedicated GPU, CUDA or a specific amount of video memory. |

These are planning estimates. The lowest usable CPU, RAM and video memory have not been established.

## Setup and runtime

- **Automatic setup** · Double-click `Start-TENSORA-3D-Studio.cmd` and press **Y** once. Studio reuses 64-bit CPython 3.12 or installs Python 3.12.10 in `runtime` after checking the official python.org Windows x64 ZIP’s SHA-256 and the executable’s digital signature. It sets up `.venv` without administrator access or system `PATH` changes. The [pinned dependencies](../requirements.txt) include a SHA-256-verified Google GNM archive, so Git is unnecessary. Studio opens in your default browser. Run the same file next time.
- **Long paths and moved folders** · If the old Python environment cannot start, the launcher keeps it and prepares another one. For setup paths longer than 60 characters or containing non-ASCII characters, it puts the Python environment and setup cache under `%LOCALAPPDATA%\TS3D`. The installer shows the actual location. By default models, projects and exports stay in the Studio folder.
- **Retry** · Run the same launcher and press **Y**. If the Windows user profile path is also too long or contains non-ASCII characters, extract the original ZIP to a new short ASCII path such as `C:\TS`. Do not copy an old `.venv` into the new folder. Extremely long paths may prevent Windows from extracting the ZIP itself.
- **Manual setup** · Install 64-bit CPython 3.12 and the `py` launcher separately for the [manual commands](../README.md#manual-setup). Run `python setup_models.py --verify-only` in the environment to check the local models.
- **Free space during use** · Studio checks for at least 2 GiB free on the jobs drive for a new fit, 512 MiB on that drive for an approved MCP edit and 600 MiB on the temporary drive for a new rig. These checks do not cover installation space.
- **Optional tools.** The MCP integration uses Node.js 24.2 or newer and an MCP client that supports stdio. The viewer ships prebuilt. You can generate and export models without Node.js, an AI client or Blender.

## What one run used

An empty workspace received eight body views and four head views, all synthetic 1,254 × 1,254 PNGs. Studio computed a fresh fit and exported a textured GLB and a rigged GLB with 88 joints and 735 morph targets.

These measurements predate the portable rig export and its [companion ZIP](distribution.md#delivering-a-rigged-model). The rig file size can differ in this build. Allow extra disk space for the ZIP alongside the GLB.

| Measurement | Observed size |
| --- | ---: |
| Python environment from a separate offline install | 2.35 GiB |
| Eight verified model files | 3.38 GiB |
| Saved job including the input copies | 37.4 MiB |
| Textured GLB export | 9.7 MiB |
| Rigged GLB export | 131.0 MiB |
| Job and both exports retained after exit | 178.1 MiB |
| Job, exports and temporary files during the run, sampled peak | 309.1 MiB |

File sizes are logical totals. The installation figures exclude the base Python interpreter, Studio source and download caches. Cache files can occupy space on a different drive. Image size and the number of saved jobs and exports affect storage use.

The server and its child processes were sampled about every 0.2 seconds. Their combined Windows working set peaked at **9.38 GiB**. This excludes the browser and operating system. Shared pages can be counted more than once and brief peaks can fall between samples. The test measured one workload and does not predict completion time.

Optional **Rigged GLB · morph normals** requires extra temporary, export and ZIP space. A synthetic full-body-scale benchmark with 37,249 native vertices, 73,728 triangles and 735 morphs measured 152.89 MiB source BIN → 305.45 MiB enhanced GLB, 14.54 s streaming and about 53 MiB peak process RSS (not including real GNM fitting, Blender or Windows runtime). This does not replace the 16 GiB RAM / 20 GiB storage recommendation.
