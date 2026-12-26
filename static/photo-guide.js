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
// These are file slots, not uniform steps around the head. Body profiles
// stay at 90 degrees. Each head angle is measured from the front.
const headDirections = {
  0: 'Front, 0 degrees. Place the camera about 7.7 cm above the midpoint between the eyes and aim 2 degrees down. Keep the eyes level and the facial midline vertical.',
  2: 'Left, 85 degrees from the front. Nose points to screen left. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Show the near ear rim and folds, nostril, lips and jaw-to-neck contour.',
  4: 'Back, 180 degrees. Place the camera at the height of the midpoint between the ear centers and aim horizontally, 0 degrees. Include the back of the head, backs of both ears and nape.',
  6: 'Right, 85 degrees from the front. Nose points to screen right. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Preserve this side’s ear, nose, lips, jaw and skin details. Never mirror Head/02.png.'
}
const views = ['Body', 'Head'].flatMap(group =>
  directions.flatMap((direction, angle) => {
    if (group === 'Head' && angle % 2) return []
    const file = group + '/0' + angle + '.png'
    return [{ group, file, direction: group === 'Head' ? headDirections[angle] : direction, angle }]
  })
)

const resolution = [
  'Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file.',
  'Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024).',
  'Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.'
].join(' ')
const defaultLook = 'Adult woman with brown eyes, an oval face and natural skin texture.'
const common = 'Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.'
const outfit = 'Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.'
const body = "For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating."
const handRef = "Create two separate high-resolution PNG reference photos of the same adult's hands from Body/00.png. Hands-Back.png shows the backs of both hands. Hands-Palm.png shows both palms. Use the same subject, skin tone, nail details, lighting and scale. Place the subject's right hand on screen left and left hand on screen right in each image. Show the appropriate anatomical thumb orientation for each view. Include both wrists and a short part of the forearms. Point fingertips upward. Keep all ten digits relaxed, straight, separated, fully visible and in focus. Each hand should span at least 768 pixels from wrist to fingertip. Use a perpendicular camera and even diffuse light on plain white. No labels, accessories, mirrored duplicates, crops or collages."
const footRef = "Create two separate high-resolution PNG reference photos of both bare feet of the same adult from Body/00.png. Feet-Top.png is a perpendicular view from above. Feet-Front.png is a low frontal view at toe height. Keep the feet flat, parallel, slightly apart and pointing forward, with the same resting toe spread in both views. Preserve the inner big toe, four smaller toes in their natural length order, nail beds, toe gaps, ankles and heel outline as visible from each angle. Include the entire feet and both ankles in frame. Keep scale, skin tone and lighting consistent. Use a neutral white background with soft diffuse light. No labels, mirrored duplicates, stretched toes, props or collages."
const head = [
  'For the four head close-ups, keep the subject still, upright, chin level and gaze forward relative to the body. Move only the camera. Keep its distance to the specified target at 2.20 m, with 0 degrees of roll. Measure each angle from Head/00.png. The side views are 5 degrees toward the front from true profile.',
  'Frame Head/00.png once with about 5% space above the crown and about 80% of the square height from crown to chin. Widen this first framing if needed to include the neck and shoulder tops. Lock focal length, field of view, zoom, crop size, exposure and white balance. Recenter only.',
  'Keep the same bald scalp, natural skin detail, neck and ear shape. Lips closed, eyes naturally open. No makeup, collars, straps or jewelry. Keep the crown, ears, nose, chin and back of the head in frame. Preserve natural occlusion and asymmetry.'
].join(' ')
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
  if (view === 'hands' || view === 'feet') {
    return [subject, resolution, view === 'hands' ? handRef : footRef,
      'Use the attached master reference. Deliver these two files separately, outside TENSORA-12-Inputs.zip.'].join('\n\n')
  }
  if (view === 'detail') {
    return [promptFor(null,look), 'After packaging the 12 input views, make four additional reference images. Attach them separately outside the ZIP. Keep the same Body/00.png as the identity reference for all four images.',handRef,footRef].join('\n\n')
  }
  if (!view) {
    return [
      'Create 12 separate square PNG files, one view per file. No collage, grid or contact sheet. Use the filenames below only when saving.',
      resolution, subject, common, outfit, master, body, views.slice(0, 8).map(naming).join('\n'),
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
    resolution, reference, subject, common, view.group === 'Body' ? outfit + '\n\n' + body : head, view.direction
  ].join('\n\n')
}

const labels = {
  en: {
    title: '12-view photo guide', close: 'Close', style: 'Facial features and build (optional)',
    extra: "Extra references", extraHint: "Optional references only. Keep these four PNGs outside the 12-image ZIP. Studio currently reads only the original 12 views.", detail: "12 inputs + 4 references", hands: "Hands · back and palm", feet: "Feet · top and front",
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
    setup: "Use a plain white background with soft, even lighting. For the body, lock the camera and turn the person in 45° steps.",
    tpose: 'Use the same opaque briefs in every view. For women, add a matching strapless, backless bra. Keep feet bare and slightly apart, arms straight at shoulder height and palms down. Leave space around the crown, fingertips and toes.',
    portrait: "Keep the subject still for head views. Use a long lens at 2.20 m from the target and 0° roll. Measure each angle from the front. The two side views are 85°, not full profile.",
    heights: "00 is about 7.7 cm above the eye midpoint. 02 and 06 are about 7.7 cm below the near eye. For 04, use the height halfway between ear centers.",
    framing: "Frame 00 with about 5% above the crown and 80% from crown to chin. Include the neck and shoulder tops. Lock focal length, field of view, zoom, crop size, exposure and white balance. Recenter only. Use the same native size for every image, up to 16 MB each. Start at 4K (4096 × 4096). If unavailable, use 2K (2048 × 2048), then 1K (1024 × 1024). Generate each view separately without splitting a grid or upscaling.",
    aim: ["Down 2°", "Up 2°", "Level 0°", "Up 2°"],
    sourceTitle: 'Head prompt · Korean original (.md)', copySource: 'Copy original',
    attachment: "Download head prompt (Korean .md)",
    attachmentError: "Could not download the head prompt.",
    inspect: 'Compare all 12 files. Keep the same face, outfit, pose and scale within each set. Check eyes, ears, hands and feet. Redo mirrored, cropped or blurred views.',
    upload: 'In Body + Head, click Load ZIP or drop the ZIP into Studio. Keep Body and Head inside it. You can also choose their parent folder or select files named Body_00.png, Head_00.png and so on.',
    limits: 'JPG, PNG or WebP stills · up to 16 MB per file · 192–10,000 px per side · up to 26 MP'
  },
  ko: {
    title: '사진 12장 준비 가이드', close: '닫기', style: '얼굴 특징과 체형 (선택)',
    extra: "손과 발 확대 참고 사진", extraHint: "확대 사진 4장은 별도 보관용입니다. 현재 스튜디오는 기본 12장만 읽으므로 확대 사진은 ZIP에 넣지 마세요.", detail: "12장 + 확대 4장 한 번에 복사", hands: "손등과 손바닥 2장", feet: "발등과 발끝 정면 2장",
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
    setup: "흰 배경과 바닥에 부드러운 빛을 고르게 비추세요. 전신은 카메라를 고정하고 몸 전체를 45°씩 돌려 촬영하세요.",
    tpose: '모든 방향에서 같은 불투명한 팬티를 입고, 여성 모델은 어깨끈과 등 밴드가 없는 불투명한 접착식 브라를 함께 착용하세요. 맨발로 두 발을 살짝 벌리고 양팔을 어깨 높이로 펴세요. 손바닥은 아래로 향하고 정수리와 손끝, 발끝에 여백을 두세요.',
    portrait: "두상은 모델을 고정하고 카메라만 옮기세요. 망원 렌즈를 쓰고 기준점까지 2.20 m, 좌우 기울기 0°를 유지하세요. 양쪽 측면은 정면에서 각각 85°입니다.",
    heights: "00은 두 눈 사이 중심보다 약 7.7 cm 높게, 02와 06은 가까운 눈보다 약 7.7 cm 낮게 두세요. 04는 양쪽 귀 중심을 이은 선의 중점 높이에 맞추세요.",
    framing: "00에서 정수리 위 여백은 약 5%, 정수리부터 턱끝까지는 화면 높이의 약 80%로 맞추세요. 목과 어깨 윗부분이 잘리면 첫 구도를 넓히세요. 이후 초점거리, 화각, 배율, 크롭 크기, 노출과 화이트밸런스를 고정하고 화면 중심만 옮기세요. 한 장당 16 MB 이내에서 모든 사진을 같은 크기로 생성하세요. 4K(4096 × 4096)를 지원하지 않으면 2K(2048 × 2048), 2K도 지원하지 않으면 1K(1024 × 1024)로 생성하세요. 한 장씩 따로 생성하고, 분할하거나 확대하지 마세요.",
    aim: ["아래로 2°", "위로 2°", "수평 0°", "위로 2°"],
    sourceTitle: '머리프롬프트.md 원문 보기', copySource: '원문 복사',
    attachment: "머리프롬프트.md 다운로드",
    attachmentError: "머리프롬프트.md를 내려받을 수 없습니다.",
    inspect: '12장을 비교하세요. 같은 인물과 복장인지, 각 묶음에서 자세와 크기가 일정한지 살펴보세요. 눈·귀와 손발이 어색하거나 좌우가 뒤집히고 잘리거나 흐린 사진은 다시 만드세요.',
    upload: '전신+얼굴에서 ZIP 불러오기를 누르거나 Body와 Head가 든 ZIP을 그대로 끌어 놓으세요. 두 폴더의 상위 폴더를 선택해도 됩니다. 개별 파일은 Body_00.png, Head_00.png처럼 이름을 구분하세요.',
    limits: 'JPG · PNG · WebP 정지 사진 · 장당 최대 16MB · 각 변 192~10,000px · 최대 2,600만 화소'
  },
  ja: {
    title: '12枚の写真ガイド', close: '閉じる', style: '顔の特徴と体格（任意）',
    extra: "手足の拡大資料", extraHint: "拡大写真4枚は保管用です。現在の入力は12枚のみです。追加写真はZIPに含めないでください。", detail: "入力12枚と資料4枚をコピー", hands: "手の甲と手のひら 2枚", feet: "足の甲と正面 2枚",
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
    setup: "白い背景と床に柔らかな光を均一に当てます。全身はカメラを固定し、体全体を45°ずつ回します。",
    tpose: '全方向で同じ透けない無地のショーツを着用し、女性は肩ひもと背中のバンドのない接着式ブラも着用します。裸足で足を少し開き、腕を肩の高さで水平に伸ばし、手のひらは下に向けます。頭頂、指先、つま先の周りに余白を残します。',
    portrait: "頭部はモデルを固定し、カメラだけを動かします。望遠レンズで基準点まで2.20 m、ロール0°を保ちます。左右の側面は正面からそれぞれ85°です。",
    heights: "00は両目の中点より約7.7 cm上、02と06は手前の目より約7.7 cm下、04は両耳の中心を結ぶ線の中点と同じ高さです。",
    framing: "00で頭頂の上に約5%の余白を取り、頭頂から顎先までを画面の高さの約80%にします。首と肩の上部を収め、焦点距離・画角・倍率・切り抜きサイズ・露出・ホワイトバランスを固定し、中心だけを調整します。各画像を16 MB以内で同じ解像度にそろえてください。4K（4096 × 4096）が使えない場合は2K（2048 × 2048）、2Kも使えない場合は1K（1024 × 1024）で生成します。各方向を個別に生成し、一覧画像の切り出しや拡大は避けてください。",
    aim: ["下向き2°", "上向き2°", "水平0°", "上向き2°"],
    sourceTitle: '頭部プロンプトの原文を見る（韓国語 .md）', copySource: '原文をコピー',
    attachment: "頭部プロンプトを保存（韓国語 .md）",
    attachmentError: "頭部プロンプトを保存できません。",
    inspect: '12枚の画像で顔や服装、各セットの姿勢と大きさを比較します。目、耳、手足が不自然な画像や、左右の反転、見切れ、ぼけがある画像は撮り直します。',
    upload: '「全身と顔」で「ZIPを開く」を押すか、Body と Head を含む ZIP をそのままドロップします。親フォルダーの選択も可能です。個別のファイル名は Body_00.png、Head_00.png のように区別します。',
    limits: 'JPG・PNG・WebP 静止画 · 1枚16MB以下 · 各辺192〜10,000px · 最大2,600万画素'
  },
  'zh-CN': {
    title: '12 张照片准备指南', close: '关闭', style: '面部特征和体型（可选）',
    extra: "手脚特写参考", extraHint: "4 张特写仅供参考。工作室目前只读取原有 12 张，请勿将特写加入 ZIP。", detail: "复制 12 张输入和 4 张参考", hands: "手背和手掌 2 张", feet: "脚背和脚趾正面 2 张",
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
    setup: "使用白色背景和地面，均匀柔光照明。全身拍摄时固定相机，人物整体每次转动45°。",
    tpose: '所有角度都穿同一条不透光的纯色内裤，女性另穿无肩带、无背带的贴合式隐形文胸。赤脚，双脚略微分开，双臂在肩高水平伸直，掌心朝下。头顶、指尖和脚尖四周留白。',
    portrait: "拍摄头部时人物保持不动，只移动相机。使用长焦镜头，相机到基准点的距离为2.20 m，横滚角为0°。左右侧面均从正面量起，各为85°。",
    heights: "00比双眼中点高约7.7 cm，02和06比靠近镜头的眼睛低约7.7 cm，04与两耳中心连线的中点同高。",
    framing: "先用00确定构图，头顶上方留白约5%，头顶至下巴约占画面高度的80%。保留颈部和肩部上缘。固定焦距、视角、倍率、裁切大小、曝光和白平衡，只调整画面中心。每张不超过 16 MB，所有图片使用相同的原生分辨率。若不支持 4K（4096 × 4096），请使用 2K（2048 × 2048）。若也不支持 2K，请使用 1K（1024 × 1024）。每个视角单独生成，切勿拆分拼图或放大低分辨率图片。",
    aim: ["俯拍2°", "仰拍2°", "水平0°", "仰拍2°"],
    sourceTitle: '查看头部提示词原文（韩语 .md）', copySource: '复制原文',
    attachment: "下载头部提示词（韩语 .md）",
    attachmentError: "无法下载头部提示词。",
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

function openGuide(trigger, draft, getHeadPrompt) {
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
  const selectionLabel = view => view === 'zip' ? 'ZIP' : typeof view === 'string' ? text[view] : view?.file || '12 + ZIP'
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
  element('h3', page, text.extra)
  element('p', page, text.extraHint, 'pg-steps')
  const additional = element('div', page, '', 'pg-actions')
  for (const id of ['detail','hands','feet']) {
    const button = element('button', additional, text[id], 'pg-outline')
    button.dataset.guideExtra = id
    button.onclick = () => copy(id)
  }
  element('p', page, text.flow, 'pg-steps')
  element('h3', page, text.choose)
  element('p', page, text.guide)
  for (const [group, title] of [['Body', text.body], ['Head', text.head]]) {
    element('h4', page, title)
    if (group === 'Head') {
      element('p', page, text.portrait, 'pg-head-setup')
      element('p', page, text.heights, 'pg-head-heights')
    }
    const grid = element('div', page, '', 'pg-grid')
    for (const view of views.filter(v => v.group === group)) {
      const angle = group === 'Head'
        ? text.angles[view.angle] + ' ' + [0,85,180,85][view.angle / 2] + '° · ' + text.aim[view.angle / 2]
        : text.angles[view.angle] + ([2,6].includes(view.angle) ? ' 90°' : '')
      const button = element('button', grid)
      button.setAttribute('aria-label', [text.copy, view.file, angle].join(' · '))
      element('strong', button, view.file)
      element('span', button, angle)
      button.onclick = () => copy(view)
    }
  }
  const attachment = element('details', page, '', 'pg-head-file')
  element('summary', attachment, text.sourceTitle)
  const original = element('textarea', attachment)
  original.setAttribute('aria-label', text.sourceTitle)
  original.lang = 'ko'
  original.translate = false
  original.readOnly = true
  original.rows = 8
  const fileActions = element('div', attachment, '', 'pg-actions')
  const copySource = element('button', fileActions, text.copySource, 'pg-outline')
  const save = element('button', fileActions, text.attachment, 'pg-outline')
  let file
  let loading = false
  copySource.disabled = save.disabled = true
  attachment.ontoggle = async () => {
    if (!attachment.open || file || loading) return
    loading = true
    try {
      const response = await getHeadPrompt()
      const blob = await response.blob()
      original.value = await blob.text()
      file = blob
      copySource.disabled = save.disabled = false
      status.textContent = ''
    } catch {
      status.textContent = text.attachmentError
    } finally {
      loading = false
    }
  }
  copySource.onclick = async () => {
    try {
      await navigator.clipboard.writeText(original.value)
      status.textContent = '머리프롬프트.md · ' + text.copied
    } catch {
      original.focus()
      original.select()
      status.textContent = text.manual
    }
  }
  save.onclick = async () => {
    const filename = '머리프롬프트.md'
    if (typeof window.showSaveFilePicker === 'function') {
      try {
        const handle = await window.showSaveFilePicker({suggestedName: filename})
        const writer = await handle.createWritable()
        await writer.write(file)
        await writer.close()
        status.textContent = ''
        return
      } catch (error) {
        if (error?.name === 'AbortError') return
        status.textContent = text.attachmentError
        return
      }
    }
    const link = element('a', attachment)
    link.href = URL.createObjectURL(file)
    link.download = filename
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 10000)
  }
  const tips = element('details', page, '', 'pg-tips')
  element('summary', tips, text.shoot)
  for (const line of [text.setup, text.tpose, text.framing]) element('p', tips, line)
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

export function installGuide(getHeadPrompt) {
  const trigger = document.querySelector('#photoGuide')
  if (!trigger) return
  const draft = {look: ''}
  trigger.setAttribute('aria-haspopup', 'dialog')
  trigger.onclick = () => {
    if (!document.getElementById('gnm-photo-guide')) openGuide(trigger, draft, getHeadPrompt)
  }
  showGuideIntro(trigger)
}
