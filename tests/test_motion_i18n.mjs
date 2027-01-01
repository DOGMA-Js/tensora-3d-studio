import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const read=path=>readFileSync(new URL('../'+path,import.meta.url),'utf8');
const catalog=JSON.parse(read('presets/body-motion/catalog.json'));
function translations(){
 const window={dispatchEvent(){}};
 const document={documentElement:{},createTreeWalker:()=>({nextNode:()=>null})};
 vm.runInNewContext(read('static/i18n.js'),{window,document,NodeFilter:{SHOW_ELEMENT:1,SHOW_TEXT:4},CustomEvent:class {}});
 return window.GNM_LANG;
}

test('local app requests no third-party translation and still uses its own language',()=>{
 const page=read('static/index.html');
 assert.match(page,/<html[^>]*translate="no"/);
 assert.match(page,/<meta name="google" content="notranslate">/);
 const {t,setLanguage}=translations();
 for(const [lang,expected] of Object.entries({en:'Motion',ja:'モーション','zh-CN':'动作',ko:'모션'})){
  setLanguage(lang);assert.equal(t('모션'),expected);
 }
});

test('all motion groups, heights and arm variants have localized display strings',()=>{
 const {t,setLanguage}=translations();
 const labels=new Set(['전신 모션','모션 검색','굽 높이','왼발 지지','보행 주기','실행 파일 선택','전력질주','의상과 신발','헤어 편집','기준 체형 비교','현재 체형 비교','전체 관절 선택','체형 조형','기본 리그','체형 맞춤 리그','재질 도구','재질과 리깅 저장']);
 for(const group of catalog.groups){
  labels.add(group.title);labels.add(group.description);
  for(const v of group.variants){
   if(v.description)labels.add(v.description);
   if(v.armLabel)labels.add(v.armLabel);
   for(const part of v.label.split(' · '))labels.add(part);
  }
 }
 for(const lang of ['en','ja','zh-CN']){
  setLanguage(lang);
  for(const source of labels){
   assert.ok(t(source),source);
   assert.doesNotMatch(t(source),/[가-힣]/,lang+' '+source);
  }
  assert.doesNotMatch(t('오른발 {0}% · {1}',20,t('중간 디딤')),/[가-힣{}]/);
 }
});
