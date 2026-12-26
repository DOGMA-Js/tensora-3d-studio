# 전신+얼굴용 사진 12장 준비하기

[English](photo-guide.md) · [TENSORA 3D Studio 소개로 돌아가기](../README.ko.md)

**같은 성인의 전신 T자세 8장과 두상 근접 사진 4장**을 준비합니다. 한 파일에 한 방향만 담고, 얼굴·체형·옷차림·조명을 일정하게 유지하세요. 카메라로 직접 촬영하거나 이미지 생성 도구로 가상의 성인 인물을 만들 수 있습니다.

> **사진을 만들기 전에 확인하세요.** 옷과 머리카락은 별도 메시로 분리되지 않습니다. 옷자락과 머리카락의 모양이나 색이 몸과 두상에 남을 수 있으며, 속옷도 마찬가지입니다. 나중에 의상과 헤어를 따로 입히려면 민머리에 불투명한 기본 속옷만 착용한 맨발의 성인 모델을 사용하세요.

## 스튜디오에서 프롬프트 복사하기

**생성 해상도**　각 방향을 정사각형 PNG 한 장으로 생성하세요. 장당 16 MB 이내에서 세트 전체에 쓸 수 있는 가장 높은 해상도를 고릅니다. 4K(4096 × 4096)를 지원하지 않거나 용량을 초과하면 2K(2048 × 2048), 2K도 어려우면 1K(1024 × 1024)로 생성하세요. 여러 장을 한 번에 만들 수 없으면 한 장씩 요청하세요. 한 화면을 분할하거나 작은 사진을 확대하면 세부 묘사가 손실됩니다.

1. 첫 안내창의 **사진 가이드 열기**를 누르세요. 이후에는 도움말 옆의 **사진 가이드**에서 다시 열 수 있습니다. “갈색 눈과 타원형 얼굴의 성인 여성”처럼 얼굴과 체형만 적으세요. 민머리와 속옷 조건은 자동으로 포함됩니다. 빈칸에는 기본 예시가 적용됩니다. 설정에서 화면 언어를 변경해도 영문 지시문은 유지되고 입력한 특징은 원문 그대로 들어갑니다.
2. **12장 + ZIP 프롬프트 복사**를 누르고 이미지 생성 도구에 붙여 넣으세요. 파일 생성과 첨부를 지원하는 도구에는 전신 8장과 두상 4장을 모두 만든 뒤 `TENSORA-12-Inputs.zip` 한 개로 제공하도록 요청합니다. 한 화면에 여러 각도가 섞이거나 인물이 달라지면 아래 순서로 한 장씩 만드세요.
3. 한 장씩 만들려면 **정면 기준 사진 프롬프트 복사**를 눌러 `Body/00.png`를 먼저 만드세요. 얼굴과 자세, 손가락과 발끝을 확인하고 이후에는 이 사진을 기준으로 고정하세요.
4. 생성 도구에 `Body/00.png`를 첨부한 뒤 스튜디오에서 원하는 파일명을 누르고 복사된 문구를 붙여 넣으세요. 같은 방식으로 나머지 전신 7장과 `Head/00.png`를 만드세요. 나머지 두상 3장을 만들 때는 매번 **전신과 두상의 정면 사진 두 장을 모두** 첨부하세요. 생성 도구에 인물 고정 기능이 있다면 함께 사용하세요.
5. 결과가 어색한 방향은 처음 기준 사진을 다시 첨부하고 해당 파일의 문구만 복사해 만드세요. **프롬프트 미리 보기**에서 문구를 확인할 수 있습니다. 자동 복사가 차단되면 선택된 글을 Ctrl+C 또는 ⌘C로 복사하세요.
6. 한 장씩 만들었다면 같은 대화에서 **ZIP만 요청하는 문구 복사**로 가져온 문구를 붙여 넣으세요. 도구가 원본에 접근할 수 없으면 12장을 첨부하세요. ZIP을 지원하지 않는 경우 PNG를 개별 저장하고 아래 표대로 폴더를 구성하세요.

스튜디오는 이 기기에서 문구를 준비합니다. 사진을 이미지 생성 도구로 자동 전송하지 않습니다. 외부 서비스에 이미지를 첨부할 때는 그 서비스에서 사용할 권한이 있는 자료만 선택하세요.

## 파일명과 방향 맞추기

좌우는 **사진을 보는 사람의 화면 기준**입니다. 02는 코가 화면 왼쪽, 06은 오른쪽을 향합니다. 파일 번호는 서로 대응하지만 전신 측면과 두상 측면의 촬영 각도는 다릅니다.

| 전신 | 두상 | 카메라에 보이는 방향 |
| --- | --- | --- |
| `Body/00.png` | `Head/00.png` | 정면 0° |
| `Body/01.png` | — | 정면에서 화면 왼쪽으로 45° |
| `Body/02.png` | `Head/02.png` | 화면 왼쪽을 향하는 측면. 전신 90°, 두상 85° |
| `Body/03.png` | — | 화면 왼쪽으로 135° 돌아선 뒷모습 |
| `Body/04.png` | `Head/04.png` | 후면 180° |
| `Body/05.png` | — | 화면 오른쪽으로 135° 돌아선 뒷모습 |
| `Body/06.png` | `Head/06.png` | 화면 오른쪽을 향하는 측면. 전신 90°, 두상 85° |
| `Body/07.png` | — | 정면에서 화면 오른쪽으로 45° |

## 직접 촬영하기

- **배경과 복장**은 윤곽이 잘 보이도록 준비하세요. 바닥과 배경은 경계가 보이지 않는 순백색으로 맞추고 양쪽에서 부드러운 빛을 고르게 비춰 그림자를 없애세요. 안경과 장신구를 벗고, 모든 방향에서 같은 무지의 불투명한 짙은 회색 팬티만 착용하세요. 여성 모델은 어깨끈과 등 밴드가 없는 같은 색의 불투명한 접착식 브라를 함께 착용하세요. 양말과 신발은 벗으세요.
- **전신 카메라**는 삼각대에 수평으로 고정하세요. 광각 렌즈와 좌우 반전, 보정 필터, 배경 흐림은 피하세요. 거리, 배율, 노출과 화이트밸런스를 유지하고 바닥의 중심점에서 몸 전체를 45°씩 돌리세요.
- **전신**은 카메라를 키의 절반 높이 부근에 놓고 촬영하세요. 양팔을 어깨 높이로 수평으로 뻗고 팔꿈치를 편 채 손바닥을 아래로 향하세요. 발은 정면을 향해 살짝 벌리세요. 정수리·손끝·뒤꿈치·발끝 바깥에 흰 여백을 남기세요. 정확한 측면에서는 먼 쪽 손과 다리가 가려져도 자세를 그대로 유지하세요.
### 두상 4장 촬영 규격

[머리프롬프트.md 원문](head-prompt.ko.md)을 사진 가이드의 **두상 4장** 아래에서도 내려받을 수 있습니다. 전신과 연결하려면 `Body/00.png`을 기준으로 `Head/00.png`을 먼저 만들고 나머지 세 방향은 두 정면 사진을 함께 참조하세요.

모델은 턱을 수평으로 유지하고 시선은 몸 정면을 향합니다. 입을 편하게 다물고 눈은 자연스럽게 뜹니다. 모델은 움직이지 않고 카메라만 옮기세요. 망원 렌즈를 쓰고 **카메라에서 각 컷의 기준점까지 2.20 m**를 유지합니다. 좌우 기울기(롤)는 0°입니다. 수평각은 네 장 모두 정면 00에서 각각 잽니다. 양쪽 측면은 완전한 옆모습에서 정면 쪽으로 5° 돌아온 위치입니다.

| 파일 | 수평각 | 기준점과 카메라 높이 | 카메라 방향 |
| --- | --- | --- | --- |
| `Head/00.png` | 정면 0° | 두 눈 사이 중심보다 약 7.7 cm 위 | 아래로 2° |
| `Head/02.png` | 코가 화면 왼쪽을 향하는 85° | 가까운 눈보다 약 7.7 cm 아래 | 위로 2° |
| `Head/04.png` | 후면 180° | 양쪽 귀 중심을 이은 선의 중점과 같은 높이 | 수평 0° |
| `Head/06.png` | 코가 화면 오른쪽을 향하는 85° | 가까운 눈보다 약 7.7 cm 아래 | 위로 2° |

정면에서 정수리 위에 약 5% 여백을 두고 정수리부터 턱끝까지 화면 높이의 약 80%를 채우세요. 목과 어깨 윗부분이 잘리면 정면 구도부터 넓히세요. 이후에는 초점거리, 화각, 확대율, 크롭 크기, 조명, 노출과 화이트밸런스를 고정하고 중심만 옮깁니다.

정수리, 귀, 코끝, 턱끝과 뒤통수가 잘리지 않도록 합니다. 양쪽 귀의 굴곡과 턱선의 비대칭을 그대로 남기고, 오른쪽을 만들 때 왼쪽을 반전하지 마세요.

## 검토하고 불러오기

- **전신+얼굴 → ZIP 불러오기**를 누르거나 사진 ZIP을 스튜디오에 끌어 놓으세요. 압축을 풀지 않아도 됩니다.
- ZIP 안에는 `Body`의 00~07과 `Head`의 00·02·04·06 사진 12장만 넣으세요. 폴더 두 개를 상위 폴더 하나로 감싸도 됩니다. 암호 없는 일반 ZIP(저장 또는 Deflate)을 사용하세요. 브라우저에서 12장을 모두 확인한 뒤 입력을 교체합니다. 오류가 나면 기존 사진은 그대로 남습니다.
- 12장을 확대해 같은 얼굴과 체형인지 살펴보세요. 눈동자와 귀 모양이 어색하거나 손가락이 빠지고 발끝이 잘린 사진, 흔들리거나 좌우가 바뀐 사진은 해당 방향만 다시 만드세요. 묶음별로 인물 크기를 일정하게 유지하세요.
- JPG·PNG·WebP 형식의 정지 사진으로 한 장씩 저장하세요. 각 변은 192~10,000px이며 파일 한 개는 최대 2,600만 화소, 16MB입니다. 정사각형으로 찍으면 T자세를 담기 편합니다.
- 한 상위 폴더 아래에 `Body`와 `Head` 폴더를 만들고 표에 맞게 번호를 붙여 저장하세요. **전신+얼굴 → 폴더 선택**에서 두 폴더가 들어 있는 상위 폴더를 여세요. 파일 12개를 한 번에 선택한다면 `Body_00.png`, `Head_00.png`처럼 이름을 구분하세요. 각 칸을 눌러 한 장씩 넣어도 됩니다.
- 생성을 시작하기 전에 미리 보기 12칸을 표와 대조하세요. 방향이 다르면 해당 칸을 눌러 교체하세요.

## 바로 복사해 쓰는 프롬프트

아래 예시는 가상의 성인 한 명을 기준으로 했습니다. 인물 특징을 바꾸려면 각 문구의 Appearance 줄에서 얼굴과 체형을 동일하게 수정하세요. 머리카락이나 겉옷이 나온 정면 사진은 다른 각도를 만들기 전에 다시 생성하세요. 원하는 항목을 펼치면 해당 지시문 전체를 복사할 수 있습니다.

<details>
<summary>12장 일괄 생성과 ZIP 다운로드</summary>

```text
Create 12 separate square PNG files, one view per file. No collage, grid or contact sheet. Use the filenames below only when saving.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

First make Body/00.png and lock it as the reference for identity, bald scalp, underwear and pose. Use it for the other seven full-body views and Head/00.png. Use both front images as references for the other three head views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Body/00.png — Straight front, 0 degrees. Nose and torso face the camera squarely.
Body/01.png — Front three-quarter view, 45 degrees toward screen left.
Body/02.png — Exact profile, 90 degrees. Nose points to screen left.
Body/03.png — Rear three-quarter view, 135 degrees toward screen left. Show mostly the back.
Body/04.png — Straight back, 180 degrees. Face completely hidden.
Body/05.png — Rear three-quarter view, 135 degrees toward screen right. Show mostly the back.
Body/06.png — Exact profile, 90 degrees. Nose points to screen right.
Body/07.png — Front three-quarter view, 45 degrees toward screen right.

For the four head close-ups, keep the subject still, upright, chin level and gaze forward relative to the body. Move only the camera. Keep its distance to the specified target at 2.20 m, with 0 degrees of roll. Measure each angle from Head/00.png. The side views are 5 degrees toward the front from true profile. Frame Head/00.png once with about 5% space above the crown and about 80% of the square height from crown to chin. Widen this first framing if needed to include the neck and shoulder tops. Lock focal length, field of view, zoom, crop size, exposure and white balance. Recenter only. Keep the same bald scalp, natural skin detail, neck and ear shape. Lips closed, eyes naturally open. No makeup, collars, straps or jewelry. Keep the crown, ears, nose, chin and back of the head in frame. Preserve natural occlusion and asymmetry.

Head/00.png — Front, 0 degrees. Place the camera about 7.7 cm above the midpoint between the eyes and aim 2 degrees down. Keep the eyes level and the facial midline vertical.
Head/02.png — Left, 85 degrees from the front. Nose points to screen left. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Show the near ear rim and folds, nostril, lips and jaw-to-neck contour.
Head/04.png — Back, 180 degrees. Place the camera at the height of the midpoint between the ear centers and aim horizontally, 0 degrees. Include the back of the head, backs of both ears and nape.
Head/06.png — Right, 85 degrees from the front. Nose points to screen right. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Preserve this side’s ear, nose, lips, jaw and skin details. Never mirror Head/02.png.

When all 12 views are ready, create and attach one downloadable TENSORA-12-Inputs.zip. Keep the original PNGs at full resolution. Put Body/ and Head/ directly at the root of the ZIP with exactly the 12 file paths listed above. Include no other files.

Reopen the ZIP and check that all 8 body and 4 head PNGs are readable and each requested view appears once. If any views are missing or ambiguous, identify them and ask for them before packing. Never substitute a duplicate or a mirrored view.

If you cannot create or attach a ZIP, say so and provide the individual PNGs with their intended paths. Only give a download link if the file actually exists.
```

</details>

<details>
<summary>Body/00.png · 정면 기준 사진</summary>

```text
Create one square PNG. Save as Body/00.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Create the master front reference for this character.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Straight front, 0 degrees. Nose and torso face the camera squarely.
```

</details>

<details>
<summary>Body/01.png</summary>

```text
Create one square PNG. Save as Body/01.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Front three-quarter view, 45 degrees toward screen left.
```

</details>

<details>
<summary>Body/02.png</summary>

```text
Create one square PNG. Save as Body/02.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Exact profile, 90 degrees. Nose points to screen left.
```

</details>

<details>
<summary>Body/03.png</summary>

```text
Create one square PNG. Save as Body/03.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Rear three-quarter view, 135 degrees toward screen left. Show mostly the back.
```

</details>

<details>
<summary>Body/04.png</summary>

```text
Create one square PNG. Save as Body/04.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Straight back, 180 degrees. Face completely hidden.
```

</details>

<details>
<summary>Body/05.png</summary>

```text
Create one square PNG. Save as Body/05.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Rear three-quarter view, 135 degrees toward screen right. Show mostly the back.
```

</details>

<details>
<summary>Body/06.png</summary>

```text
Create one square PNG. Save as Body/06.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Exact profile, 90 degrees. Nose points to screen right.
```

</details>

<details>
<summary>Body/07.png</summary>

```text
Create one square PNG. Save as Body/07.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

For the eight body views, keep the camera level and turn the whole person as one unit. Full body in a strict T-pose, straight arms at shoulder height. Palms face down. Keep wrists neutral, thumbs pointing forward, fingers straight with small natural gaps. Keep the same finger lengths, nails and joint positions in every view. Stand barefoot with both feet flat, slightly apart and parallel, toes forward. Preserve five anatomically distinct toes per foot, natural toe spacing and length, and the same ankle, heel and arch shape. Do not force hidden fingers or toes into view. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile. Preserve the exact garment cut, leg openings and waistband height relative to the hips when rotating.

Front three-quarter view, 45 degrees toward screen right.
```

</details>

<details>
<summary>Head/00.png</summary>

```text
Create one square PNG. Save as Head/00.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

For the four head close-ups, keep the subject still, upright, chin level and gaze forward relative to the body. Move only the camera. Keep its distance to the specified target at 2.20 m, with 0 degrees of roll. Measure each angle from Head/00.png. The side views are 5 degrees toward the front from true profile. Frame Head/00.png once with about 5% space above the crown and about 80% of the square height from crown to chin. Widen this first framing if needed to include the neck and shoulder tops. Lock focal length, field of view, zoom, crop size, exposure and white balance. Recenter only. Keep the same bald scalp, natural skin detail, neck and ear shape. Lips closed, eyes naturally open. No makeup, collars, straps or jewelry. Keep the crown, ears, nose, chin and back of the head in frame. Preserve natural occlusion and asymmetry.

Front, 0 degrees. Place the camera about 7.7 cm above the midpoint between the eyes and aim 2 degrees down. Keep the eyes level and the facial midline vertical.
```

</details>

<details>
<summary>Head/02.png</summary>

```text
Create one square PNG. Save as Head/02.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png and Head/00.png front references exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

For the four head close-ups, keep the subject still, upright, chin level and gaze forward relative to the body. Move only the camera. Keep its distance to the specified target at 2.20 m, with 0 degrees of roll. Measure each angle from Head/00.png. The side views are 5 degrees toward the front from true profile. Frame Head/00.png once with about 5% space above the crown and about 80% of the square height from crown to chin. Widen this first framing if needed to include the neck and shoulder tops. Lock focal length, field of view, zoom, crop size, exposure and white balance. Recenter only. Keep the same bald scalp, natural skin detail, neck and ear shape. Lips closed, eyes naturally open. No makeup, collars, straps or jewelry. Keep the crown, ears, nose, chin and back of the head in frame. Preserve natural occlusion and asymmetry.

Left, 85 degrees from the front. Nose points to screen left. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Show the near ear rim and folds, nostril, lips and jaw-to-neck contour.
```

</details>

<details>
<summary>Head/04.png</summary>

```text
Create one square PNG. Save as Head/04.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png and Head/00.png front references exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

For the four head close-ups, keep the subject still, upright, chin level and gaze forward relative to the body. Move only the camera. Keep its distance to the specified target at 2.20 m, with 0 degrees of roll. Measure each angle from Head/00.png. The side views are 5 degrees toward the front from true profile. Frame Head/00.png once with about 5% space above the crown and about 80% of the square height from crown to chin. Widen this first framing if needed to include the neck and shoulder tops. Lock focal length, field of view, zoom, crop size, exposure and white balance. Recenter only. Keep the same bald scalp, natural skin detail, neck and ear shape. Lips closed, eyes naturally open. No makeup, collars, straps or jewelry. Keep the crown, ears, nose, chin and back of the head in frame. Preserve natural occlusion and asymmetry.

Back, 180 degrees. Place the camera at the height of the midpoint between the ear centers and aim horizontally, 0 degrees. Include the back of the head, backs of both ears and nape.
```

</details>

<details>
<summary>Head/06.png</summary>

```text
Create one square PNG. Save as Head/06.png. Do not print the filename on the image.

Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Match the attached Body/00.png and Head/00.png front references exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a long lens with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

For the four head close-ups, keep the subject still, upright, chin level and gaze forward relative to the body. Move only the camera. Keep its distance to the specified target at 2.20 m, with 0 degrees of roll. Measure each angle from Head/00.png. The side views are 5 degrees toward the front from true profile. Frame Head/00.png once with about 5% space above the crown and about 80% of the square height from crown to chin. Widen this first framing if needed to include the neck and shoulder tops. Lock focal length, field of view, zoom, crop size, exposure and white balance. Recenter only. Keep the same bald scalp, natural skin detail, neck and ear shape. Lips closed, eyes naturally open. No makeup, collars, straps or jewelry. Keep the crown, ears, nose, chin and back of the head in frame. Preserve natural occlusion and asymmetry.

Right, 85 degrees from the front. Nose points to screen right. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Preserve this side’s ear, nose, lips, jaw and skin details. Never mirror Head/02.png.
```

</details>

<details>
<summary>이미 만든 12장으로 ZIP 만들기</summary>

```text
Package the 12 existing reference images from this conversation or the supplied files. Do not generate, edit or resize any images. Match each view to its path below.

Body/00.png — Straight front, 0 degrees. Nose and torso face the camera squarely.
Body/01.png — Front three-quarter view, 45 degrees toward screen left.
Body/02.png — Exact profile, 90 degrees. Nose points to screen left.
Body/03.png — Rear three-quarter view, 135 degrees toward screen left. Show mostly the back.
Body/04.png — Straight back, 180 degrees. Face completely hidden.
Body/05.png — Rear three-quarter view, 135 degrees toward screen right. Show mostly the back.
Body/06.png — Exact profile, 90 degrees. Nose points to screen right.
Body/07.png — Front three-quarter view, 45 degrees toward screen right.
Head/00.png — Front, 0 degrees. Place the camera about 7.7 cm above the midpoint between the eyes and aim 2 degrees down. Keep the eyes level and the facial midline vertical.
Head/02.png — Left, 85 degrees from the front. Nose points to screen left. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Show the near ear rim and folds, nostril, lips and jaw-to-neck contour.
Head/04.png — Back, 180 degrees. Place the camera at the height of the midpoint between the ear centers and aim horizontally, 0 degrees. Include the back of the head, backs of both ears and nape.
Head/06.png — Right, 85 degrees from the front. Nose points to screen right. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Preserve this side’s ear, nose, lips, jaw and skin details. Never mirror Head/02.png.

When all 12 views are ready, create and attach one downloadable TENSORA-12-Inputs.zip. Keep the original PNGs at full resolution. Put Body/ and Head/ directly at the root of the ZIP with exactly the 12 file paths listed above. Include no other files.

Reopen the ZIP and check that all 8 body and 4 head PNGs are readable and each requested view appears once. If any views are missing or ambiguous, identify them and ask for them before packing. Never substitute a duplicate or a mirrored view.

If you cannot create or attach a ZIP, say so and provide the individual PNGs with their intended paths. Only give a download link if the file actually exists.
```

</details>

## 손과 발 확대 사진 추가 프롬프트

사진 가이드의 12장 + 확대 4장 버튼은 기본 12장과 별도 참고 사진 4장을 한 번에 요청합니다. 확대 사진은 현재 입력으로 사용하지 않습니다. ZIP에는 기본 12장만 넣으세요. 아래 문구를 따로 쓸 때는 같은 대화에 Body/00.png를 첨부하세요.

```text
Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Create two separate high-resolution PNG reference photos of the same adult's hands from Body/00.png. Hands-Back.png shows the backs of both hands. Hands-Palm.png shows both palms. Use the same subject, skin tone, nail details, lighting and scale. Place the subject's right hand on screen left and left hand on screen right in each image. Show the appropriate anatomical thumb orientation for each view. Include both wrists and a short part of the forearms. Point fingertips upward. Keep all ten digits relaxed, straight, separated, fully visible and in focus. Each hand should span at least 768 pixels from wrist to fingertip. Use a perpendicular camera and even diffuse light on plain white. No labels, accessories, mirrored duplicates, crops or collages.
```

```text
Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Create two separate high-resolution PNG reference photos of both bare feet of the same adult from Body/00.png. Feet-Top.png is a perpendicular view from above. Feet-Front.png is a low frontal view at toe height. Keep the feet flat, parallel, slightly apart and pointing forward, with the same resting toe spread in both views. Preserve the inner big toe, four smaller toes in their natural length order, nail beds, toe gaps, ankles and heel outline as visible from each angle. Include the entire feet and both ankles in frame. Keep scale, skin tone and lighting consistent. Use a neutral white background with soft diffuse light. No labels, mirrored duplicates, stretched toes, props or collages.
```
