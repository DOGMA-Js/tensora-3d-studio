import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

function fixture() {
 const text=fs.readFileSync(new URL('../static/app.js',import.meta.url),'utf8');
 const conn=text.slice(text.indexOf("let connState="),text.indexOf("function toast("));
 const req=text.slice(text.indexOf("async function req("),text.indexOf("function showBuildVersion("));
 const labels={conn:{classList:{toggle(){}}},connected:{textContent:''},hCount:{}};
 const responses=[],events={},calls=[];
 const context=vm.createContext({
  $:id=>labels[id.slice(1)],t:x=>x,key:'synthetic',history:[],samples:{},
  clearTimeout(){},setTimeout(fn,ms){if(ms===400)fn();return 1;},
  fetch:async(path,opt)=>{calls.push(path);const next=responses.shift();if(next instanceof Error)throw next;if(!next)throw Error('missing mock');return next},
  document:{hidden:false,addEventListener:(ev,fn)=>events[ev]=fn},
  window:{addEventListener:(ev,fn)=>events[ev]=fn}
 });
 vm.runInContext(conn+req,context);
 const response=(status,json={})=>({status,ok:status>=200&&status<300,json:async()=>json});
 const version=fs.readFileSync(new URL('../VERSION',import.meta.url),'utf8').trim();
 const service=response(200,{service:'TENSORA-3D-Studio/'+version});
 return {context,responses,events,calls,labels,response,service};
}
test('transient fetch retries; real health and state reconnect; 403 reports session stale',async()=>{
 const {context,responses,labels,response,service}=fixture();
 responses.push(new Error('transient'),response(200));
 await context.req('review/status');
 assert.equal(labels.connected.textContent,'로컬 연결됨');
 responses.push(new Error('offline'),new Error('offline'));
 await assert.rejects(context.req('review/status'));
 assert.equal(labels.connected.textContent,'연결 끊김');
 responses.push(service,response(200,{jobs:[],demos:{}}));
 assert.equal(await context.probeConnection(),true);
 assert.equal(labels.connected.textContent,'로컬 연결됨');
 responses.push(response(403),service);
 await assert.rejects(context.req('state'));
 assert.equal(labels.connected.textContent,'새 연결 필요');
});
test('a different service at the same port does not count as Studio',async()=>{
 const {context,responses,labels,response}=fixture();
 responses.push(response(200,{service:'not-studio'}));
 assert.equal(await context.probeConnection(),false);
 assert.equal(labels.connected.textContent,'연결 끊김');
});
test('foreground resume checks connection even if previously online; no pagehide shutdown',async()=>{
 const {context,responses,events,calls,service,response}=fixture();
 responses.push(service,response(200,{jobs:[],demos:{}}));
 assert.equal(typeof events.focus,'function');
 assert.equal(typeof events.pageshow,'function');
 assert.equal(events.pagehide,undefined);
 events.focus();
 await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(calls,['/health','/api/state']);
});

test('launcher exchanges ticket once, clears fragment, stores key only in this origin tab',async()=>{
 const source=fs.readFileSync(new URL('../static/connect.js',import.meta.url),'utf8');
 const app=fs.readFileSync(new URL('../static/app.js',import.meta.url),'utf8');
 const keyLine=app.split('\n').find(x=>x.startsWith('const key='));
 const secret='z'.repeat(43),ticket='1000.'+'a'.repeat(32)+'.'+'b'.repeat(64);
 const store=new Map(),history=[],nav=[],requests=[];
 const storage={setItem:(k,v)=>store.set(k,v),getItem:k=>store.get(k)??null};
 const context=vm.createContext({
  document:{getElementById:()=>({textContent:''})},
  location:{hash:'#'+ticket,replace:url=>nav.push(url)},
  history:{replaceState:(state,title,url)=>history.push(url)},
  sessionStorage:storage,
  fetch:async(path,opt)=>{requests.push([path,opt.body]);return {ok:true,json:async()=>({requestKey:secret})}}
 });
 vm.runInContext(source,context);
 await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(history,['/connect/']);
 assert.deepEqual(nav,['/welcome/']);
 assert.deepEqual(requests,[['/connect/',ticket]]);
 assert.equal(vm.runInNewContext(keyLine+'key',{sessionStorage:storage}),secret);
 // An ordinary same-tab reload (or legitimate same-origin cloned storage) keeps
 // the key. An independent tab/origin with only a host cookie has no key.
 assert.equal(vm.runInNewContext(keyLine+'key',{sessionStorage:storage}),secret);
 assert.equal(vm.runInNewContext(keyLine+'key',{sessionStorage:{getItem:()=>null}}),'');
});
test('direct connection page without launcher ticket never tries to authenticate',async()=>{
 const source=fs.readFileSync(new URL('../static/connect.js',import.meta.url),'utf8');
 let calls=0;
 vm.runInNewContext(source,{document:{getElementById:()=>({textContent:''})},
   location:{hash:'',replace(){}},history:{replaceState(){}},
   fetch:async()=>{calls++}});
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(calls,0);
});
