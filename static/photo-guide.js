const directions = [
  'Straight front, 0 degrees. Nose and torso face the camera squarely.',
  'Front three-quarter view, 45 degrees toward screen left.',
  'Exact profile, 90 degrees. Nose points to screen left.',
  'Rear three-quarter view, 135 degrees toward screen left. Show mostly the back.',
  'Straight back, 180 degrees. Face completely hidden.',
  'Rear three-quarter view, 135 degrees toward screen right. Show mostly the back.',
  'Exact profile, 90 degrees. Nose points to screen right.',
  'Front three-quarter view, 45 degrees toward screen right.'
]
const views = ['Body', 'Head'].flatMap(group =>
  directions.flatMap((direction, angle) => {
    if (group === 'Head' && angle % 2) return []
    const file = group + '/0' + angle + '.png'
    return [{ group, file, direction, angle }]
  })
)

const defaultLook = 'Adult woman with brown eyes, an oval face and natural skin texture.'
const common = 'Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.'
const outfit = 'Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.'
const body = 'Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.'
const head = 'Close-up of the same head, from just above the crown to the base of the neck and tops of shoulders. Use a fixed eye-level camera, distance and scale for all four views. Keep a neutral expression, lips closed and eyes naturally open and aligned. Show the completely bald scalp, bare neck and shoulder tops. Keep the frame tight around the head. No collars, straps or jewelry. Preserve each ear’s shape, position and folds. Show only the features actually visible at this angle.'
const master = 'First make Body/00.png and lock it as the reference for identity, bald scalp, underwear and pose. Use it for the other seven full-body views and Head/00.png. Use both front images as references for the other three head views.'

const archiveRequest = [
  'When all 12 views are ready, create and attach one downloadable TENSORA-12-Inputs.zip. Keep the original PNGs at full resolution. Put Body/ and Head/ directly at the root of the ZIP with exactly the 12 file paths listed above. Include no other files.',
  'Reopen the ZIP and check that all 8 body and 4 head PNGs are readable and each requested view appears once. If any views are missing or ambiguous, identify them and ask for them before packing. Never substitute a duplicate or a mirrored view.',
  'If you cannot create or attach a ZIP, say so and provide the individual PNGs with their intended paths. Only give a download link if the file actually exists.'
].join('\n\n')

const naming = v => v.file + ' — ' + v.direction
const archiveOnly = [
  'Package the 12 existing reference images from this conversation or the supplied files. Do not generate, edit or resize any images. Match each view to its path below.',
  views.map(naming).join('\n'),
  archiveRequest
].join('\n\n')

function promptFor(view, look) {
  if (view === 'zip') return archiveOnly
  const subject = 'Appearance: ' + (look.trim() || defaultLook)
  if (!view) {
    return [
      'Create 12 separate square PNG files, one view per file. No collage, grid or contact sheet. Use the filenames below only when saving.',
      subject, common, outfit, master, body, views.slice(0, 8).map(naming).join('\n'),
      head, views.slice(8).map(naming).join('\n'), archiveRequest
    ].join('\n\n')
  }
  const reference = view === views[0]
    ? 'Create the master front reference for this character.'
    : view.group === 'Body' || view === views[8]
      ? 'Match the attached Body/00.png front reference exactly in identity.'
      : 'Match the attached Body/00.png and Head/00.png front references exactly in identity.'
  return [
    'Create one square PNG. Save as ' + view.file + '. Do not print the filename on the image.',
    reference, subject, common, view.group === 'Body' ? outfit + '\n\n' + body : head, view.direction
  ].join('\n\n')
}

const labels = {
  en: {
    title: '12-view photo guide', close: 'Close', style: 'Facial features and build (optional)',
    intro: 'Check the photo guide before you start',
    open: 'Open photo guide',
    skip: 'Start now',
    overview: 'For Body + Head, prepare eight T-pose views and four head close-ups of the same adult. Use a bald model in plain, opaque underwear only, with bare feet.',
    warning: 'Clothes and hair do not become separate meshes. Their shapes and colors can remain on the body or head. This includes underwear.',
    start: 'Describe one adult. The prompts already specify a bald scalp and underwear, so leave hair and clothing out of your description. Paste the copied English text into your image generator.',
    all: 'Copy 12 views + ZIP prompt', zip: 'Copy ZIP-only prompt', first: 'Copy front reference', preview: 'Preview prompt',
    packing: 'The first prompt asks for a ZIP. If you made the images one at a time, paste the ZIP-only prompt in the same chat once all 12 are ready. If your tool cannot attach a ZIP, save the PNGs separately.',
    flow: 'For single images, make Body/00.png first. Attach it to each new request. Make Head/00.png from that same person, then attach both front views for the other three close-ups.',
    choose: 'Copy one view', guide: 'Select a filename to copy. Left and right refer to the screen. In 02 the nose points left, in 06 it points right.',
    body: 'Full body · 8', head: 'Head · 4', copy: 'Copy', copied: 'Copied', manual: 'Select and copy the prompt below manually.',
    angles: ['Front', 'Left 45°', 'Left profile', 'Left 135°', 'Back', 'Right 135°', 'Right profile', 'Right 45°'],
    shoot: 'Shooting tips', check: 'Check before import',
    setup: 'Use a plain white floor and background with soft, even lighting and no cast shadows. Lock the camera, zoom and exposure for each set. Turn the whole person in 45° steps for the body and 90° for the head.',
    tpose: 'Use the same opaque briefs in every view. For women, add a matching strapless, backless bra. Keep feet bare and slightly apart, arms straight at shoulder height and palms down. Leave space around the crown, fingertips and toes.',
    portrait: 'Frame the bald head at eye level from crown to shoulder tops. Keep the ears clear, eyes open and level, and lips closed.',
    inspect: 'Compare all 12 files. Keep the same face, outfit, pose and scale within each set. Check eyes, ears, hands and feet. Redo mirrored, cropped or blurred views.',
    upload: 'In Body + Head, click Load ZIP or drop the ZIP into Studio. Keep Body and Head inside it. You can also choose their parent folder or select files named Body_00.png, Head_00.png and so on.',
    limits: 'JPG, PNG or WebP stills · up to 16 MB per file · 192–10,000 px per side · up to 26 MP'
  },
  ko: {
    title: '사진 12장 준비 가이드', close: '닫기', style: '얼굴 특징과 체형 (선택)',
    intro: '생성 전에 사진 가이드를 확인하세요',
    open: '사진 가이드 열기',
    skip: '바로 시작',
    overview: '전신+얼굴 모드는 같은 성인의 전신 T자세 8장과 두상 근접 사진 4장을 사용합니다. 민머리에 불투명한 기본 속옷만 착용하고 맨발인 모델을 준비하세요.',
    warning: '옷과 머리카락은 별도 메시로 분리되지 않습니다. 옷이나 머리카락의 모양과 색이 몸과 두상에 남을 수 있습니다. 속옷도 마찬가지입니다.',
    start: '성인 한 명의 특징을 적어 주세요. 민머리와 속옷은 프롬프트에 이미 지정되어 있으니 헤어스타일과 복장은 입력하지 마세요. 복사한 영문 프롬프트를 이미지 생성 도구에 붙여 넣으세요.',
    all: '12장 + ZIP 프롬프트 복사', zip: 'ZIP만 요청하는 문구 복사', first: '정면 기준 사진 프롬프트 복사', preview: '프롬프트 미리 보기',
    packing: '일괄 프롬프트에는 ZIP 생성 요청이 포함됩니다. 한 장씩 만들었다면 12장이 완성된 뒤 같은 대화에 ZIP 요청 문구만 붙여 넣으세요. ZIP을 지원하지 않는 도구에서는 PNG를 개별 저장하세요.',
    flow: '한 장씩 만들 때는 Body/00.png를 먼저 만들고 매번 참조 사진으로 첨부하세요. 같은 인물로 Head/00.png를 만든 뒤 나머지 두상 3장에는 정면 사진 두 장을 모두 첨부하세요.',
    choose: '한 장씩 복사', guide: '파일명을 누르면 해당 프롬프트가 복사됩니다. 좌우는 화면 기준입니다. 02는 코가 화면 왼쪽, 06은 오른쪽을 향합니다.',
    body: '전신 8장', head: '두상 4장', copy: '복사', copied: '복사했습니다', manual: '아래 프롬프트를 직접 선택해 복사하세요.',
    angles: ['정면', '좌 45°', '좌측', '좌 135°', '후면', '우 135°', '우측', '우 45°'],
    shoot: '직접 촬영하는 요령', check: '불러오기 전 확인',
    setup: '바닥과 배경은 완전한 흰색으로 맞추고, 그림자가 지지 않게 빛을 고르게 비추세요. 각 묶음마다 카메라 위치와 배율, 노출을 고정하세요. 인물은 머리부터 발까지 함께 돌려 전신은 45°씩, 두상은 90°씩 촬영하세요.',
    tpose: '모든 방향에서 같은 불투명한 팬티를 입고, 여성 모델은 어깨끈과 등 밴드가 없는 불투명한 접착식 브라를 함께 착용하세요. 맨발로 두 발을 살짝 벌리고 양팔을 어깨 높이로 펴세요. 손바닥은 아래로 향하고 정수리와 손끝, 발끝에 여백을 두세요.',
    portrait: '눈높이에서 민머리 정수리부터 목 아래와 어깨 윗부분까지 담으세요. 귀가 가려지지 않게 하고, 두 눈을 자연스럽게 뜨고 수평을 맞춘 뒤 입을 다무세요.',
    inspect: '12장을 비교하세요. 같은 인물과 복장인지, 각 묶음에서 자세와 크기가 일정한지 살펴보세요. 눈·귀와 손발이 어색하거나 좌우가 뒤집히고 잘리거나 흐린 사진은 다시 만드세요.',
    upload: '전신+얼굴에서 ZIP 불러오기를 누르거나 Body와 Head가 든 ZIP을 그대로 끌어 놓으세요. 두 폴더의 상위 폴더를 선택해도 됩니다. 개별 파일은 Body_00.png, Head_00.png처럼 이름을 구분하세요.',
    limits: 'JPG · PNG · WebP 정지 사진 · 장당 최대 16MB · 각 변 192~10,000px · 최대 2,600만 화소'
  },
  ja: {
    title: '12枚の写真ガイド', close: '閉じる', style: '顔の特徴と体格（任意）',
    intro: '生成前に写真ガイドをご確認ください',
    open: '写真ガイドを開く',
    skip: 'すぐに始める',
    overview: '全身＋顔には、同じ成人の全身Tポーズ8枚と頭部のアップ4枚を使います。髪のない頭部で、透けない無地の下着のみを着用した裸足のモデルを用意してください。',
    warning: '服や髪を別々のメッシュに分離することはできません。下着を含む衣服や髪の形や色が、体や頭部に残る場合があります。',
    start: '成人1人の特徴を入力してください。髪のない頭部と下着は指定済みのため、髪型や服装は入力せず、コピーした英語のプロンプトを画像生成ツールに貼り付けてください。',
    all: '12枚＋ZIPの指示をコピー', zip: 'ZIP作成のみの指示をコピー', first: '正面の基準画像用にコピー', preview: 'プロンプトのプレビュー',
    packing: '一括プロンプトにはZIP作成の指示が含まれます。1枚ずつ作成した場合は、12枚がそろったら同じチャットにZIP作成のみの指示を貼り付けてください。ZIP非対応の場合はPNGを個別に保存してください。',
    flow: '1枚ずつ作成する場合は、まず Body/00.png を作り、毎回参照画像として添付します。同じ人物の Head/00.png を作り、残りの頭部3枚には正面の2枚を添付します。',
    choose: '1枚ずつコピー', guide: 'ファイル名を押すとコピーできます。左右は画面を基準にします。02 は鼻が画面の左、06 は右を向きます。',
    body: '全身 8枚', head: '頭部 4枚', copy: 'コピー', copied: 'コピーしました', manual: '下の文章を選択して手動でコピーしてください。',
    angles: ['正面', '左 45°', '左側面', '左 135°', '背面', '右 135°', '右側面', '右 45°'],
    shoot: '撮影のコツ', check: '読み込む前に',
    setup: '背景と床は真っ白にし、影が出ないように均一な光を当てます。各セットでカメラの位置、ズーム、露出を固定します。頭から足まで一緒に回し、全身は45°ずつ、頭部は90°ずつ撮ります。',
    tpose: '全方向で同じ透けない無地のショーツを着用し、女性は肩ひもと背中のバンドのない接着式ブラも着用します。裸足で足を少し開き、腕を肩の高さで水平に伸ばし、手のひらは下に向けます。頭頂、指先、つま先の周りに余白を残します。',
    portrait: '目の高さで髪のない頭頂から肩の上部までを入れます。耳を隠さず、両目を自然に開けて水平に保ち、口は閉じます。',
    inspect: '12枚の画像で顔や服装、各セットの姿勢と大きさを比較します。目、耳、手足が不自然な画像や、左右の反転、見切れ、ぼけがある画像は撮り直します。',
    upload: '「全身と顔」で「ZIPを開く」を押すか、Body と Head を含む ZIP をそのままドロップします。親フォルダーの選択も可能です。個別のファイル名は Body_00.png、Head_00.png のように区別します。',
    limits: 'JPG・PNG・WebP 静止画 · 1枚16MB以下 · 各辺192〜10,000px · 最大2,600万画素'
  },
  'zh-CN': {
    title: '12 张照片准备指南', close: '关闭', style: '面部特征和体型（可选）',
    intro: '生成前请先查看照片指南',
    open: '打开照片指南',
    skip: '直接开始',
    overview: '全身和头部模式需要同一名成年人的 8 张全身 T 姿势照片和 4 张头部特写。请使用光头、赤脚且仅穿不透光纯色内衣的模型。',
    warning: '衣物和头发无法分离为独立的网格。衣物（包括内衣）和头发的形状或颜色可能会保留在身体和头部表面。',
    start: '请描述一名成年人的特征。提示词已指定光头和内衣，无需填写发型或服装。将复制的英文提示词粘贴到图像生成工具中。',
    all: '复制 12 张图和 ZIP 提示词', zip: '仅复制 ZIP 打包提示词', first: '复制正面参考图提示词', preview: '预览提示词',
    packing: '批量提示词已包含 ZIP 打包要求。如果逐张生成，请在 12 张图齐全后将打包提示词粘贴到同一对话中。如果工具不支持 ZIP，请分别保存 PNG 文件。',
    flow: '逐张生成时，先制作 Body/00.png，每次均附上这张参考图。再为同一人生成 Head/00.png。生成其余 3 张头部图时，请同时附上这两张正面图。',
    choose: '逐张复制', guide: '点击文件名即可复制。左右以屏幕为准。02 的鼻尖朝屏幕左侧，06 朝右侧。',
    body: '全身 8 张', head: '头部 4 张', copy: '复制', copied: '已复制', manual: '请选择下方的提示词并手动复制。',
    angles: ['正面', '左 45°', '左侧', '左 135°', '背面', '右 135°', '右侧', '右 45°'],
    shoot: '拍摄技巧', check: '导入前检查',
    setup: '使用纯白色背景和地面，均匀打光，避免投影。每组固定机位、焦距和曝光。让人物从头到脚一起转动，全身每次转 45°，头部每次转 90°。',
    tpose: '所有角度都穿同一条不透光的纯色内裤，女性另穿无肩带、无背带的贴合式隐形文胸。赤脚，双脚略微分开，双臂在肩高水平伸直，掌心朝下。头顶、指尖和脚尖四周留白。',
    portrait: '镜头与眼睛等高，画面从光头顶部到肩膀上缘。耳朵保持清晰可见，双眼自然睁开并保持水平，嘴唇闭合。',
    inspect: '查看 12 张图，逐一核对人物、服装以及每组的姿势和比例。检查眼睛、耳朵和手脚，重新制作镜像、裁切不全或模糊的照片。',
    upload: '在全身和头部模式下点击“导入 ZIP”，或直接拖入含 Body 和 Head 的 ZIP。也可以选择这两个文件夹的上级文件夹。单独选择文件时请按 Body_00.png、Head_00.png 等格式命名。',
    limits: 'JPG、PNG 或 WebP 静态图片 · 每张最多 16MB · 每边 192–10,000px · 最多 2,600 万像素'
  }
}

function element(tag, parent, content, name) {
  const node = document.createElement(tag)
  if (name) node.className = name
  if (content) node.textContent = content
  parent.append(node)
  return node
}

function openGuide(trigger, draft) {
  const lang = window.GNM_LANG?.current() || 'en'
  const text = labels[lang] || labels.en
  const dialog = element('dialog', document.body, '', 'gnm-photo-guide')
  dialog.id = 'gnm-photo-guide'
  dialog.lang = lang
  dialog.setAttribute('aria-labelledby', 'gnm-guide-title')
  const heading = element('div', dialog, '', 'pg-heading')
  element('h2', heading, text.title).id = 'gnm-guide-title'
  const close = element('button', heading, '×', 'pg-close')
  close.setAttribute('aria-label', text.close)
  close.title = text.close
  close.onclick = () => dialog.close()

  const page = element('div', dialog, '', 'pg-page')
  element('p', page, text.warning, 'pg-warning')
  element('p', page, text.start)
  const label = element('label', page, text.style)
  const input = element('input', page)
  label.htmlFor = input.id = 'gnm-guide-look'
  input.type = 'text'
  input.autocomplete = 'off'
  input.maxLength = 360
  input.spellcheck = false
  input.placeholder = defaultLook
  input.value = draft.look

  const actions = element('div', page, '', 'pg-actions')
  const all = element('button', actions, text.all, 'primary')
  const first = element('button', actions, text.first, 'pg-outline')
  const zip = element('button', actions, text.zip, 'pg-outline pg-zip')
  element('p', page, text.packing, 'pg-steps')
  const preview = element('details', page, '', 'pg-preview')
  const summary = element('summary', preview)
  const field = element('textarea', preview)
  field.lang = 'en'
  field.readOnly = true
  field.rows = 7
  field.setAttribute('aria-label', text.preview)
  const status = element('div', dialog, '', 'pg-status')
  status.setAttribute('role', 'status')
  status.setAttribute('aria-live', 'polite')
  let selection = null
  let revision = 0
  const selectionLabel = view => view === 'zip' ? 'ZIP' : view?.file || '12 + ZIP'
  function update(view) {
    revision++
    status.textContent = ''
    selection = view
    summary.textContent = text.preview + ' · ' + selectionLabel(view)
    field.value = promptFor(view, input.value)
    field.scrollTop = 0
  }
  update(null)
  input.oninput = () => {
    draft.look = input.value
    update(selection)
  }
  async function copy(view) {
    update(view)
    const current = revision
    try {
      await navigator.clipboard.writeText(field.value)
      if (current !== revision || !dialog.open) return
      status.textContent = selectionLabel(view) + ' · ' + text.copied
    } catch {
      if (current !== revision || !dialog.open) return
      preview.open = true
      field.focus()
      field.select()
      field.scrollIntoView({block: 'center'})
      status.textContent = text.manual
    }
  }
  all.onclick = () => copy(null)
  zip.onclick = () => copy('zip')
  first.onclick = () => copy(views[0])
  element('p', page, text.flow, 'pg-steps')
  element('h3', page, text.choose)
  element('p', page, text.guide)
  for (const [group, title] of [['Body', text.body], ['Head', text.head]]) {
    element('h4', page, title)
    const grid = element('div', page, '', 'pg-grid')
    for (const view of views.filter(v => v.group === group)) {
      const angle = text.angles[view.angle]
      const button = element('button', grid)
      button.setAttribute('aria-label', [text.copy, view.file, angle].join(' · '))
      element('strong', button, view.file)
      element('span', button, angle)
      button.onclick = () => copy(view)
    }
  }
  const tips = element('details', page, '', 'pg-tips')
  element('summary', tips, text.shoot)
  for (const line of [text.setup, text.tpose, text.portrait]) element('p', tips, line)
  element('h3', page, text.check)
  element('p', page, text.inspect)
  element('p', page, text.upload)
  element('p', page, text.limits, 'pg-limits')
  dialog.onkeydown = event => event.stopPropagation()
  dialog.onclose = () => {
    dialog.remove()
    trigger.focus({preventScroll: true})
  }
  dialog.showModal()
}

function showGuideIntro(trigger) {
  const key = 'tensora.photo-guide.intro.v1'
  try {
    if (localStorage.getItem(key) === 'seen') return
  } catch { /* The guide still works without browser storage. */ }

  const lang = window.GNM_LANG?.current() || 'en'
  const text = labels[lang] || labels.en
  const dialog = element('dialog', document.body, '', 'gnm-photo-guide pg-intro')
  dialog.id = 'gnm-guide-intro'
  dialog.lang = lang
  dialog.setAttribute('aria-labelledby', 'pg-intro-title')
  dialog.setAttribute('aria-describedby', 'pg-intro-overview pg-intro-warning')
  const page = element('div', dialog, '', 'pg-page')
  const title = element('h2', page)
  title.id = 'pg-intro-title'
  const camera = trigger.querySelector('i[data-i="Camera"]')
  if (camera) title.append(camera.cloneNode(true))
  title.append(text.intro)
  element('p', page, text.overview).id = 'pg-intro-overview'
  element('p', page, text.warning, 'pg-warning').id = 'pg-intro-warning'
  const actions = element('div', page, '', 'pg-actions')
  const open = element('button', actions, text.open, 'primary')
  const skip = element('button', actions, text.skip, 'pg-outline')
  open.onclick = () => dialog.close('guide')
  skip.onclick = () => dialog.close('skip')
  dialog.onclose = () => {
    dialog.remove()
    try { localStorage.setItem(key, 'seen') } catch { /* Storage is optional. */ }
    if (dialog.returnValue === 'guide') trigger.click()
    else trigger.focus({preventScroll: true})
  }
  dialog.showModal()
}

export function installGuide() {
  const trigger = document.querySelector('#photoGuide')
  if (!trigger) return
  const draft = {look: ''}
  trigger.setAttribute('aria-haspopup', 'dialog')
  trigger.onclick = () => {
    if (!document.getElementById('gnm-photo-guide')) openGuide(trigger, draft)
  }
  showGuideIntro(trigger)
}
