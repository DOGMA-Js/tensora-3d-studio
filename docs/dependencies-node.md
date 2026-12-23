# JavaScript dependency inventory

[Component guide](dependencies.md) · [Python inventory](dependencies-python.md) · [Build manifest](../package.json) · [Build script](../build.mjs)

The reference build used Node.js 24.22.1 on Windows x64. The five direct development packages and their installed dependency trees contained **99 distinct name/version pairs**. Two versions of `content-type` were installed. This snapshot follows required dependencies, installed optional dependencies and required peers. It excludes unavailable platform variants and optional peers unless otherwise reached. A fresh npm resolution may differ.

The two prebuilt files contain code from nine packages. Their contents were checked against the build inputs and the bundled licenses. Installing the development tree is unnecessary to run either file. The viewer runs in the browser. The optional MCP server also needs a separately installed Node.js runtime. The icon and font assets are tracked [separately](dependencies.md#included-in-the-repository).

## Packages contributing code to the prebuilt files

The viewer includes Three.js core, the WebGL renderer, GLTFLoader, BufferGeometryUtils and SkeletonUtils. Its MIT notice is at the top of [the compiled viewer](../static/viewport/index.js). All eight packages used by [the MCP bundle](../mcp/server.mjs) have their license text in [mcp/NOTICES.txt](../mcp/NOTICES.txt). The table lists package-level licenses. The [MCP notices](../mcp/NOTICES.txt) also identify Stack Overflow contributions to individual validators, including the applicable CC BY-SA 2.5 and 3.0 terms. The [additional notices](dependencies-notices.txt) credit the viewer's UUID helper and other upstream work. Keep both sets of credits with the relevant bundles.

| Package | Version | Relationship | Bundle | License |
| --- | --- | --- | --- | --- |
| [three](https://www.npmjs.com/package/three/v/0.187.0) | 0.187.0 | Direct | Viewer | MIT |
| [@modelcontextprotocol/sdk](https://www.npmjs.com/package/@modelcontextprotocol/sdk/v/1.32.2) | 1.32.2 | Direct | MCP | MIT |
| [ajv-formats](https://www.npmjs.com/package/ajv-formats/v/3.0.1) | 3.0.1 | Transitive | MCP | MIT |
| [ajv](https://www.npmjs.com/package/ajv/v/8.20.0) | 8.20.0 | Transitive | MCP | MIT |
| [fast-deep-equal](https://www.npmjs.com/package/fast-deep-equal/v/3.1.3) | 3.1.3 | Transitive | MCP | MIT |
| [fast-uri](https://www.npmjs.com/package/fast-uri/v/3.1.9) | 3.1.9 | Transitive | MCP | BSD-3-Clause |
| [json-schema-traverse](https://www.npmjs.com/package/json-schema-traverse/v/1.0.0) | 1.0.0 | Transitive | MCP | MIT |
| [zod-to-json-schema](https://www.npmjs.com/package/zod-to-json-schema/v/3.25.2) | 3.25.2 | Transitive | MCP | ISC |
| [zod](https://www.npmjs.com/package/zod/v/4.6.7) | 4.6.7 | Direct | MCP | MIT |

## Other packages in the development installation

The following 90 packages are outside the two application module lists. Some serve other SDK features that the prebuilt MCP server does not import. Build tools may emit small runtime helpers. The supplemental notices include the MIT terms from esbuild and Rolldown. Their Windows binaries declare MIT in their manifests.

| Package | Version | Relationship | Required by | License |
| --- | --- | --- | --- | --- |
| [@esbuild/win32-x64](https://www.npmjs.com/package/@esbuild/win32-x64/v/0.28.2) | 0.28.2 | Transitive | esbuild | MIT |
| [@hono/node-server](https://www.npmjs.com/package/@hono/node-server/v/2.1.12) | 2.1.12 | Transitive | @modelcontextprotocol/sdk | MIT |
| [@oxc-project/types](https://www.npmjs.com/package/@oxc-project/types/v/0.160.0) | 0.160.0 | Transitive | rolldown | MIT |
| [@rolldown/binding-win32-x64-msvc](https://www.npmjs.com/package/@rolldown/binding-win32-x64-msvc/v/1.3.4) | 1.3.4 | Transitive | rolldown | MIT |
| [@rolldown/pluginutils](https://www.npmjs.com/package/@rolldown/pluginutils/v/1.1.2) | 1.1.2 | Transitive | rolldown | MIT |
| [accepts](https://www.npmjs.com/package/accepts/v/2.0.0) | 2.0.0 | Transitive | express | MIT |
| [body-parser](https://www.npmjs.com/package/body-parser/v/2.4.0) | 2.4.0 | Transitive | express | MIT |
| [bytes](https://www.npmjs.com/package/bytes/v/3.1.2) | 3.1.2 | Transitive | body-parser, raw-body | MIT |
| [call-bind-apply-helpers](https://www.npmjs.com/package/call-bind-apply-helpers/v/1.0.2) | 1.0.2 | Transitive | call-bound, dunder-proto, get-intrinsic | MIT |
| [call-bound](https://www.npmjs.com/package/call-bound/v/1.0.4) | 1.0.4 | Transitive | side-channel-map, side-channel-weakmap | MIT |
| [content-disposition](https://www.npmjs.com/package/content-disposition/v/2.0.1) | 2.0.1 | Transitive | express | MIT |
| [content-type](https://www.npmjs.com/package/content-type/v/1.0.5) | 1.0.5 | Transitive | @modelcontextprotocol/sdk | MIT |
| [content-type](https://www.npmjs.com/package/content-type/v/2.1.0) | 2.1.0 | Transitive | body-parser, express, negotiator, type-is | MIT |
| [cookie-signature](https://www.npmjs.com/package/cookie-signature/v/1.2.2) | 1.2.2 | Transitive | express | MIT |
| [cookie](https://www.npmjs.com/package/cookie/v/0.7.2) | 0.7.2 | Transitive | express | MIT |
| [cors](https://www.npmjs.com/package/cors/v/2.8.6) | 2.8.6 | Transitive | @modelcontextprotocol/sdk | MIT |
| [cross-spawn](https://www.npmjs.com/package/cross-spawn/v/7.1.2) | 7.1.2 | Transitive | @modelcontextprotocol/sdk | MIT |
| [debug](https://www.npmjs.com/package/debug/v/4.4.3) | 4.4.3 | Transitive | body-parser, express, express-rate-limit, finalhandler, router, send | MIT |
| [depd](https://www.npmjs.com/package/depd/v/2.0.0) | 2.0.0 | Transitive | express, http-errors, router | MIT |
| [dunder-proto](https://www.npmjs.com/package/dunder-proto/v/1.0.1) | 1.0.1 | Transitive | get-proto | MIT |
| [ee-first](https://www.npmjs.com/package/ee-first/v/1.1.1) | 1.1.1 | Transitive | on-finished | MIT |
| [encodeurl](https://www.npmjs.com/package/encodeurl/v/2.0.3) | 2.0.3 | Transitive | express, finalhandler, send, serve-static | MIT |
| [es-define-property](https://www.npmjs.com/package/es-define-property/v/1.0.1) | 1.0.1 | Transitive | get-intrinsic, qs | MIT |
| [es-errors](https://www.npmjs.com/package/es-errors/v/1.3.0) | 1.3.0 | Transitive | call-bind-apply-helpers, dunder-proto, es-object-atoms, get-intrinsic, side-channel, side-channel-list, side-channel-map, side-channel-weakmap | MIT |
| [es-object-atoms](https://www.npmjs.com/package/es-object-atoms/v/1.1.2) | 1.1.2 | Transitive | get-intrinsic, get-proto | MIT |
| [esbuild](https://www.npmjs.com/package/esbuild/v/0.28.2) | 0.28.2 | Direct | package.json | MIT |
| [escape-html](https://www.npmjs.com/package/escape-html/v/1.0.3) | 1.0.3 | Transitive | express, finalhandler, send, serve-static | MIT |
| [etag](https://www.npmjs.com/package/etag/v/1.8.1) | 1.8.1 | Transitive | express, send | MIT |
| [eventsource-parser](https://www.npmjs.com/package/eventsource-parser/v/3.1.1) | 3.1.1 | Transitive | @modelcontextprotocol/sdk, eventsource | MIT |
| [eventsource](https://www.npmjs.com/package/eventsource/v/3.0.7) | 3.0.7 | Transitive | @modelcontextprotocol/sdk | MIT |
| [express-rate-limit](https://www.npmjs.com/package/express-rate-limit/v/8.7.6) | 8.7.6 | Transitive | @modelcontextprotocol/sdk | MIT |
| [express](https://www.npmjs.com/package/express/v/5.3.0) | 5.3.0 | Transitive | @modelcontextprotocol/sdk, express-rate-limit | MIT |
| [finalhandler](https://www.npmjs.com/package/finalhandler/v/2.1.1) | 2.1.1 | Transitive | express | MIT |
| [forwarded](https://www.npmjs.com/package/forwarded/v/0.2.0) | 0.2.0 | Transitive | proxy-addr | MIT |
| [fresh](https://www.npmjs.com/package/fresh/v/2.0.0) | 2.0.0 | Transitive | express, send | MIT |
| [function-bind](https://www.npmjs.com/package/function-bind/v/1.1.2) | 1.1.2 | Transitive | call-bind-apply-helpers, get-intrinsic, hasown | MIT |
| [get-intrinsic](https://www.npmjs.com/package/get-intrinsic/v/1.3.0) | 1.3.0 | Transitive | call-bound, side-channel-map, side-channel-weakmap | MIT |
| [get-proto](https://www.npmjs.com/package/get-proto/v/1.0.1) | 1.0.1 | Transitive | get-intrinsic | MIT |
| [gopd](https://www.npmjs.com/package/gopd/v/1.2.0) | 1.2.0 | Transitive | dunder-proto, get-intrinsic | MIT |
| [has-symbols](https://www.npmjs.com/package/has-symbols/v/1.1.0) | 1.1.0 | Transitive | get-intrinsic | MIT |
| [hasown](https://www.npmjs.com/package/hasown/v/2.0.4) | 2.0.4 | Transitive | get-intrinsic | MIT |
| [hono](https://www.npmjs.com/package/hono/v/4.13.27) | 4.13.27 | Transitive | @hono/node-server, @modelcontextprotocol/sdk | MIT |
| [http-errors](https://www.npmjs.com/package/http-errors/v/2.0.1) | 2.0.1 | Transitive | body-parser, express, raw-body, send | MIT |
| [iconv-lite](https://www.npmjs.com/package/iconv-lite/v/0.7.3) | 0.7.3 | Transitive | body-parser, raw-body | MIT |
| [inherits](https://www.npmjs.com/package/inherits/v/2.0.4) | 2.0.4 | Transitive | http-errors | ISC |
| [ip-address](https://www.npmjs.com/package/ip-address/v/10.7.7) | 10.7.7 | Transitive | express-rate-limit | MIT |
| [ipaddr.js](https://www.npmjs.com/package/ipaddr.js/v/1.9.1) | 1.9.1 | Transitive | proxy-addr | MIT |
| [is-promise](https://www.npmjs.com/package/is-promise/v/4.0.0) | 4.0.0 | Transitive | router | MIT |
| [isexe](https://www.npmjs.com/package/isexe/v/2.0.0) | 2.0.0 | Transitive | which | ISC |
| [jose](https://www.npmjs.com/package/jose/v/6.3.1) | 6.3.1 | Transitive | @modelcontextprotocol/sdk | MIT |
| [json-schema-typed](https://www.npmjs.com/package/json-schema-typed/v/8.0.2) | 8.0.2 | Transitive | @modelcontextprotocol/sdk | BSD-2-Clause |
| [math-intrinsics](https://www.npmjs.com/package/math-intrinsics/v/1.1.0) | 1.1.0 | Transitive | get-intrinsic | MIT |
| [media-typer](https://www.npmjs.com/package/media-typer/v/1.1.1) | 1.1.1 | Transitive | type-is | MIT |
| [merge-descriptors](https://www.npmjs.com/package/merge-descriptors/v/2.0.0) | 2.0.0 | Transitive | express | MIT |
| [mime-db](https://www.npmjs.com/package/mime-db/v/1.54.0) | 1.54.0 | Transitive | mime-types | MIT |
| [mime-types](https://www.npmjs.com/package/mime-types/v/3.0.2) | 3.0.2 | Transitive | accepts, express, send, type-is | MIT |
| [ms](https://www.npmjs.com/package/ms/v/2.1.3) | 2.1.3 | Transitive | debug, send | MIT |
| [negotiator](https://www.npmjs.com/package/negotiator/v/1.1.0) | 1.1.0 | Transitive | accepts | MIT |
| [object-assign](https://www.npmjs.com/package/object-assign/v/4.1.1) | 4.1.1 | Transitive | cors | MIT |
| [object-inspect](https://www.npmjs.com/package/object-inspect/v/1.14.0) | 1.14.0 | Transitive | side-channel, side-channel-list, side-channel-map, side-channel-weakmap | MIT |
| [on-finished](https://www.npmjs.com/package/on-finished/v/2.4.2) | 2.4.2 | Transitive | body-parser, express, finalhandler, send | MIT |
| [once](https://www.npmjs.com/package/once/v/1.4.0) | 1.4.0 | Transitive | express | ISC |
| [parseurl](https://www.npmjs.com/package/parseurl/v/1.3.3) | 1.3.3 | Transitive | express, finalhandler, router, serve-static | MIT |
| [path-key](https://www.npmjs.com/package/path-key/v/3.1.1) | 3.1.1 | Transitive | cross-spawn | MIT |
| [path-to-regexp](https://www.npmjs.com/package/path-to-regexp/v/8.4.2) | 8.4.2 | Transitive | router | MIT |
| [pkce-challenge](https://www.npmjs.com/package/pkce-challenge/v/5.0.2) | 5.0.2 | Transitive | @modelcontextprotocol/sdk | MIT |
| [proxy-addr](https://www.npmjs.com/package/proxy-addr/v/2.0.8) | 2.0.8 | Transitive | express | MIT |
| [qs](https://www.npmjs.com/package/qs/v/6.17.2) | 6.17.2 | Transitive | body-parser, express | BSD-3-Clause |
| [range-parser](https://www.npmjs.com/package/range-parser/v/1.3.0) | 1.3.0 | Transitive | express, send | MIT |
| [raw-body](https://www.npmjs.com/package/raw-body/v/3.0.2) | 3.0.2 | Transitive | @modelcontextprotocol/sdk, body-parser | MIT |
| [require-from-string](https://www.npmjs.com/package/require-from-string/v/2.0.2) | 2.0.2 | Transitive | ajv | MIT |
| [rolldown](https://www.npmjs.com/package/rolldown/v/1.3.4) | 1.3.4 | Direct | package.json | MIT |
| [router](https://www.npmjs.com/package/router/v/2.3.0) | 2.3.0 | Transitive | express | MIT |
| [safer-buffer](https://www.npmjs.com/package/safer-buffer/v/2.1.2) | 2.1.2 | Transitive | iconv-lite | MIT |
| [send](https://www.npmjs.com/package/send/v/1.2.1) | 1.2.1 | Transitive | express, serve-static | MIT |
| [serve-static](https://www.npmjs.com/package/serve-static/v/2.2.1) | 2.2.1 | Transitive | express | MIT |
| [setprototypeof](https://www.npmjs.com/package/setprototypeof/v/1.2.0) | 1.2.0 | Transitive | http-errors | ISC |
| [shebang-command](https://www.npmjs.com/package/shebang-command/v/2.0.0) | 2.0.0 | Transitive | cross-spawn | MIT |
| [shebang-regex](https://www.npmjs.com/package/shebang-regex/v/3.0.0) | 3.0.0 | Transitive | shebang-command | MIT |
| [side-channel-list](https://www.npmjs.com/package/side-channel-list/v/1.0.1) | 1.0.1 | Transitive | side-channel | MIT |
| [side-channel-map](https://www.npmjs.com/package/side-channel-map/v/1.0.1) | 1.0.1 | Transitive | side-channel, side-channel-weakmap | MIT |
| [side-channel-weakmap](https://www.npmjs.com/package/side-channel-weakmap/v/1.0.2) | 1.0.2 | Transitive | side-channel | MIT |
| [side-channel](https://www.npmjs.com/package/side-channel/v/1.1.1) | 1.1.1 | Transitive | qs | MIT |
| [statuses](https://www.npmjs.com/package/statuses/v/2.0.2) | 2.0.2 | Transitive | express, finalhandler, http-errors, send | MIT |
| [toidentifier](https://www.npmjs.com/package/toidentifier/v/1.0.1) | 1.0.1 | Transitive | http-errors | MIT |
| [type-is](https://www.npmjs.com/package/type-is/v/2.1.0) | 2.1.0 | Transitive | body-parser, express | MIT |
| [unpipe](https://www.npmjs.com/package/unpipe/v/1.0.0) | 1.0.0 | Transitive | raw-body | MIT |
| [vary](https://www.npmjs.com/package/vary/v/1.1.2) | 1.1.2 | Transitive | cors, express | MIT |
| [which](https://www.npmjs.com/package/which/v/2.0.2) | 2.0.2 | Transitive | cross-spawn | ISC |
| [wrappy](https://www.npmjs.com/package/wrappy/v/1.0.2) | 1.0.2 | Transitive | once | ISC |

Package links identify the reference versions. For a different build, inspect the actual inputs and licenses again, including native bindings for the target system. Keep third-party terms with any separately redistributed developer tools.
