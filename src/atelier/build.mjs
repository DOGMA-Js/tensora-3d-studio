// Build with the same Three.js as Studio. The editor is loaded only on demand.
import {createRequire} from 'node:module';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

const req=createRequire(import.meta.url);
const kit=dirname(fileURLToPath(import.meta.url)),root=resolve(kit,'../..');
const dir=resolve(kit,'editor'),output=resolve(root,'static/atelier');
const read=f=>readFileSync(resolve(dir,f),'utf8').replace(/\r\n/g,'\n');
const encode=f=>readFileSync(resolve(dir,f)).toString('base64');
const ids=[8,1,0,4,5,12,13,14,15,16,17];
const thumbs=Object.fromEntries(ids.map(i=>[i,encode('thumbs/'+i+'.webp')]));
const define={ATELIER_HTML:JSON.stringify(read('index.html')),ATELIER_CSS:JSON.stringify(read('app.css')),
 SCALP:'__SCALP__',HEAD:'__HEAD__',FIELD:'__FIELD__',LOOKBOOK:JSON.stringify(encode('lookbook.webp')),THUMBS:JSON.stringify(thumbs)};
const result=await req('esbuild').build({absWorkingDir:dir,entryPoints:['main.js'],format:'esm',platform:'browser',bundle:true,write:false,minify:true,target:'es2021',legalComments:'eof',define,
 nodePaths:(process.env.NODE_PATH||'').split(process.platform==='win32'?';':':').filter(Boolean)});
if(result.outputFiles.length!==1)throw Error('Unexpected Atelier bundle');
let body=result.outputFiles[0].text;
for(const [key,path] of Object.entries({SCALP:'roots.bin',HEAD:'../head.glb',FIELD:'surface.bin'})){
 const marker='__'+key+'__';
 if(!body.includes(marker))throw Error('Missing marker '+key);
 body=body.replaceAll(marker,()=>JSON.stringify(encode(path)));
}
const notices=['NOTICE.txt','OUTPUT-LICENSE.md','LICENSES/Apache-2.0.txt','LICENSES/MIT-Salvador-Medina.txt','LICENSES/Three.txt','LICENSES/fflate.txt'].map(p=>read(resolve(root,'LICENSES/atelier',p)));
notices.push(read(resolve(dirname(req.resolve('three')),'..','LICENSE')));
notices.push('Lumi H01 · CHIEFLEE landing ponytail · fitted for the GNM v4 scalp.');
mkdirSync(output,{recursive:true});
writeFileSync(resolve(output,'editor.js'),'/*!\n'+notices.join('\n').replaceAll('*/','* /')+'\n*/\n'+body);
console.log('Hair Atelier 5.2',ids.length,'styles',body.length,'bytes');
