# Python dependency inventory

[Component guide](dependencies.md) · [JavaScript inventory](dependencies-node.md) · [Installation requirements](../requirements.txt)

The Windows x64 reference install resolved **155 distributions** on CPython 3.12.14. It used an empty virtual environment, cached wheels and an archive of the pinned Google commit. All 155 package versions also matched the environment used to run Studio. The 13 top-level requirements are pinned. The 142 transitive versions below describe that installation and can change on a fresh install. None of these distributions ships as a wheel or installed environment in this repository.

Names are normalized for package lookup. Links point to the corresponding PyPI version or source revision. Terms are drawn from distribution metadata and license files. A plus sign separates distinct components. AND and OR preserve the package's declared combination or choice. The table identifies package-level terms. Some wheels carry further licenses for native libraries, fonts, data or JavaScript. See [redistribution checks](dependencies.md#before-redistributing-a-runtime).

## Direct requirements

| Distribution | Version | License or terms |
| --- | --- | --- |
| [ai-edge-litert](https://pypi.org/project/ai-edge-litert/2.5.0/) | 2.5.0 | Apache-2.0 |
| [chex](https://pypi.org/project/chex/0.1.92/) | 0.1.92 | Apache-2.0 |
| [google-gnm](https://github.com/google/GNM/tree/69a73d4e70c0daacdb2af9e71cc8e52260868781) | 3.0.0 | Apache-2.0 + [MIT for the tongue animation meshes](dependencies-notices.txt) |
| [huggingface-hub](https://pypi.org/project/huggingface-hub/2.8.0/) | 2.8.0 | Apache-2.0 |
| [jax](https://pypi.org/project/jax/0.12.2/) | 0.12.2 | Apache-2.0 |
| [jaxlib](https://pypi.org/project/jaxlib/0.12.2/) | 0.12.2 | Apache-2.0 |
| [numpy](https://pypi.org/project/numpy/2.5.5/) | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| [opencv-python](https://pypi.org/project/opencv-python/5.1.0.95/) | 5.1.0.95 | MIT (packaging) + Apache-2.0 (OpenCV) |
| [optax](https://pypi.org/project/optax/0.2.9/) | 0.2.9 | Apache-2.0 |
| [pillow](https://pypi.org/project/pillow/13.0.0/) | 13.0.0 | MIT-CMU |
| [scipy](https://pypi.org/project/scipy/1.18.1/) | 1.18.1 | BSD-3-Clause |
| [tensorflow](https://pypi.org/project/tensorflow/2.22.0/) | 2.22.0 | Apache-2.0 |
| [trimesh](https://pypi.org/project/trimesh/5.2.6/) | 5.2.6 | MIT |

The `predict` extra is enabled for `google-gnm`. Its package version is 3.0.0. The separately downloaded model family uses version 4. The Hugging Face client is a direct requirement for the installer.

## Transitive requirements

The last column lists installed packages that declared each active requirement, including platform markers and enabled extras. It describes installation dependencies, not a list of modules executed for each job.

| Distribution | Version | License or terms | Required by |
| --- | --- | --- | --- |
| [absl-py](https://pypi.org/project/absl-py/2.5.1/) | 2.5.1 | Apache-2.0 | chex, google-gnm, keras, optax, tensorflow |
| [anyio](https://pypi.org/project/anyio/4.16.0/) | 4.16.0 | MIT | httpx2, jupyter-server |
| [argon2-cffi](https://pypi.org/project/argon2-cffi/25.1.0/) | 25.1.0 | MIT | jupyter-server |
| [argon2-cffi-bindings](https://pypi.org/project/argon2-cffi-bindings/26.2.0/) | 26.2.0 | MIT | argon2-cffi |
| [arrow](https://pypi.org/project/arrow/1.4.0/) | 1.4.0 | Apache-2.0 | isoduration |
| [asttokens](https://pypi.org/project/asttokens/3.0.2/) | 3.0.2 | Apache-2.0 | stack-data |
| [astunparse](https://pypi.org/project/astunparse/1.6.3/) | 1.6.3 | BSD-3-Clause + PSF-2.0 | tensorflow |
| [async-lru](https://pypi.org/project/async-lru/2.5.0/) | 2.5.0 | MIT | jupyterlab |
| [attrs](https://pypi.org/project/attrs/26.1.0/) | 26.1.0 | MIT | jsonschema, referencing |
| [babel](https://pypi.org/project/babel/2.19.0/) | 2.19.0 | BSD-3-Clause | jupyterlab-server |
| [backports-strenum](https://pypi.org/project/backports-strenum/1.3.1/) | 1.3.1 | MIT | ai-edge-litert |
| [beautifulsoup4](https://pypi.org/project/beautifulsoup4/4.15.0/) | 4.15.0 | MIT | nbconvert |
| [certifi](https://pypi.org/project/certifi/2026.11.20/) | 2026.11.20 | MPL-2.0 | requests |
| [cffi](https://pypi.org/project/cffi/2.1.1/) | 2.1.1 | MIT-0 | argon2-cffi-bindings |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/) | 3.5.3 | MIT | requests |
| [click](https://pypi.org/project/click/8.5.1/) | 8.5.1 | BSD-3-Clause | huggingface-hub |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | BSD-3-Clause | ipython, tqdm |
| [comm](https://pypi.org/project/comm/0.2.3/) | 0.2.3 | BSD-3-Clause | ipykernel, ipywidgets |
| [contourpy](https://pypi.org/project/contourpy/1.4.0/) | 1.4.0 | BSD-3-Clause | matplotlib |
| [cycler](https://pypi.org/project/cycler/0.12.1/) | 0.12.1 | BSD-3-Clause | matplotlib |
| [dataclasses-json](https://pypi.org/project/dataclasses-json/0.6.7/) | 0.6.7 | MIT | pygltflib |
| [debugpy](https://pypi.org/project/debugpy/1.8.23/) | 1.8.23 | MIT | ipykernel |
| [defusedxml](https://pypi.org/project/defusedxml/0.7.1/) | 0.7.1 | PSF-2.0 | nbconvert |
| [deprecated](https://pypi.org/project/deprecated/3.0.1/) | 3.0.1 | MIT | pygltflib |
| [einops](https://pypi.org/project/einops/0.8.2/) | 0.8.2 | MIT | google-gnm |
| [etils](https://pypi.org/project/etils/1.15.0/) | 1.15.0 | Apache-2.0 | google-gnm |
| [executing](https://pypi.org/project/executing/2.3.0/) | 2.3.0 | MIT | stack-data |
| [fastjsonschema](https://pypi.org/project/fastjsonschema/2.22.3/) | 2.22.3 | BSD-3-Clause | nbformat |
| [filelock](https://pypi.org/project/filelock/4.7.0/) | 4.7.0 | MIT | huggingface-hub |
| [flatbuffers](https://pypi.org/project/flatbuffers/26.12.11/) | 26.12.11 | Apache-2.0 | ai-edge-litert, tensorflow |
| [fonttools](https://pypi.org/project/fonttools/4.69.1/) | 4.69.1 | MIT | matplotlib |
| [fqdn](https://pypi.org/project/fqdn/1.6.0/) | 1.6.0 | MPL-2.0 | jsonschema |
| [fsspec](https://pypi.org/project/fsspec/2026.9.0/) | 2026.9.0 | BSD-3-Clause | huggingface-hub |
| [gast](https://pypi.org/project/gast/0.7.0/) | 0.7.0 | BSD-3-Clause | tensorflow |
| [google-pasta](https://pypi.org/project/google-pasta/0.2.0/) | 0.2.0 | Apache-2.0 | tensorflow |
| [grpcio](https://pypi.org/project/grpcio/1.86.1/) | 1.86.1 | Apache-2.0 | tensorflow |
| [h11](https://pypi.org/project/h11/0.16.0/) | 0.16.0 | MIT | httpcore2 |
| [h5py](https://pypi.org/project/h5py/3.14.0/) | 3.14.0 | BSD-3-Clause | keras, tensorflow |
| [hf-xet](https://pypi.org/project/hf-xet/1.8.2/) | 1.8.2 | Apache-2.0 | huggingface-hub |
| [httpcore2](https://pypi.org/project/httpcore2/2.18.1/) | 2.18.1 | BSD-3-Clause | httpx2 |
| [httpx2](https://pypi.org/project/httpx2/2.18.1/) | 2.18.1 | BSD-3-Clause | huggingface-hub, jupyterlab |
| [idna](https://pypi.org/project/idna/3.22/) | 3.22 | BSD-3-Clause | anyio, httpx2, jsonschema, requests |
| [imageio](https://pypi.org/project/imageio/2.39.0/) | 2.39.0 | BSD-2-Clause | google-gnm |
| [immutabledict](https://pypi.org/project/immutabledict/4.3.1/) | 4.3.1 | MIT | google-gnm |
| [importlib-resources](https://pypi.org/project/importlib-resources/7.1.0/) | 7.1.0 | Apache-2.0 | google-gnm |
| [ipykernel](https://pypi.org/project/ipykernel/7.4.0/) | 7.4.0 | BSD-3-Clause | jupyterlab |
| [ipython](https://pypi.org/project/ipython/9.19.1/) | 9.19.1 | BSD-3-Clause | ipykernel, ipywidgets, mediapy |
| [ipython-pygments-lexers](https://pypi.org/project/ipython-pygments-lexers/1.2.0/) | 1.2.0 | BSD-3-Clause | ipython |
| [ipywidgets](https://pypi.org/project/ipywidgets/8.1.9/) | 8.1.9 | BSD-3-Clause | google-gnm |
| [isoduration](https://pypi.org/project/isoduration/20.11.0/) | 20.11.0 | ISC | jsonschema |
| [jaxtyping](https://pypi.org/project/jaxtyping/0.3.11/) | 0.3.11 | MIT | google-gnm |
| [jedi](https://pypi.org/project/jedi/0.20.2/) | 0.20.2 | MIT | ipython |
| [jinja2](https://pypi.org/project/jinja2/3.1.6/) | 3.1.6 | BSD-3-Clause | jupyter-server, jupyterlab, jupyterlab-server, nbconvert |
| [json5](https://pypi.org/project/json5/0.17.3/) | 0.17.3 | Apache-2.0 | jupyterlab-server |
| [jsonpointer](https://pypi.org/project/jsonpointer/3.12/) | 3.12 | BSD-3-Clause | jsonschema |
| [jsonschema](https://pypi.org/project/jsonschema/4.26.0/) | 4.26.0 | MIT | jupyter-events, jupyterlab-server, nbformat |
| [jsonschema-specifications](https://pypi.org/project/jsonschema-specifications/2025.9.1/) | 2025.9.1 | MIT | jsonschema |
| [jupyter-builder](https://pypi.org/project/jupyter-builder/1.4.0/) | 1.4.0 | Apache-2.0 AND BSD-2-Clause AND BSD-3-Clause AND ISC AND MIT | jupyterlab, notebook |
| [jupyter-client](https://pypi.org/project/jupyter-client/8.10.0/) | 8.10.0 | BSD-3-Clause | ipykernel, jupyter-server, nbclient |
| [jupyter-core](https://pypi.org/project/jupyter-core/5.9.1/) | 5.9.1 | BSD-3-Clause | ipykernel, jupyter-builder, jupyter-client, jupyter-server, jupyterlab, nbclient, nbconvert, nbformat |
| [jupyter-events](https://pypi.org/project/jupyter-events/0.12.1/) | 0.12.1 | BSD-3-Clause | jupyter-server |
| [jupyter-lsp](https://pypi.org/project/jupyter-lsp/2.3.1/) | 2.3.1 | BSD-3-Clause | jupyterlab |
| [jupyter-server](https://pypi.org/project/jupyter-server/2.21.3/) | 2.21.3 | BSD-3-Clause | jupyter-lsp, jupyterlab, jupyterlab-server, notebook, notebook-shim |
| [jupyter-server-terminals](https://pypi.org/project/jupyter-server-terminals/0.5.4/) | 0.5.4 | BSD-3-Clause | jupyter-server |
| [jupyterlab](https://pypi.org/project/jupyterlab/4.7.0/) | 4.7.0 | BSD-3-Clause | notebook |
| [jupyterlab-pygments](https://pypi.org/project/jupyterlab-pygments/0.3.0/) | 0.3.0 | BSD-3-Clause | nbconvert |
| [jupyterlab-server](https://pypi.org/project/jupyterlab-server/2.29.0/) | 2.29.0 | BSD-3-Clause | jupyterlab, notebook |
| [jupyterlab-widgets](https://pypi.org/project/jupyterlab-widgets/3.0.17/) | 3.0.17 | BSD-3-Clause | ipywidgets |
| [keras](https://pypi.org/project/keras/3.16.0/) | 3.16.0 | Apache-2.0 | tensorflow |
| [kiwisolver](https://pypi.org/project/kiwisolver/1.5.1/) | 1.5.1 | BSD-3-Clause | matplotlib |
| [lark](https://pypi.org/project/lark/1.3.1/) | 1.3.1 | MIT | rfc3987-syntax |
| [libclang](https://pypi.org/project/libclang/18.1.1/) | 18.1.1 | Apache-2.0 WITH LLVM-exception | tensorflow |
| [markdown-it-py](https://pypi.org/project/markdown-it-py/4.4.0/) | 4.4.0 | MIT | rich |
| [markupsafe](https://pypi.org/project/markupsafe/3.0.4/) | 3.0.4 | BSD-3-Clause | jinja2, nbconvert |
| [marshmallow](https://pypi.org/project/marshmallow/3.26.2/) | 3.26.2 | MIT | dataclasses-json |
| [matplotlib](https://pypi.org/project/matplotlib/3.11.2/) | 3.11.2 | Matplotlib license (PSF-based) | google-gnm, mediapy |
| [matplotlib-inline](https://pypi.org/project/matplotlib-inline/0.2.2/) | 0.2.2 | BSD-3-Clause | ipykernel, ipython |
| [mdurl](https://pypi.org/project/mdurl/0.1.2/) | 0.1.2 | MIT | markdown-it-py |
| [mediapy](https://pypi.org/project/mediapy/1.2.7/) | 1.2.7 | Apache-2.0 | google-gnm |
| [mistune](https://pypi.org/project/mistune/3.4.0/) | 3.4.0 | BSD-3-Clause | nbconvert |
| [ml-dtypes](https://pypi.org/project/ml-dtypes/0.7.0/) | 0.7.0 | Apache-2.0 | ai-edge-litert, jax, jaxlib, keras, tensorflow |
| [mypy-extensions](https://pypi.org/project/mypy-extensions/1.2.0/) | 1.2.0 | MIT | typing-inspect |
| [namex](https://pypi.org/project/namex/0.1.0/) | 0.1.0 | Apache-2.0 | keras |
| [nbclient](https://pypi.org/project/nbclient/0.11.0/) | 0.11.0 | BSD-3-Clause | nbconvert |
| [nbconvert](https://pypi.org/project/nbconvert/7.18.0/) | 7.18.0 | BSD-3-Clause | jupyter-server |
| [nbformat](https://pypi.org/project/nbformat/5.11.1/) | 5.11.1 | BSD-3-Clause | jupyter-server, nbclient, nbconvert |
| [nest-asyncio2](https://pypi.org/project/nest-asyncio2/1.7.4/) | 1.7.4 | BSD-2-Clause | ipykernel |
| [notebook](https://pypi.org/project/notebook/7.7.0/) | 7.7.0 | BSD-3-Clause | google-gnm |
| [notebook-shim](https://pypi.org/project/notebook-shim/0.2.4/) | 0.2.4 | BSD-3-Clause | jupyterlab, notebook |
| [opt-einsum](https://pypi.org/project/opt-einsum/3.4.0/) | 3.4.0 | MIT | google-gnm, jax, tensorflow |
| [optree](https://pypi.org/project/optree/0.20.0/) | 0.20.0 | Apache-2.0 | keras |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 | Apache-2.0 OR BSD-2-Clause | huggingface-hub, imageio, ipykernel, jupyter-events, jupyter-server, jupyterlab, jupyterlab-server, keras, marshmallow, matplotlib, nbconvert, tensorflow, wheel |
| [pandocfilters](https://pypi.org/project/pandocfilters/1.5.1/) | 1.5.1 | BSD-3-Clause | nbconvert |
| [parso](https://pypi.org/project/parso/0.8.8/) | 0.8.8 | MIT | jedi |
| [platformdirs](https://pypi.org/project/platformdirs/4.16.0/) | 4.16.0 | MIT | jupyter-core |
| [prometheus-client](https://pypi.org/project/prometheus-client/0.27.0/) | 0.27.0 | Apache-2.0 AND BSD-2-Clause | jupyter-server |
| [prompt-toolkit](https://pypi.org/project/prompt-toolkit/3.0.53/) | 3.0.53 | BSD-3-Clause | ipython |
| [protobuf](https://pypi.org/project/protobuf/7.37.1/) | 7.37.1 | BSD-3-Clause | ai-edge-litert, tensorflow |
| [psutil](https://pypi.org/project/psutil/7.2.2/) | 7.2.2 | BSD-3-Clause | ipython |
| [pure-eval](https://pypi.org/project/pure-eval/0.2.4/) | 0.2.4 | MIT | stack-data |
| [pycparser](https://pypi.org/project/pycparser/3.12/) | 3.12 | BSD-3-Clause | cffi |
| [pygltflib](https://pypi.org/project/pygltflib/1.16.5/) | 1.16.5 | MIT | google-gnm |
| [pygments](https://pypi.org/project/pygments/2.21.0/) | 2.21.0 | BSD-2-Clause | ipython, ipython-pygments-lexers, nbconvert, rich |
| [pyparsing](https://pypi.org/project/pyparsing/3.3.4/) | 3.3.4 | MIT | matplotlib |
| [python-dateutil](https://pypi.org/project/python-dateutil/4.0.0/) | 4.0.0 | BSD-3-Clause | arrow, jupyter-client, matplotlib |
| [python-json-logger](https://pypi.org/project/python-json-logger/4.2.0/) | 4.2.0 | BSD-2-Clause | jupyter-events |
| [pywinpty](https://pypi.org/project/pywinpty/3.1.2/) | 3.1.2 | MIT | jupyter-server, jupyter-server-terminals, terminado |
| [pyyaml](https://pypi.org/project/pyyaml/6.0.5/) | 6.0.5 | MIT | huggingface-hub, jupyter-events |
| [pyzmq](https://pypi.org/project/pyzmq/27.3.0/) | 27.3.0 | BSD-3-Clause | ipykernel, jupyter-client, jupyter-server |
| [referencing](https://pypi.org/project/referencing/0.37.0/) | 0.37.0 | MIT | jsonschema, jsonschema-specifications, jupyter-events |
| [requests](https://pypi.org/project/requests/2.34.2/) | 2.34.2 | Apache-2.0 | jupyterlab-server, tensorflow |
| [rfc3339-validator](https://pypi.org/project/rfc3339-validator/0.1.4/) | 0.1.4 | MIT | jsonschema, jupyter-events |
| [rfc3986-validator](https://pypi.org/project/rfc3986-validator/0.1.1/) | 0.1.1 | MIT | jsonschema, jupyter-events |
| [rfc3987-syntax](https://pypi.org/project/rfc3987-syntax/1.1.0/) | 1.1.0 | MIT | jsonschema |
| [rich](https://pypi.org/project/rich/15.0.0/) | 15.0.0 | MIT | keras |
| [rpds-py](https://pypi.org/project/rpds-py/2026.9.1/) | 2026.9.1 | MIT | jsonschema, referencing |
| [rtree](https://pypi.org/project/rtree/1.4.1/) | 1.4.1 | MIT | google-gnm |
| [send2trash](https://pypi.org/project/send2trash/2.2.0/) | 2.2.0 | BSD-3-Clause | jupyter-server |
| [six](https://pypi.org/project/six/1.17.0/) | 1.17.0 | MIT | astunparse, google-pasta, rfc3339-validator, tensorflow |
| [soupsieve](https://pypi.org/project/soupsieve/4.1.6/) | 4.1.6 | MIT | beautifulsoup4 |
| [stack-data](https://pypi.org/project/stack-data/0.6.3/) | 0.6.3 | MIT | ipython |
| [termcolor](https://pypi.org/project/termcolor/3.4.0/) | 3.4.0 | MIT | tensorflow |
| [terminado](https://pypi.org/project/terminado/0.19.0/) | 0.19.0 | BSD-2-Clause | jupyter-server, jupyter-server-terminals |
| [toolz](https://pypi.org/project/toolz/1.2.0/) | 1.2.0 | BSD-3-Clause | chex |
| [tornado](https://pypi.org/project/tornado/6.6.2/) | 6.6.2 | Apache-2.0 | ipykernel, jupyter-client, jupyter-server, jupyterlab, notebook, terminado |
| [tqdm](https://pypi.org/project/tqdm/4.70.2/) | 4.70.2 | MPL-2.0 AND MIT | ai-edge-litert, google-gnm, huggingface-hub |
| [traitlets](https://pypi.org/project/traitlets/5.16.1/) | 5.16.1 | BSD-3-Clause | ipykernel, ipython, ipywidgets, jupyter-builder, jupyter-client, jupyter-core, jupyter-events, jupyter-server, jupyterlab, matplotlib-inline, nbclient, nbconvert, nbformat |
| [truststore](https://pypi.org/project/truststore/0.10.5/) | 0.10.5 | MIT | httpcore2, httpx2 |
| [turbohtml](https://pypi.org/project/turbohtml/1.17.5/) | 1.17.5 | MIT | nbconvert |
| [typeguard](https://pypi.org/project/typeguard/2.13.3/) | 2.13.3 | MIT | google-gnm |
| [typing-extensions](https://pypi.org/project/typing-extensions/4.16.0/) | 4.16.0 | PSF-2.0 | ai-edge-litert, anyio, beautifulsoup4, chex, google-gnm, grpcio, httpx2, huggingface-hub, jupyter-client, optree, referencing, tensorflow, typing-inspect |
| [typing-inspect](https://pypi.org/project/typing-inspect/0.9.0/) | 0.9.0 | MIT | dataclasses-json |
| [tzdata](https://pypi.org/project/tzdata/2026.6/) | 2026.6 | Apache-2.0 | arrow, python-dateutil |
| [uri-template](https://pypi.org/project/uri-template/1.3.0/) | 1.3.0 | MIT | jsonschema |
| [urllib3](https://pypi.org/project/urllib3/2.8.1/) | 2.8.1 | MIT | requests |
| [wadler-lindig](https://pypi.org/project/wadler-lindig/0.1.8/) | 0.1.8 | Apache-2.0 | jaxtyping |
| [wcwidth](https://pypi.org/project/wcwidth/0.9.6/) | 0.9.6 | MIT | prompt-toolkit |
| [webcolors](https://pypi.org/project/webcolors/25.10.0/) | 25.10.0 | BSD-3-Clause | jsonschema |
| [websocket-client](https://pypi.org/project/websocket-client/1.9.2/) | 1.9.2 | Apache-2.0 | jupyter-server |
| [wheel](https://pypi.org/project/wheel/0.48.0/) | 0.48.0 | MIT | astunparse |
| [widgetsnbextension](https://pypi.org/project/widgetsnbextension/4.0.16/) | 4.0.16 | BSD-3-Clause | ipywidgets |
| [wrapt](https://pypi.org/project/wrapt/2.5.2/) | 2.5.2 | BSD-2-Clause | deprecated, tensorflow |

## Fresh online install

On December 23, 2026, we installed the same requirements on Windows x64 with CPython 3.12.14, an empty virtual environment and empty download caches. The pip log and installed package records showed all 155 distributions listed above. All 13 direct versions and 140 of the 142 transitive versions matched. The environment also contained pip 25.0.1, installed when Python created the environment. We checked the license files for both packages whose versions differed.

- **backports-strenum** changed from 1.3.1 in the reference table to [1.2.8](https://pypi.org/project/backports-strenum/1.2.8/). Both wheels declare MIT in their metadata. Their identical `LICENSE` files contain the Python Software Foundation License Version 2, earlier Python agreements and the Zero-Clause BSD license for code in Python documentation. Check both the metadata and the bundled notices before redistributing either wheel.
- **Pygments** changed from 2.21.0 to [2.21.1](https://pypi.org/project/pygments/2.21.1/). The installed 2.21.1 wheel declares BSD-2-Clause and includes the two-clause BSD terms in `licenses/LICENSE`.

## Reading the wheel notices

- Look in the distribution's `.dist-info` directory, its `licenses` subdirectory and the installed package tree. The reference install contained license or notice files for 154 distributions. Keras 3.16.0 declared Apache 2.0 in its metadata. Its wheel had no separate license file in its installation record. Check [Keras upstream](https://github.com/keras-team/keras/blob/master/LICENSE) before repackaging it.
- The license text supplied with `namex` specifies Apache 2.0. The `isoduration` license file and classifier identify ISC even though its free-form metadata says UNKNOWN.
- `opencv-python` includes an MIT packaging notice and a separate license file for OpenCV and other libraries. `libclang` includes the LLVM exceptions. The Matplotlib license has its own wording and change-summary condition. Use the accompanying text for each component.
- Do not treat this table as a lockfile, a source offer or a substitute for the notices in the downloaded packages.
