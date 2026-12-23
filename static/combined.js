// Slots 0..7 are body cameras. The four following slots are head 00/02/04/06.
export const faceDirs=[0,2,4,6]
export const dirs=[0,1,2,3,4,5,6,7,...faceDirs]
const labels=['정면','좌 45°','좌측','좌 135°','후면','우 135°','우측','우 45°']
const no=i=>String(i).padStart(2,'0')
const ext=/\.(png|jpe?g|webp)$/i
function destination(f){
 const name=f.webkitRelativePath||f.name
 const match=/(?:^|\/)(body|head|face|전신|얼굴)[/ _.-]*(?:view[_ -]?)?0([0-7])(?=\D|$)/i.exec(name)
 if(!match)return null
 const head=!/^(body|전신)$/i.test(match[1])
 const n=Number(match[2])
 if(head&&n%2)throw Error('얼굴은 00, 02, 04, 06만 사용합니다.')
 return head?8+n/2:n
}
export function assign(current,list,start,validate,folder=false){
 let lines=[...list]
 if(folder)lines=lines.filter(f=>ext.test(f.name)&&/(^|\/)(body|head|face|전신|얼굴)\/[^/]+$/i.test(f.webkitRelativePath))
 if(!lines.length)throw Error('Body와 Head 폴더가 들어 있는 상위 폴더를 선택하세요.')
 if(lines.length>12)throw Error('전신 8장과 얼굴 4장만 선택하세요.')
 lines.forEach(validate)
 const mapped=lines.map(f=>destination(f))
 const next=current.slice()
 if(folder||start===-1||lines.length===12){
  if(lines.length!==12||mapped.some(i=>i===null)||new Set(mapped).size!==12)
   throw Error('Body 00~07과 Head 00·02·04·06을 확인하세요. 파일을 한꺼번에 선택할 때는 Body_00, Head_00처럼 구분해 주세요.')
  mapped.forEach((i,k)=>next[i]=lines[k])
  return next
 }
 const head=start>=8,first=head?8:0,end=head?12:8
 if(lines.length===1&&start>=0&&start!==first){next[start]=lines[0];return next}
 const numbered=lines.map((f,k)=>{
  if(mapped[k]!==null)return mapped[k]
  const match=/^(?:view[_ -]?)?0([0-7])(?=\D|$)/i.exec(f.name)
  if(!match)return null
  const d=Number(match[1])
  if(head&&d%2)throw Error('얼굴 파일의 번호는 00, 02, 04, 06입니다.')
  return head?8+d/2:d
 })
 if(numbered.every(i=>i!==null)){
  if(new Set(numbered).size!==lines.length||numbered.some(i=>i<first||i>=end))
   throw Error('중복 방향 또는 다른 종류의 사진이 있습니다. 파일 번호를 확인하세요.')
  numbered.forEach((i,k)=>next[i]=lines[k])
 }else{
  if(lines.length>1&&numbered.some(i=>i!==null))throw Error('번호가 있는 파일과 없는 파일은 따로 선택하세요.')
  if(start+lines.length>end)throw Error('사진 수가 빈칸을 초과합니다.')
  lines.sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true})).forEach((f,k)=>next[start+k]=f)
 }
 return next
}
// Use the same naming and ordering rules as the Head group, retaining camera IDs in face jobs.
export function assignPortrait(current,list,start,validate){
 if(list.length>4)throw Error('얼굴 사진은 00·02·04·06 방향으로 최대 4장까지 선택하세요.')
 const group=faceDirs.indexOf(start)
 if(group<0)throw Error('사진 방향을 확인하세요.')
 const slots=assign([],list,8+group,validate)
 const next=current.slice()
 for(const [j,d] of faceDirs.entries())if(slots[8+j])next[d]=slots[8+j]
 return next
}
function photoCell({files,photo,icon},i,d,label,required=false){
 const {t}=window.GNM_LANG
 const f=files[i],name=t(label)+' · '+t(labels[d])
 const image=f?'<img src="'+photo(f)+'" alt="'+name+'">':'<i>'+icon('ImagePlus')+'</i>'
 const clear=f?'<button class="rm" data-clear="'+i+'" aria-label="'+t('사진 제거')+' · '+name+'"><i>'+icon('X')+'</i></button>':''
 return '<div class="photoCell"><button class="photoSlot" data-cslot="'+i+'" aria-label="'+t('사진 선택')+' · '+name+(required?' ('+t('필수')+')':'')+'">'+image+'<span class="viewNumber">'+no(d)+'</span></button>'+clear+'<b>'+labels[d]+(required?'<em>필수</em>':'')+'</b></div>'
}
export function drawPortrait(options){
 const {root,files,icon}=options
 root.innerHTML='<div class="fileGrid">'+faceDirs.map(d=>photoCell(options,d,d,'얼굴',d===0)).join('')+'</div>'+
  '<div class="between"><button class="quiet" data-batch="0"><i>'+icon('ImagePlus')+'</i>사진 한꺼번에 선택</button><small>장당 16MB</small></div>'+
  '<p class="note">코가 화면 왼쪽을 향하면 좌측입니다. JPG · PNG · WebP</p>'
 bindSet(options)
}
export function drawSet(options){
 const {root,files,icon}=options
 const total=files.filter(Boolean).length
 const glyph=n=>'<i>'+icon(n)+'</i>'
 let html='<div class="between"><h2>입력 사진 <span>'+total+'/12</span></h2><div class="loadActions"><button class="quiet" id="zipPick">ZIP 불러오기</button><button class="quiet" id="folderPick">'+glyph('Images')+'폴더 선택</button></div></div>'
 html+='<div class="between exampleLine"><span>'+(options.demo?'예시 C · 여성 모델':'Body와 Head가 든 ZIP을 여기에 끌어 놓거나 사진을 한 장씩 넣으세요.')+'</span><button class="quiet" id="examplePick"></button></div>'
 for(const [start,end,label] of [[0,8,'전신'],[8,12,'얼굴']]){
  html+='<div class="between setbar"><h3>'+label+' <span>'+files.slice(start,end).filter(Boolean).length+'/'+(end-start)+'</span></h3><button class="quiet" data-batch="'+start+'">'+window.GNM_LANG.t(label+' 사진 선택')+'</button></div><div class="fileGrid">'
  for(let i=start;i<end;i++)html+=photoCell(options,i,dirs[i],label)
  html+='</div>'
 }
 html+='<p class="note">코가 화면 왼쪽을 향하면 좌측입니다. 사진을 눌러 교체할 수 있습니다. JPG · PNG · WebP, 장당 16MB까지.</p>'
 root.innerHTML=html
 root.querySelector('#examplePick').onclick=options.example
 root.querySelector('#zipPick').onclick=()=>document.querySelector('#zipInput').click()
 root.querySelector('#folderPick').onclick=()=>{const f=document.querySelector('#folderInput');f.value='';f.click()}
 bindSet(options)
}
function bindSet({root,choose,bindDrop,remove,busy}){
 window.GNM_LANG.bind(root)
 for(const b of root.querySelectorAll('[data-cslot],[data-batch]')){
  const i=Number(b.dataset.cslot??b.dataset.batch)
  b.onclick=()=>choose(i);bindDrop(b,i)
 }
 for(const b of root.querySelectorAll('[data-clear]'))b.onclick=()=>remove(+b.dataset.clear)
 for(const b of root.querySelectorAll('button'))b.disabled=!!busy
}