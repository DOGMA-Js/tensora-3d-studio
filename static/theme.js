// Read the local preference before the first paint. The renderer never changes.
(()=>{
 const storageKey='gnm-studio.theme.v1'
 const system=matchMedia('(prefers-color-scheme: dark)')
 let choice
 try{choice=localStorage.getItem(storageKey)}catch{}
 if(choice!=='light'&&choice!=='dark')choice=null
 function syncTheme(){
  const theme=choice||(system.matches?'dark':'light')
  document.documentElement.dataset.theme=theme
  const toggle=document.getElementById('themeToggle')
  if(!toggle)return
  toggle.setAttribute('aria-pressed',String(theme==='dark'))
  toggle.title=window.GNM_LANG.t(theme==='dark'?'라이트 모드로 전환':'다크 모드로 전환')
 }
 syncTheme()
 document.addEventListener('DOMContentLoaded',()=>{
  syncTheme()
  document.getElementById('themeToggle').addEventListener('click',()=>{
   choice=document.documentElement.dataset.theme==='dark'?'light':'dark'
   try{localStorage.setItem(storageKey,choice)}catch{}
   syncTheme()
  })
  system.addEventListener('change',syncTheme)
  window.addEventListener('gnm:language',syncTheme)
 },{once:true})
})()
