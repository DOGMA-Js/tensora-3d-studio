// Preview controls are transient. Generation settings are snapshotted only on Create.
const earKey='tensora.lab.ear-trace.v1';
export function earMode(settings){
 return settings?.autoEars===true?'auto':null;
}
export function earTraceEnabled(){
 const control=globalThis.document?.getElementById?.('lab-earTrace');
 if(control?.closest?.('.genTool'))return control.checked&&!control.closest('[data-feature-hidden]');
 try{return JSON.parse(localStorage.getItem(earKey))===true}catch{return false}
}
const settingsKey='tensora.lab.settings.v1',historyKey='tensora.lab.comparisons.v1';
const by=id=>document.getElementById(id);
const t=(...args)=>window.GNM_LANG.t(...args);
const features=[
 {id:'guide',name:'좌우 대칭 가이드'},
 {id:'light',name:'텍스처 조명 비교'}
];
export function normalizeLab(raw){
 return Object.fromEntries(features.map(({id})=>[id,raw?.[id]===true]));
}
export function labView(flags,after,look,reliefLevel){
 const override=after&&flags.light&&look==='texture';
 return {guide:after&&flags.guide,override,level:override?(reliefLevel===100?0:100):reliefLevel};
}
const limbLabels={photo:'사진 유지',female:'여성 기본형',male:'남성 기본형'};
const hairStyleLabels={straight:'단정한 생머리',bob:'시크 단발',layered:'살롱 레이어드',equal30:'균일 30cm'};
const hairPartingLabels={part50:'5:5 중앙','part60-left':'6:4 왼쪽','part60-right':'6:4 오른쪽'};
const hairColorLabels={brown:'다크브라운',black:'내추럴 블랙',blonde:'애쉬 블론드'};
const hairQualityLabels={standard:'표준 (경량)',high:'고품질 GPU (정밀 스트랜드)',ultra:'울트라 GPU (초정밀 스트랜드)'};
export function normalizeHairV10(raw){
 const pick=(labels,k,fallback)=>typeof raw?.[k]==='string'&&Object.hasOwn(labels,raw[k])?raw[k]:fallback;
 return {
  enabled:raw?.enabled===true,
  style:pick(hairStyleLabels,'style','bob'),
  parting:pick(hairPartingLabels,'parting','part50'),
  color:pick(hairColorLabels,'color','brown'),
  quality:pick(hairQualityLabels,'quality','standard')
 };
}
export function hairV10Headers(hair){
 if(!hair?.enabled)return {};
 return {
  'X-Studio-Hair-V10':'1',
  'X-Studio-Hair-Style':hair.style,
  'X-Studio-Hair-Parting':hair.parting,
  'X-Studio-Hair-Color':hair.color,
  'X-Studio-Hair-Quality':hair.quality
 };
}
function hairV10Panel(){
 const group=(id,label,labels)=>`<div class="limbRow" role="radiogroup" aria-label="${label}"><span>${label}</span>
    ${Object.entries(labels).map(([k,name])=>`<label><input type="radio" name="lab-hair-${id}" value="${k}"><span>${name}</span></label>`).join('')}</div>`;
 return `<div class="labOptions labGeneration">
  <div class="labRow"><div><label for="lab-hairV10">헤어 물리 생성</label><span>다음 생성부터</span>
   <p class="sub" id="labHairV10Hint">모발을 두피 표면에 따라 모아 두상에 맞춘 독립 헤어 메시를 함께 생성합니다. 전신+얼굴과 얼굴 단독에 적용되며 원본 두상·리깅 메시는 유지됩니다. 다시 생성해야 합니다.</p></div>
   <input id="lab-hairV10" type="checkbox" role="switch" aria-describedby="labHairV10Hint"></div>
  <div id="labHairV10Options" hidden>
   ${group('style','스타일',hairStyleLabels)}
   ${group('parting','가르마',hairPartingLabels)}
   ${group('color','색상',hairColorLabels)}
   ${group('quality','뷰어 품질',hairQualityLabels)}
   <p class="sub">고품질 GPU는 4,096개 정밀 스트랜드와 이방성 모발 쉐이더를 사용합니다. 울트라 GPU는 10,240개 초정밀 가닥으로 외장 GPU가 권장됩니다.</p>
  </div></div>`;
}
export function normalizeLimbs(raw){
 const style=id=>typeof raw?.[id]==='string'&&Object.hasOwn(limbLabels,raw[id])?raw[id]:'female';
 const hand=style('hand'),foot=style('foot');
 return {enabled:raw?.enabled===true&&(hand!=='photo'||foot!=='photo'),hand,foot,shape:raw?.shape!==false};
}
export function limbHeaders(limbs){
 if(!limbs.enabled)return {};
 return {'X-Studio-Limb-Preset':'sculpt-v2','X-Studio-Hand-Texture':limbs.hand,
  'X-Studio-Foot-Texture':limbs.foot,'X-Studio-Limb-Shape':limbs.shape?'1':'0'};
}
const chestFeatures=[
 {id:'axillaGuard',name:'겨드랑이 음영 분리',header:'X-Studio-Axilla-Guard'},
];
export function normalizeChestLab(raw){
 return Object.fromEntries(chestFeatures.map(({id})=>[id,raw?.[id]===true]));
}
export function chestLabHeaders(chest,auto){
 return Object.fromEntries(chestFeatures.filter(f=>auto===true&&chest[f.id]===true).map(f=>[f.header,'1']));
}
function limbPanel(){
 return `<div class="labOptions labGeneration">
  <div class="labRow"><div><label for="lab-limbs">손발 프리셋</label><span>다음 전신 생성부터</span>
   <p class="sub" id="labLimbHint">손목과 발목에서 피부색을 자동으로 맞춥니다. 현재 모델은 유지됩니다.</p></div>
   <input id="lab-limbs" type="checkbox" role="switch" aria-describedby="labLimbHint"></div>
  <div id="labLimbOptions" hidden>
   ${[['hand','손'],['foot','발']].map(([part,label])=>`<div class="limbRow" role="radiogroup" aria-label="${label}"><span>${label}</span>
    ${Object.entries(limbLabels).map(([id,name])=>`<label><input type="radio" name="lab-${part}" value="${id}"><span>${name}</span></label>`).join('')}</div>`).join('')}
   <label class="limbSculpt"><input id="labLimbShape" type="checkbox"><span>프리셋 모양도 적용</span></label>
   <p class="sub">발 모양을 적용하면 발가락이 분리됩니다. 체크를 끄면 텍스처만 바뀝니다.</p>
  </div></div>`;
}
// The timeline refers to verified examples, not the user's current job.
// Keep the original controls mounted so closing a group never resets an option.
const comparisonLabels={
 earTrace:['기존 추정','윤곽 추적'],
 autoEars:['자동 복원 전','자동 복원 후'],hairV10:['원본 두상','단발'],
 limbs:['사진 유지','발 프리셋'],light:['기본 조명','원본 색상'],
 region:['보정 전','주변색 보정'],
 adaptiveRig:['기본 리그','체형 맞춤 리그'],
 bustTopo:['기본 메시','중앙 사각면']
};
function experiment(id,body,date=''){
 const [before,after]=comparisonLabels[id]||['적용 전','적용 후'];
 const picture=(side,label)=>`<figure><img loading="lazy" decoding="async" width="600" height="434"
     src="/static/lab-examples/${id}-${side}.${id==='bustTopo'&&side===1?'png':'jpg'}" alt="${label}"><figcaption>${label}</figcaption></figure>`;
 return `<div class="labExperiment" data-experiment="${id}">
  ${date?`<div class="labDate"><time datetime="${date}+09:00">${date.slice(5,10).replace('-','.')} · ${date.slice(11)}</time></div>`:''}
  ${body}
  <details class="labExample">
   <summary><i data-i="Images" aria-hidden="true"></i><span>전후 비교</span><i data-i="ChevronDown" aria-hidden="true"></i></summary>
   <div class="labPictures">${picture(0,before)}${picture(1,after)}
    <input hidden type="range" min="0" max="100" value="50" aria-label="비교 경계 이동">
    <div class="labDivider" aria-hidden="true"></div>
   </div>
   <button type="button" class="labOverlay" data-no-i18n aria-pressed="false">겹쳐 보기</button>
  </details>
 </div>`;
}
function group(id,icon,title,hint,contents){
 return `<details class="labGroup" id="labGroup-${id}">
  <summary><i data-i="${icon}" aria-hidden="true"></i>
   <span class="labHeading"><strong>${title}</strong><small>${hint}</small></span>
   <span class="labCount" data-no-i18n></span><i data-i="ChevronDown" aria-hidden="true"></i>
  </summary><div class="labContents">${contents}</div>
 </details>`;
}
export function generationTools(){
 return `<div class="genTool"><label><input id="lab-earTrace" type="checkbox">귀 윤곽 추정</label>
 <p class="sub">측면 사진으로 귀 끝과 귓바퀴를 추정합니다. 생성 후 귀 윤곽을 직접 맞출 수 있습니다.</p>
 <button type="button" id="fitTracedEars" hidden>귀 윤곽 맞추기</button></div>
 <div class="genTool"><label><input id="lab-autoEars" type="checkbox" role="switch">뾰족귀 자동 복원</label>
 <p class="sub">뾰족한 귀가 감지되면 모양을 맞춘 후 귀에만 사진을 입힙니다.</p></div>
 <div class="genTool" id="axillaOption"><label><input id="lab-axillaGuard" type="checkbox">겨드랑이 음영 분리</label>
 <p class="sub">전신 자동 보정 시 겨드랑이 그림자가 가슴에 번지지 않게 합니다.</p></div>`;
}
export function sculptTools(){
 return `<button type="button" id="openAtlasV5" data-body-only aria-expanded="false" aria-controls="atlasV5Panel">
  <i data-i="SlidersHorizontal"></i>체형 조형<i data-i="ChevronDown"></i>
 </button>
 <section id="atlasV5Panel" aria-labelledby="openAtlasV5" hidden></section>
 <div class="scFinishGrid">
 <button type="button" id="openLimbs" data-body-only aria-haspopup="dialog"><i data-i="PersonStanding"></i>손발 프리셋</button>
 <button type="button" id="openRepair" aria-haspopup="dialog"><i data-i="Image"></i>부분 텍스처 보정</button>
 <button type="button" id="openDelight" data-body-only aria-haspopup="dialog"><i data-i="Sparkles"></i>인체 디라이팅</button>
 </div>
 <label class="scGuide"><input id="lab-guide" type="checkbox">좌우 대칭 가이드</label>
 <details data-body-only class="nextGeneration"><summary>다음 모델 생성 설정</summary>
 <label><input type="checkbox" id="atlasPrefit" aria-describedby="atlasOrderHint">텍스처를 입히기 전에 사진에 맞추기</label>
 <p class="sub" id="atlasOrderHint">전신 자동 보정에 체형 조형을 적용합니다.</p>
 <label><input type="checkbox" id="lab-humanDelight">인체 디라이팅</label>
 ${limbPanel()}
 </details>`;
}
export function promotedExamples(){
 const examples={earTrace:'귀 윤곽 추정',autoEars:'뾰족귀 자동 복원',axillaGuard:'겨드랑이 음영 분리',limbs:'손발 프리셋',region:'부분 텍스처 보정',humanDelight:'인체 디라이팅',guide:'좌우 대칭 가이드',light:'텍스처 조명 비교'};
 return '<details class="toolGallery"><summary>기능별 전후 비교</summary>'+Object.entries(examples).map(([id,title])=>experiment(id,'<strong>'+title+'</strong>')).join('')+'</details>';
}
// Settings and the inspector share one exclusive choice. The GNM option is
// the shipped default, not another experiment in the Lab activity counter.
const rigRows=[['rigDefault','rigAdaptive','rigSummary','rigHint','rigTitle'],
               ['labDefaultRig','lab-adaptiveRig','labRigSummary','labRigHint','labRigTitle'],
               ['paneDefaultRig','paneAdaptiveRig','paneRigSummary','paneRigHint','paneRigTitle']];
const rigText={
 ko:['전신 리그','기본 리그','체형 맞춤 리그','정적 메시','한 번에 하나만 켤 수 있습니다. 둘 다 끄면 전신 포즈·표정과 모션이 꺼집니다. 일반 GLB와 OBJ 저장은 유지됩니다.','리그를 불러오는 동안에는 변경할 수 없습니다.','모션이나 조형을 종료하고 편집한 포즈를 저장하거나 초기화한 뒤 전환하세요.','부위·리깅 탭에서 전신 리그를 켜세요.'],
 en:['Body rig','Basic rig','Adaptive rig','Static mesh','Choose one rig. Turn both off to disable body poses, expressions and motion. Standard GLB and OBJ exports remain available.','Wait for the rig to finish loading.','Exit motion or sculpting and save or reset any pose edits before switching.','Enable a body rig in the Rigging tab.'],
 ja:['全身リグ','標準リグ','体型適応リグ','静的メッシュ','選択できるリグは1つです。両方をオフにすると全身のポーズ・表情・モーションは無効になります。通常のGLBとOBJは保存できます。','リグの読み込み中です。','モーションや造形を終了し、編集したポーズを保存またはリセットしてください。','リギングタブで全身リグを有効にしてください。'],
 'zh-CN':['全身绑定','基础绑定','体型适配绑定','静态网格','一次只能开启一种绑定。全部关闭后，全身姿势、表情和动作将停用，仍可导出普通 GLB 和 OBJ。','请等待绑定加载完成。','请退出动作或雕刻模式，并保存或重置编辑过的姿势。','请在绑定选项卡中开启全身绑定。']
};
function rigLabels(){return rigText[globalThis.window?.GNM_LANG?.current?.()]||rigText.ko}
export function rigPanel(page='general'){
 const [a,b,status,hint,title]=rigRows[page==='pane'?2:page==='lab'?1:0],words=rigLabels();
 return `<section class="rigOptions" data-no-i18n aria-labelledby="${title}">
  <div class="between"><strong id="${title}">${words[0]}</strong><output id="${status}" aria-live="polite"></output></div>
  <div class="labRow"><label id="${a}Label" for="${a}">${words[1]}</label>
   <input id="${a}" type="checkbox" role="switch" aria-describedby="${hint}"></div>
  <div class="labRow"><label id="${b}Label" for="${b}">${words[2]}</label>
   <input id="${b}" type="checkbox" role="switch" aria-describedby="${hint}"></div>
  <p class="sub" id="${hint}">${words[4]}</p>
 </section>`;
}
const rigTools=[
 ['rigDirectManipulation','리그 직접 드래그','끌면 화면 평면에서 움직입니다. 연동 모드에서 끌던 중 Shift를 누르고 시작점 주위를 돌리면 비틀립니다. Alt는 시점 회전입니다.'],
 ['rigLinkedMotion','팔·머리 관절 연동','드래그와 관절 회전 슬라이더에서 같은 쪽 어깨·팔꿈치·손목 또는 머리와 목이 함께 움직입니다.'],
 ['rigPointEditor','관절 정밀 조절','골격의 점을 클릭해 그 자리에서 선택한 관절만 0.1° 단위로 조절합니다.'],
 ['rigExtendedPicking','전체 관절 선택','부위 목록과 골격에서 108개 본을 선택합니다. 회색 보조 본 44개는 화살표 뒤의 제어 관절로 조절합니다. 겹친 점은 반복 클릭하세요.']
];
function rigToolRows(){
 return rigTools.map(([id,name,hint])=>`<div class="labRow">
  <div><label for="lab-${id}">${name}</label><span>전신 · 즉시 적용</span>
   <p class="sub" id="hint-${id}">${hint}</p></div>
  <input id="lab-${id}" type="checkbox" role="switch" aria-describedby="hint-${id}">
 </div>`).join('');
}
const portraitTools=[
 ['cameraDistance','촬영 거리 보정','Distance'],
 ['textureProjection','텍스처 투영','Texture-Projection'],
 ['viewShape','얼굴 입체 복원','View-Shape'],
 ['photoBlend','사진 경계 보정','Photo-Blend'],
 ['neckTilt','목 기울기 보정','Neck-Tilt'],
 ['clearCornea','각막 표현 개선','Clear-Cornea'],
];
function portraitPanel(){
 return portraitTools.map(([id,label])=>{
  const scope=id==='textureProjection'?'전신과 얼굴 · 다시 생성':id==='cameraDistance'?'얼굴 및 전신 · 다시 생성':id==='neckTilt'?'얼굴 단독 · 측면 사진 필요':'얼굴 단독 · 다시 생성';
  const hint=['viewShape','photoBlend','neckTilt'].includes(id)
   ?'<p class="sub">형상 반영률을 0%보다 높게 설정하고 다시 생성하세요.</p>':'';
  return `<div class="labRow"><div><label for="lab-${id}">${label}</label><span>${scope}</span>${hint}</div>
   <input id="lab-${id}" type="checkbox" role="switch"></div>`;
 }).join('');
}
export function labPanel(){
 return `<section id="labPrefs" hidden aria-labelledby="labChoice">
  <div class="labOverview">
   <strong id="labSummary" data-no-i18n></strong>
   <button type="button" id="labExpand" data-no-i18n aria-controls="labSections">모두 펼치기</button>
   <button type="button" id="labReset">실험실 초기화</button>
  </div>
  <p id="labError" class="sub" role="status" hidden></p>
  <div id="labSections">
  ${group('head','ScanFace','얼굴과 헤어','변경한 설정은 메시를 새로 생성할 때 적용됩니다.',`
   ${portraitPanel()}
   ${experiment('hairV10',hairV10Panel(),'2026-12-28T22:24')}
   ${experiment('hairAtelier',`<div class="labRow"><div><label for="lab-hairAtelier">헤어 편집</label><span>현재 모델 · 즉시 적용</span>
    <p class="sub" id="labAtelierHint">왼쪽 헤어 아이콘으로 포니테일 등 11가지 스타일을 편집합니다. 원본과 작업 기록은 유지됩니다. 설정을 끄면 적용한 헤어가 사라집니다.</p>
    </div><input id="lab-hairAtelier" type="checkbox" role="switch" aria-describedby="labAtelierHint"></div>`,'2026-12-30T00:08')}
   <div class="labRow">
    <div><label for="lab-keepAppliedHair">적용한 헤어 유지</label><span>현재 탭 · 재생성 필요 없음</span>
     <p class="sub" id="keepAppliedHairHint">헤어 편집을 켜고 헤어를 적용하세요. 메뉴를 옮기거나 같은 모델을 다시 열면 마지막으로 적용한 헤어를 보여 줍니다. 끄면 기억한 헤어와 복원된 미리보기를 지웁니다. 원본과 작업 기록은 바뀌지 않습니다.</p></div>
    <input id="lab-keepAppliedHair" type="checkbox" role="switch" aria-describedby="keepAppliedHairHint">
   </div>
  `)}
  ${group('body','PersonStanding','전신','다중 시점 깊이 추정 · 전신 리그',`
   ${experiment('photoDepth',`<div class="labRow">
    <div><label for="lab-photoDepth">다중 시점 깊이 추정</label><span>다음 전신+얼굴 자동 보정부터</span>
     <p class="sub" id="labDepthHint">그림자 대신 정면·사선·측면의 윤곽으로 깊이를 추정합니다. 가려지거나 서로 맞지 않는 곳은 유지합니다. 겨드랑이 음영 분리와 디라이팅은 별도입니다. 다시 생성해야 합니다.</p>
    </div>
    <input id="lab-photoDepth" type="checkbox" role="switch" aria-describedby="labDepthHint">
   </div>`,'2026-12-28T15:19')}
   ${experiment('adaptiveRig',rigPanel('lab'),'2026-12-30T01:00')}
   <p class="sub">부위 · 리깅에서 골격 표시를 켜세요. 재생성 없이 사용할 수 있으며 실험을 꺼도 편집한 포즈는 유지됩니다.</p>
   ${rigToolRows()}
  `)}
  ${group('mesh','Layers3','가슴 메시와 내보내기','메시 보강',`
   ${experiment('bustTopo',`<div class="labRow">
    <div><label for="lab-bustTopo">가슴 보강 토폴로지 복원</label><span>전신+얼굴 완료 작업에서 별도 GLB 저장</span>
     <p class="sub" id="topoHint">자동 보정 결과와 원본 사진 00·01·02·06·07이 필요합니다. 원본은 유지합니다. 보강 사본은 골격 포즈 전용이며 표정·조형·기존 작업으로 다시 열기는 지원하지 않습니다.</p>
     <p class="sub" id="topoLimit">체형에 비해 가슴이 매우 큰 경우 사진 속 크기와 형태를 그대로 복원하지 못합니다.</p>
    </div>
    <input id="lab-bustTopo" type="checkbox" role="switch" aria-describedby="topoHint topoLimit">
   </div>`,'2026-12-29T00:01')}
   <div class="labOptions labGeneration" id="labChestNotice">
   <div class="labRow"><div><strong>가슴 입체 보정</strong>
    <p class="sub">실험적 기능이며 아직 구현이 충분하지 않습니다.</p>
   </div></div>
  </div>
  `)}
  ${group('sculpt','SlidersHorizontal','조형','사진 맞춤 · 부분 보정',`
   <div class="labRow">
    <div><label for="lab-photoFit">사진 맞춤</label>
     <p class="sub" id="photoFitHint">조형 탭에서 사진 외곽선을 기준으로 모델을 맞춥니다. 기존 작업도 열 수 있습니다.</p></div>
    <input id="lab-photoFit" type="checkbox" role="switch" aria-describedby="photoFitHint">
   </div>
   <button type="button" id="launchPhotoFit" hidden>사진 맞춤 열기</button>
   <div class="labRow">
    <div><label for="lab-continuousRegionPaint">부분 텍스처 연속 보정</label>
     <p class="sub" id="continuousRegionPaintHint">다음에 부분 보정을 열면 한 사본에 10회 넘게 적용할 수 있습니다. 기존 모델도 재생성 없이 사용합니다. 저장하면 작업 기록에 새 사본 하나가 남습니다.</p></div>
    <input id="lab-continuousRegionPaint" type="checkbox" role="switch" aria-describedby="continuousRegionPaintHint">
   </div>
  `)}
  ${group('history','History','작업 기록','작업 기록 삭제',`
   <div class="labRow">
    <div><label for="lab-historyDelete">작업 기록 삭제</label>
     <p class="sub" id="historyDeleteHint">작업 기록에서 개별 또는 여러 작업을 선택해 복구 폴더로 옮길 수 있습니다.</p></div>
    <input id="lab-historyDelete" type="checkbox" role="switch" aria-describedby="historyDeleteHint">
   </div>
   <div class="labRow">
    <div><label for="lab-stableRigLoading">리깅 중 모델 유지</label><span>다음 작업 열기부터</span>
     <p class="sub" id="stableRigLoadingHint">기존 모델을 유지하며 새 메시를 엽니다. 전신은 관절을 먼저 준비하고 리깅 탭에서 표정과 형태를 불러옵니다. 재생성은 필요 없습니다.</p></div>
    <input id="lab-stableRigLoading" type="checkbox" role="switch" aria-describedby="stableRigLoadingHint">
   </div>
  `)}
  ${group('workspace','SlidersHorizontal','작업 화면','도구 팝업',`
   <div class="labRow">
    <div><label for="lab-floatingPanels">도구 팝업</label>
     <p class="sub" id="floatingPanelsHint">메시 생성, 조형, 부위 · 리깅, 모션 탭을 모델 위로 끌어 놓으세요. 팝업 제목을 끌어 이동하고 패널 복귀로 되돌릴 수 있습니다.</p></div>
    <input id="lab-floatingPanels" type="checkbox" role="switch" aria-describedby="floatingPanelsHint">
   </div>
   <div class="labRow">
    <div><label for="lab-exportFolder">저장 폴더 직접 선택</label>
     <p class="sub" id="exportFolderHint">모델을 내보낼 때마다 Windows에서 저장할 폴더를 고릅니다.</p></div>
    <input id="lab-exportFolder" type="checkbox" role="switch" aria-describedby="exportFolderHint">
   </div>
  `)}
  </div>
  <details id="labLog"><summary>최근 비교 기록</summary><ol></ol></details>
 </section>`;
}
function labSections(){
 return [...by('labPrefs').querySelectorAll('.labGroup')];
}
function updateGroups(){
 let total=0,selected=0;
 for(const section of labSections()){
  const switches=[...section.querySelectorAll('input[role=switch]')].filter(input=>input.id!=='labDefaultRig');
  const checked=switches.filter(input=>input.checked&&!input.disabled).length;
  total+=switches.length;selected+=checked;
  const badge=section.querySelector('.labCount');
  badge.textContent=checked+' / '+switches.length;
  badge.setAttribute('aria-label',t('{0}개 중 {1}개 선택',switches.length,checked));
  section.classList.toggle('hasSelection',checked>0);
 }
 by('labSummary').textContent=t('전체 {0}개 · 선택 {1}개',total,selected);
}
function setupGroups(){
 const sections=labSections();
 if(!sections.length)return;
 const toggle=by('labExpand');
 const sync=()=>{
  const allOpen=sections.every(s=>s.open);
  toggle.textContent=t(allOpen?'모두 접기':'모두 펼치기');
  toggle.setAttribute('aria-expanded',String(allOpen));
 };
 toggle.onclick=()=>{
  const expand=sections.some(s=>!s.open);
  for(const section of sections)section.open=expand;
  sync();
 };
 for(const section of sections){
  section.ontoggle=sync;
  setupExamples(section);
 }
 sync();
}
export function setupExamples(section){
  for(const example of section.querySelectorAll('.labExample')){
   const pictures=example.querySelector('.labPictures');
   const slider=pictures.querySelector('input');
   const overlay=example.querySelector('.labOverlay');
   overlay.textContent=t(slider.hidden?'겹쳐 보기':'나란히 보기');
   overlay.onclick=()=>{
    const active=pictures.classList.toggle('overlaid');
    overlay.setAttribute('aria-pressed',String(active));
    overlay.textContent=t(active?'나란히 보기':'겹쳐 보기');
    slider.hidden=!active;
    if(active)slider.focus({preventScroll:true});
   };
   slider.oninput=()=>pictures.style.setProperty('--split',slider.value+'%');
   example.ontoggle=()=>{
    if(example.open)example.scrollIntoView({block:'nearest'});
   };
  }
}
export function createLab(refresh,rigOptions={}){
 let error=false;
 function read(key){
  try{return JSON.parse(localStorage.getItem(key))}
  catch{error=true;return null}
 }
 function write(key,data){
  try{localStorage.setItem(key,JSON.stringify(data))}
  catch{error=true}
 }
 const photoFitKey='tensora.lab.photo-match.v1';
 const policy=rigOptions.policy;
 const allowed=id=>policy?.enabled(id)??true;
 const initial=(id,value)=>policy?policy.initial(id,value):value===true;
 const inLab=id=>policy?.items.has(id)?policy.experimental(id):true;
 let photoFit=initial('photoFit',read(photoFitKey));
 const savedPrefs=read(settingsKey)||{};
 const prefs={...savedPrefs};
 for(const id of [...rigTools.map(r=>r[0]),'floatingPanels','exportFolder','hairAtelier','keepAppliedHair','historyDelete','continuousRegionPaint','stableRigLoading','autoEars','humanDelight','guide','light','photoDepth'])
  prefs[id]=initial(id,prefs[id]);
 prefs.chest={...prefs.chest,axillaGuard:initial('axillaGuard',prefs.chest?.axillaGuard)};
 prefs.hairV10={...prefs.hairV10,enabled:initial('hairV10',prefs.hairV10?.enabled)};
 prefs.limbs={...prefs.limbs,enabled:initial('limbs',prefs.limbs?.enabled)};
 const portrait=Object.fromEntries(portraitTools.map(([id])=>[id,initial(id,prefs[id])]));
 const photoEnabled=id=>allowed(id)&&portrait[id]===true;
 function portraitHeaders(dual){
  if(dual)return {};
  return Object.fromEntries(portraitTools.filter(([id])=>id!=='cameraDistance'&&id!=='textureProjection'&&photoEnabled(id))
   .map(([, ,header])=>['X-Studio-'+header,'1']));
 }
 const tools=Object.fromEntries(rigTools.map(([id])=>[id,prefs?.[id]===true]));
 let floatingPanels=prefs?.floatingPanels===true,exportFolder=prefs?.exportFolder===true;
 let hairAtelier=prefs?.hairAtelier===true;
 let keepAppliedHair=prefs?.keepAppliedHair===true;
 let historyDelete=prefs?.historyDelete===true;
 let continuousRegionPaint=prefs?.continuousRegionPaint===true;
 let stableRigLoading=prefs?.stableRigLoading===true;
 let autoEars=prefs?.autoEars===true;
 let chest=normalizeChestLab(prefs?.chest),humanDelight=prefs?.humanDelight===true;
 const rigKey='tensora.lab.rig.274';
 const modeKey='tensora.body-rig.v1';
 const stored=read(modeKey);
 let rigMode=['gnm','adaptive','none'].includes(stored)?stored:(initial('adaptiveRig',read(rigKey))?'adaptive':'gnm');
 if(!allowed('adaptiveRig')&&rigMode==='adaptive')rigMode='gnm';
 function renderRig(){
  const words=rigLabels(),locked=!!rigOptions.locked?.();
  const sheet=by('feature-refitA12F');
  if(sheet)sheet.disabled=locked;
  for(const [a,b,status,hint,title] of rigRows){
   if(!by(a)||!by(b))continue;
   by(a).checked=rigMode==='gnm';
   by(b).checked=rigMode==='adaptive';
   by(a).disabled=by(b).disabled=locked;
   by(title).textContent=words[0];
   by(a+'Label').textContent=words[1];by(b+'Label').textContent=words[2];
   by(status).textContent=rigMode==='none'?words[3]:rigMode==='gnm'?words[1]:words[2];
   by(hint).textContent=locked?words[rigOptions.loading?.()?5:6]:words[4];
   by(hint).hidden=hint==='paneRigHint'&&!locked&&rigMode!=='none';
  }
 }
 function switchRig(next){
  if(next==='adaptive'&&!allowed('adaptiveRig'))return false;
  if(next===rigMode)return true;
  if(rigOptions.locked?.()){render();return false}
  const previous=rigMode;rigMode=next;write(modeKey,next);
  write(rigKey,next==='adaptive');
  rigOptions.changed?.(next,previous);return true;
 }
 const topoKey='tensora.lab.bust-topology.v1';
 let bustTopo=initial('bustTopo',read(topoKey));
 const atlasKey='tensora.lab.atlas-v5.v1';

 const prefitKey='tensora.lab.atlas-prefit.v1';
 let atlasPrefit=read(atlasKey)===true&&read(prefitKey)!==false;
 let photoDepth=prefs?.photoDepth===true;
 let flags=normalizeLab(prefs),limbs=normalizeLimbs(prefs?.limbs),hairV10=normalizeHairV10(prefs?.hairV10),combined=false;
 function syncLink(dual){
  combined=dual;
  const topo=by('topoExport');
  if(topo)topo.hidden=!dual||!bustTopo||rigMode==='none';
 }
 const saved=read(historyKey);
 const log=Array.isArray(saved)?saved.filter(r=>r&&typeof r.id==='string'&&
  typeof r.build==='string'&&Number.isFinite(r.time)&&['texture','wire','clay'].includes(r.look)&&
  ['base','model'].includes(r.selected)&&Number.isInteger(r.level)&&r.level>=0&&r.level<=100).slice(0,40):[];
 const enabled=()=>features.some(f=>flags[f.id]);
 function describe(r){
  const names=features.filter(f=>r[f.id]===true).map(f=>t(f.name));
  const mode=t({texture:'텍스처',clay:'클레이',wire:'와이어'}[r.look]);
  return [names.join(' + ')||t('기본 보기'),mode+(r.look==='texture'?' '+r.level+'%':''),
   t(r.selected==='base'?'보정 전':'결과 메시')].join(' · ');
 }
 function render(){
  syncLink(combined);
  by('wbInspector')?.toggleAttribute?.('data-wb-popups',floatingPanels);
  for(const id of ['chooseExportFolder','av-folder','lab-exportFolder']){
   const check=by(id);
   if(check)check.checked=exportFolder;
  }
  if(by('lab-limbs')){
  by('lab-limbs').checked=limbs.enabled;
  by('labLimbOptions').hidden=!limbs.enabled;
  by('labLimbShape').checked=limbs.shape;
  for(const input of by('labLimbOptions').querySelectorAll('input[type=radio]')){
   const key=input.name.slice(4),other=key==='hand'?'foot':'hand';
   input.checked=limbs[key]===input.value;
   input.disabled=input.value==='photo'&&limbs[other]==='photo';
  }
  by('lab-guide').checked=flags.guide;
  by('lab-axillaGuard').checked=chest.axillaGuard;
  by('lab-humanDelight').checked=humanDelight;
  by('atlasPrefit').checked=atlasPrefit;
  by('lab-earTrace').checked=initial('earTrace',read(earKey));
  by('lab-autoEars').checked=autoEars;
  }
  renderRig();
  if(!by('labPrefs'))return;
  for(const [id] of rigTools)by('lab-'+id).checked=tools[id];
  by('lab-floatingPanels').checked=floatingPanels;
  by('lab-hairAtelier').checked=hairAtelier;
  by('lab-keepAppliedHair').checked=keepAppliedHair;
  by('lab-hairV10').checked=hairV10.enabled;
  by('labHairV10Options').hidden=!hairV10.enabled;
  for(const input of by('labHairV10Options').querySelectorAll('input[type=radio]')){
   const key=input.name.slice(9);
   input.checked=hairV10[key]===input.value;
  }
  for(const [id] of portraitTools)by('lab-'+id).checked=photoEnabled(id);
  if(by('textureOptions'))by('textureOptions').hidden=!photoEnabled('textureProjection');
  if(by('distanceOptions'))by('distanceOptions').hidden=!photoEnabled('cameraDistance');
  by('lab-photoDepth').checked=photoDepth;
  by('lab-bustTopo').checked=bustTopo;
  by('lab-photoFit').checked=photoFit;
  by('lab-continuousRegionPaint').checked=continuousRegionPaint;
  by('lab-historyDelete').checked=historyDelete;
  by('lab-stableRigLoading').checked=stableRigLoading;
  by('launchPhotoFit').hidden=!photoFit;
  policy?.refresh();
  const options={...tools,...portrait,hairAtelier,keepAppliedHair,bustTopo,hairV10:hairV10.enabled,photoDepth,photoFit,continuousRegionPaint,historyDelete,floatingPanels,exportFolder,stableRigLoading};
  by('labReset').disabled=(by('feature-refitA12F')?.checked||inLab('adaptiveRig')&&rigMode!=='gnm')?!!rigOptions.locked?.():
   !policy?.gateActive()&&!Object.entries(options).some(([id,value])=>inLab(id)&&value);
  updateGroups();
  by('labError').hidden=!error;
  if(error)by('labError').textContent=t('이 브라우저에서는 실험 설정이나 기록을 저장할 수 없습니다.');
  const list=by('labLog').querySelector('ol');
  list.replaceChildren();
  if(!log.length)list.textContent=t('아직 비교 기록이 없습니다.');
  for(const r of log){
   const row=document.createElement('li'),info=document.createElement('small');
   row.textContent=describe(r);
   info.textContent=[new Date(r.time).toLocaleString(window.GNM_LANG.current()),r.id.slice(0,8),r.build].join(' · ');
   row.append(info);list.append(row);
  }
 }
 function persist(){
  const next={...tools,...portrait,...flags,limbs,hairV10,hairAtelier,keepAppliedHair,autoEars,chest,humanDelight,photoDepth,historyDelete,floatingPanels,exportFolder,continuousRegionPaint,stableRigLoading};
  for(const id of Object.keys(next)){
   if(policy?.blocked(id==='chest'?'axillaGuard':id))next[id]=savedPrefs[id];
  }
  write(settingsKey,next);
  render();refresh();
 }
 function bindRig(){
  for(const [a,b] of rigRows){
   if(!by(a)||!by(b))continue;
   by(a).onchange=e=>{switchRig(e.target.checked?'gnm':'none');render()};
   by(b).onchange=e=>{switchRig(e.target.checked?'adaptive':'none');render()};
  }
 }
 function setExportFolder(e){exportFolder=e.target.checked;persist()}
 function bindWorkspace(){
  if(by('chooseExportFolder'))by('chooseExportFolder').onchange=setExportFolder;
  bindRig();
  by('lab-guide').onchange=e=>{flags.guide=e.target.checked;persist()};
  by('lightCompare').onclick=()=>{
   if(!document.querySelector('[data-look="texture"].selected')){
    document.querySelector('[data-look="texture"]').click();flags.light=true;
   }else flags.light=!flags.light;
   persist();
  };
  by('lab-axillaGuard').onchange=e=>{chest.axillaGuard=e.target.checked;persist()};
  by('lab-humanDelight').onchange=e=>{humanDelight=e.target.checked;persist()};
  by('atlasPrefit').onchange=e=>{atlasPrefit=e.target.checked;write(atlasKey,atlasPrefit);write(prefitKey,atlasPrefit);render()};
  const change=part=>{limbs=normalizeLimbs({...limbs,...part});persist()};
  by('lab-limbs').onchange=e=>change({enabled:e.target.checked});
  by('labLimbShape').onchange=e=>change({shape:e.target.checked});
  for(const input of by('labLimbOptions').querySelectorAll('input[type=radio]'))
   input.onchange=()=>change({[input.name.slice(4)]:input.value});
  by('lab-earTrace').onchange=e=>{write(earKey,e.target.checked);render();refresh()};
  by('lab-autoEars').onchange=e=>{autoEars=e.target.checked;persist()};
  render();
 }
 function attach(){
  setupGroups();
  for(const [id] of rigTools)by('lab-'+id).onchange=e=>{tools[id]=e.target.checked;persist()};
  by('lab-exportFolder').onchange=setExportFolder;
  by('lab-floatingPanels').onchange=e=>{floatingPanels=e.target.checked;persist()};
  by('lab-photoFit').onchange=e=>{photoFit=e.target.checked;write(photoFitKey,photoFit);render();refresh()};
  by('lab-continuousRegionPaint').onchange=e=>{continuousRegionPaint=e.target.checked;persist()};
  by('lab-bustTopo').onchange=e=>{bustTopo=e.target.checked;write(topoKey,bustTopo);render()};
  bindRig();
  for(const [id] of portraitTools)by('lab-'+id).onchange=e=>{portrait[id]=e.target.checked;persist()};
  by('lab-photoDepth').onchange=e=>{photoDepth=e.target.checked;persist()};
  by('lab-historyDelete').onchange=e=>{historyDelete=e.target.checked;persist()};
  by('lab-stableRigLoading').onchange=e=>{stableRigLoading=e.target.checked;persist()};
  function changeHair(part){hairV10=normalizeHairV10({...hairV10,...part});persist()}
  by('lab-hairAtelier').onchange=e=>{hairAtelier=e.target.checked;persist()};
  by('lab-keepAppliedHair').onchange=e=>{keepAppliedHair=e.target.checked;persist()};
  by('lab-hairV10').onchange=e=>changeHair({enabled:e.target.checked});
  for(const input of by('labHairV10Options').querySelectorAll('input[type=radio]'))
   input.onchange=()=>changeHair({[input.name.slice(9)]:input.value});
  by('labReset').onclick=()=>{
   if(inLab('adaptiveRig')&&!switchRig('gnm'))return;
   for(const [id] of rigTools)if(inLab(id))tools[id]=false;
   if(inLab('photoFit')){photoFit=false;write(photoFitKey,false)}
   if(inLab('bustTopo')){bustTopo=false;write(topoKey,false)}
   for(const [id] of portraitTools)if(inLab(id))portrait[id]=false;
   if(inLab('photoDepth'))photoDepth=false;
   if(inLab('continuousRegionPaint'))continuousRegionPaint=false;
   if(inLab('stableRigLoading'))stableRigLoading=false;
   if(inLab('exportFolder'))exportFolder=false;
   if(inLab('floatingPanels'))floatingPanels=false;
   if(inLab('historyDelete'))historyDelete=false;
   if(inLab('hairAtelier'))hairAtelier=false;
   if(inLab('keepAppliedHair'))keepAppliedHair=false;
   if(inLab('hairV10'))hairV10=normalizeHairV10();
   policy?.resetGates();
   persist();
  };
  render();
 }
 function preview({item,look,selected,reliefLevel,build}){
  const visible=!!item&&enabled();
  const view=labView({guide:allowed('guide')&&flags.guide,light:allowed('light')&&flags.light},visible,look,reliefLevel);
  view.guide=view.guide&&!by('sculptPane').hidden;
  by('labGuide').hidden=!view.guide;
  const button=by('lightCompare');
  button.hidden=!item;
  button.setAttribute('aria-pressed',String(view.override));
  button.title=t('조명을 뺀 원본 색상을 확인합니다. 이미 원본 색상이면 기본 조명으로 비교합니다.');
  if(visible&&(view.guide||view.override)){
   const entry={id:item.id,selected,look,build,guide:view.guide,light:view.override,level:view.level};
   if(Object.keys(entry).some(k=>entry[k]!==log[0]?.[k])){
    log.unshift({...entry,time:Date.now()});log.length=Math.min(log.length,40);
    write(historyKey,log);render();
   }
  }
  return view;
 }
 function annotate(container,id,generation,delight,depth,local,curves,six){
  if(six?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('가슴 6축 자동 피팅'),six.build].filter(Boolean).join(' · ');
   container.append(label);
   // A six-axis job superseded the independent fit.
   local=null;
  }else if(curves?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('사진 곡률 직접 피팅'),curves.build].filter(Boolean).join(' · ');
   container.append(label);
   // Older curve fits bypassed the other texture and depth passes.
   generation=delight=depth=local=null;
  }
  if(local?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('가슴 독립 보정'),local.build].filter(Boolean).join(' · ');
   container.append(label);
  }
  if(depth?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('다중 시점 깊이 추정'),depth.build].filter(Boolean).join(' · ');
   container.append(label);
  }
  if(delight?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('인체 디라이팅'),delight.build].filter(Boolean).join(' · ');
   container.append(label);
  }
  // Older saved jobs can still describe the retired contour pass.
  const selected=chestFeatures.filter(f=>generation?.[f.id]===true);
  if(generation?.chestContour===true&&!six?.enabled&&!local?.enabled)selected.push({name:'사선·측면 가슴 윤곽'});
  if(selected.length){
   const label=document.createElement('small');
   label.textContent=[...selected.map(f=>t(f.name)),generation.build].filter(Boolean).join(' · ');
   container.append(label);
  }
  const last=log.find(r=>r.id===id&&(r.guide||r.light));
  if(!last)return;
  const label=document.createElement('small');
  label.textContent=t('최근 실험')+' · '+describe(last);
  container.append(label);
 }
 function annotateHair(container,hair){
  if(hair?.enabled!==true)return;
  const label=document.createElement('small');
  const styleName=Object.hasOwn(hairStyleLabels,hair.style)?t(hairStyleLabels[hair.style]):'';
  const partName=Object.hasOwn(hairPartingLabels,hair.parting)?t(hairPartingLabels[hair.parting]):'';
  const qualityName=Object.hasOwn(hairQualityLabels,hair.quality)?t(hairQualityLabels[hair.quality]):'';
  label.textContent=[t('실험실'),t('헤어 물리 생성'),styleName,partName,qualityName,hair.build].filter(Boolean).join(' · ');
  container.append(label);
 }
 window.addEventListener('gnm:language',()=>{
  render();
  if(by('labPrefs'))setupGroups();
 });
 function generationHeaders(auto){
  const headers={...allowed('limbs')&&limbHeaders(limbs),...allowed('axillaGuard')&&chestLabHeaders(chest,auto)};
  if(allowed('humanDelight')&&humanDelight)headers['X-Studio-Human-Delight']='1';
  if(allowed('atlas')&&auto===true&&atlasPrefit)headers['X-Studio-Atlas-Prefit']='1';
  if(auto===true&&photoDepth)headers['X-Studio-Photo-Depth']='1';
  return headers;
 }
 return {attach,bindWorkspace,photoEnabled,portraitHeaders,refresh(){render();refresh()},stableRigLoading:()=>stableRigLoading,continuousRegionPaint:()=>allowed('region')&&continuousRegionPaint,rigTools:()=>({...tools}),
  setRigDirect(enabled){if(!allowed('rigDirectManipulation'))return;tools.rigDirectManipulation=enabled===true;persist()},
  historyDelete:()=>historyDelete,enableHistoryDelete(){if(!allowed('historyDelete'))return;historyDelete=true;persist()},refreshRigLock(){
  const locked=!!rigOptions.locked?.();
  if(by('feature-refitA12F')&&by('feature-refitA12F').disabled!==locked)render();
  else if(by('lab-adaptiveRig')&&by('lab-adaptiveRig').disabled!==locked)render();
  else if(by('paneAdaptiveRig')&&by('paneAdaptiveRig').disabled!==locked)renderRig();
 },adaptiveRig:()=>rigMode==='adaptive',rigMode:()=>rigMode,offHint:()=>rigLabels()[7],preview,annotate,annotateHair,bustTopo:()=>bustTopo,photoFit:()=>photoFit,earMode:()=>allowed('autoEars')?earMode({autoEars}):null,syncLink,generationHeaders,atelierEnabled:()=>hairAtelier,keepAppliedHair:()=>keepAppliedHair,hairHeaders:()=>hairV10Headers(hairV10)};
}
