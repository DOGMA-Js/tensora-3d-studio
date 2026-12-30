import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const script=fs.readFileSync(new URL('../static/app.js',import.meta.url),'utf8');
const handler=script.slice(script.indexOf("all('[data-export]').forEach(b=>b.onclick=safe(async()=>{"),
                           script.indexOf("async function start()"));
const canExport=script.slice(script.indexOf("function canExport(ext){"),script.indexOf("function syncActions(){"));
const html=fs.readFileSync(new URL('../static/index.html',import.meta.url),'utf8');

function fixture({state='',motion=''}={}){
 const buttons=['rig','rig-normal','blend','glb','obj'].map(ext=>({dataset:{export:ext}}));
 const requested=[],dialogs=[],status=[],toasts=[];
 const item={id:'synthetic',compare:false};
 const request=async(path,options)=>{
  requested.push({path,options:JSON.parse(JSON.stringify(options))});
  return {json:async()=>({file:'synthetic.glb',path:'exports/synthetic.glb',bytes:100,bundle:{file:'synthetic.zip',bytes:100}})};
 };
 const ctx=vm.createContext({
  lab:{refreshRigLock(){}},item,token:1,selected:'model',reliefLevel:53,savingLook:false,lastToast:'',
  all:()=>buttons,safe:fn=>fn,displayed:()=>item,
  desk:{state:()=>state,motion,posed:false,markSaved(){}},menu(){},rigURL:()=>'rig/synthetic/model/',
  req:request,syncActions(){status.push(ctx.savingLook)},saveRigState:async()=>{},
  toast(text){ctx.lastToast=text;toasts.push(text)},$:(id)=>id==='#rigMotion'?{querySelector:()=>({text:'Motion'})}:{hidden:false},
  t:x=>x,resultLabel:()=>'',exportDialog:(result,label,reveal)=>dialogs.push({label,reveal}),revealLook:()=>{}
 });
 vm.runInContext(canExport+handler,ctx);
 const click=ext=>buttons.find(b=>b.dataset.export===ext).onclick();
 return {click,requested,dialogs,status,toasts,ctx};
}

test('enhanced normal option exists independently of standard rig and Blend export',async()=>{
 assert.match(html,/data-export="rig-normal"/);
 const f=fixture();
 await f.click('rig');
 assert.equal(f.requested[0].path,'rig/synthetic/model/export');
 assert.equal(f.requested[0].options.body,'');
 await f.click('blend');
 assert.equal(f.requested[1].path,'rig/synthetic/model/blend');
 assert.equal(f.requested[1].options.body,'');
 assert.equal(f.requested[1].options.headers['X-Studio-Relief'],'53');
});

test('enhanced rig without attached pose sends explicit normal-only flag and exact reveal options',async()=>{
 const f=fixture();
 await f.click('rig-normal');
 assert.equal(f.requested[0].path,'rig/synthetic/model/export');
 assert.deepEqual(JSON.parse(f.requested[0].options.body),{normalMorphs:true});
 assert.deepEqual(f.status,[true,false]);
 assert.match(f.toasts[0],/정밀 법선/);
 assert.match(f.dialogs[0].label,/정밀 법선/);
 await f.dialogs[0].reveal();
 assert.equal(f.requested[1].path,'rig/synthetic/model/reveal');
 assert.deepEqual(f.requested[1].options,f.requested[0].options);
});

test('enhanced rig keeps existing pose, morph weights and expression motion',async()=>{
 const state={rotation:[[0,0,0,1]],weights:[.4],translation:[[0,0,0]],motion:'demo'};
 const f=fixture({state:JSON.stringify(state),motion:'demo'});
 await f.click('rig-normal');
 assert.deepEqual(JSON.parse(f.requested[0].options.body),{...state,normalMorphs:true});
 assert.equal(f.ctx.savingLook,false);
 assert.equal(f.ctx.canExport('rig-normal'),true);
 f.ctx.savingLook=true;
 assert.equal(f.ctx.canExport('rig-normal'),false);
});

test('cancelling a folder choice never marks a rig as saved or opens a receipt',async()=>{
 const {ctx,click,dialogs}=fixture();
 let saved=false;
 ctx.desk.markSaved=()=>{saved=true};
 ctx.req=async()=>({json:async()=>({cancelled:true})});
 await click('rig');
 assert.equal(saved,false);
 assert.equal(dialogs.length,0);
 assert.equal(ctx.rigExporting,false);
});
