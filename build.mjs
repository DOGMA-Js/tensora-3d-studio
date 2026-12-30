// The Python app serves both prebuilt bundles locally. Use npm run build after source changes.
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire, isBuiltin } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const three = dirname(dirname(require.resolve('three')));
const { rolldown } = await import(pathToFileURL(require.resolve('rolldown')));
const { build } = require('esbuild');
const bundle = await rolldown({
  input: join(here, 'src/viewport/viewer.js'), platform: 'browser',
  plugins: [{ name: 'three-local', resolveId(id) {
    if (id === 'three') return join(three, 'build/three.module.js');
    if (id.startsWith('three/addons/')) return join(three, 'examples/jsm', id.slice(13));
  }}],
});
const { output } = await bundle.generate({format: 'es', minify: true, sourcemap: false});
await bundle.close();
if (output.length !== 1 || output[0].imports.length || output[0].dynamicImports.length) throw Error('Unbundled viewer dependencies.');
const header = '/*! three.js\n' + readFileSync(join(three,'LICENSE'),'utf8') + '\n*/\n';
const result = await build({
  absWorkingDir: here, entryPoints: ['mcp/review.mjs'], outfile: 'mcp/server.mjs',
  bundle: true, minify: true, platform: 'node', target: 'node24', format: 'esm',
  legalComments: 'eof', metafile: true, write: false,
  nodePaths: (process.env.NODE_PATH || '').split(process.platform === 'win32' ? ';' : ':').filter(Boolean),
  banner: { js: '// TENSORA 3D Studio by CHIEFLEE · see mcp/NOTICES.txt\nimport {createRequire} from "node:module"; const require=createRequire(import.meta.url);' }
});
if (result.outputFiles.length !== 1 || Object.values(result.metafile.outputs).some(f=>f.imports.some(i=>!isBuiltin(i.path)))) throw Error('Unbundled MCP dependencies.');
writeFileSync(join(here,'static/viewport/index.js'),header + output[0].code);
writeFileSync(join(here,'mcp/server.mjs'),result.outputFiles[0].contents);
console.log('Built the local 3D viewer and optional review server.');
await import('./src/atelier/build.mjs');
