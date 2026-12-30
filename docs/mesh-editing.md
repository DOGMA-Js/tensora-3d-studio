# Shape a Studio mesh

## Local 1.2 sculpt integration

The manual panel edits a completed mesh and saves a new History revision. It preserves the source job, the local launcher's authentication and the AI review contract.

### Live interaction

The default tool is **Pan** (hand icon, H). Left-drag translates the view without changing the mesh or its history. **Adjust** retains click selection and direct slider dragging. A blue surface highlight follows the pointer in the sculpt viewport and clears on exit. It never enters the saved mesh or texture.

Slider input drives temporary frames in the viewport while the local engine calculates the validated geometry. Only the newest exact result can enable Save copy. Reset, undo, replacement and close invalidate outstanding drag frames and remove the highlight. The viewer supplies `sculptSnapshot()` for a local SCP1 copy of the displayed geometry. The panel retains the exact preview buffer separately. No new server permission or network entry point is involved.

- The panel reads a session-protected GET /api/sculpt/{id}/catalog. It returns {groups:[{id,label,en,area,controls:[{key,label,en,limit}]}],anchors:[{group,key,center:[x,y,z],radius}]}. Labels are Korean and en is English. Area is head, face or body. Anchors are in native GLB metres, radius in mm. The nearest anchor by normalized distance selects the group and default control for a click. Face-only results omit body groups.
- Preview and save accept {values:{key:number},strokes:[]} or the original flat adjustment object. Values are signed mm. A bare key applies to both sides. Suffix :pos or :neg restricts the adjustment to positive or negative model X with a tapered seam. Each stroke has {tool,center,normal,delta,radius,strength,mirror,invert}. Tool is grab, draw, smooth, inflate, pinch, crease or flatten. Center, unit normal and drag delta are 3-vectors in native GLB coordinates (metres). Radius is 2–180 mm, strength 0.01–1, mirror and invert are booleans. At most 128 strokes per saved revision. Preview returns the same SCP1 geometry as before. Saving requires the matching preview source digest. Do not authorize these operations over the AI bridge.
- The engine provides engine.sculpt_detail.catalog(source,mode) and engine.mesh_edit.validate_manual(values,mode), manual_preview(source,mode,values) and write_copy(...,manual=True). Validation accepts either payload and the latter two share the geometry calculation.
- The Three viewer exposes viewer.sculptInteraction(options) to install or update, viewer.sculptInteraction(null) to detach. Options are {tool,radius,onPick,onDrag,onStroke,onMenu,onShortcut}. Tool select handles region selection and direct slider drags. onPick(hit) on pointer down, onDrag({dx,dy,phase,hit}) with total pixel displacement, phase move/end/cancel. onStroke({tool,center,normal,delta,phase,invert,samples}) reports a brush path with phase move/end/cancel. Each sample supplies a surface center and normal. Grab keeps the initial point. Center, normal and delta use the units above. The panel previews a transient path and commits it as one undo action on release. hit={center,normal}. onMenu({x,y,hit}) receives client pixels and hit or null. onShortcut(action) uses undo, redo, radiusUp, radiusDown, strengthUp, strengthDown. Navigation remains available on middle drag or Alt+drag. No interaction outside the sculpt workspace.
- Ownership: engine owns shape math and catalog. Viewport owns ray hits, coordinates and pointer gestures. The panel owns region selection, history, tools and live preview requests. Integration owns desktop workbench, authentication, revisions, packaging and full workflow checks.

## Manual sculpting

### 작업 기록과 초기화

**작업 기록 → 삭제 기능 켜기**를 한 번 누르면 개별 삭제와 선택 삭제를 사용할 수 있습니다. 여러 항목을 체크하거나 **전체 선택**을 누르고 **선택 삭제**에서 대상과 수량을 확인하세요. 확인한 작업은 이 PC의 `jobs/.history-trash` 아래에 보관되므로 디스크 공간은 바로 늘어나지 않습니다. 원래 입력 사진과 이미 내보낸 파일은 유지됩니다. 이 기능은 설정의 실험실에서도 켜거나 끌 수 있습니다.

초기화 버튼은 확인 후 실행합니다. 취소하거나 Esc를 누르면 편집값이 그대로 유지됩니다.

### Windows 내보내기 위치

**내보내기 → 저장 폴더 직접 선택**을 켠 다음 파일 형식을 고르면 매번 Windows 폴더 선택창이 열립니다. V5의 내보내기에서도 같은 설정을 변경할 수 있습니다. 취소하면 저장을 건너뜁니다. 일반 GLB와 OBJ, 리깅 파일 및 Blender 프로젝트에 적용되며 관련 ZIP은 같은 폴더에 저장됩니다. 작업 기록에 사본을 저장하는 기능은 그대로 유지됩니다.

### 도구 팝업

**설정 → 실험실 → 작업 화면 → 도구 팝업**을 켜고 메시 생성, 조형, 부위·리깅, 모션 탭을 모델 위로 끌어 놓으세요. 제목을 끌어 위치를 바꾸고 **패널 복귀**를 누르면 원래 위치로 돌아갑니다. 부분 텍스처 보정은 메인 모델 위에서 별도 도구 팝업으로 열립니다.

### 부분 텍스처 보정 미리보기

영역을 선택한 뒤 강도, 색 맞춤, 경계 부드럽게, 의상 보호를 조절하면 수정본을 자동으로 계산합니다. 계산 중에도 값을 바꿀 수 있습니다. 마지막 미리보기만 한 번 적용하며 **영역 적용**을 누르면 그 결과를 확정하고 다음 보정을 이어갈 수 있습니다. 확정 전에 **사본 저장**을 누르면 현재 미리보기까지 저장합니다. 다른 영역으로 바꾸기 전에 유지할 보정은 먼저 확정하세요.

### 조형 도구 사용법

기본 도구는 **손바닥(화면 이동)**입니다. 모델을 끌어도 모양은 바뀌지 않습니다. 다른 도구를 쓰다가 손바닥 버튼이나 **H**로 돌아올 수 있습니다. 마우스가 닿는 표면의 파란빛은 편집 위치를 알려 주며 저장 파일에 남지 않습니다.

전신, 두상, 얼굴, Shape Atlas V5 슬라이더를 끌면 손을 놓기 전에도 화면에서 형태가 바뀝니다. 움직이는 동안에는 계산한 두 메시 사이의 미리보기를 표시합니다. **조형 결과 저장**은 최종 조절값의 검증이 끝나면 사용할 수 있습니다.

1. 완성된 결과 메시에서 **조형** 탭이나 왼쪽 도구막대의 얼굴·전신 아이콘을 선택합니다. 두상 2개, 얼굴 8개, 바디 12개 부위로 나뉩니다. **세부 설정**을 켜면 선택한 부위의 나머지 항목이 나타납니다. 꺼도 이미 조절한 값은 유지됩니다.
2. 모델에서 직접 형태를 바꾸려면 우클릭 메뉴에서 **부위 조절**을 선택하세요. 표면을 클릭하면 가까운 부위와 슬라이더가 선택됩니다. 모델을 끌어 값을 바꾸거나, 같은 부위에서 조절할 슬라이더를 먼저 선택한 뒤 끌 수 있습니다.
3. 모델 위에서 우클릭하거나 패널의 도구 버튼을 누릅니다. **대칭**은 모델 자체의 X축을 기준으로 양쪽을 조절합니다. **왼쪽**과 **오른쪽**은 모델 기준의 단측 슬라이더입니다. 비대칭 브러시는 마우스가 닿은 곳만 조절합니다.
4. **잡아당기기**는 처음 잡은 영역을 이동합니다. **쌓기**와 **부풀리기**는 표면을 올리며, **다듬기**, **모으기**, **주름**, **평탄화**는 요철과 윤곽을 다듬습니다. 반경은 2–180 mm, 강도는 1–100%입니다.

| 조작 | 기능 |
| --- | --- |
| Alt + 드래그 / 가운데 버튼 드래그 / 휠 | 회전 / 이동 / 확대·축소 |
| Shift + 드래그 / Ctrl + 드래그 | 임시 다듬기 / 브러시 방향 반전 |
| [ 또는 ] / Shift + [ 또는 ] | 반경 / 강도 조절 |
| Ctrl + Z / Ctrl + Shift + Z 또는 Ctrl + Y | 실행 취소 / 다시 실행 |

연속 드래그는 한 번에 되돌릴 수 있습니다. 한 번의 편집에서 브러시 지점을 최대 128개까지 기록합니다. 긴 선은 여러 지점을 사용합니다. 한도에 도달하면 사본을 저장하고 이어서 작업하세요. 저장한 결과를 다시 열면 적용된 모양이 새 기준이 됩니다.

Open a completed mesh, select **Sculpt** and adjust the head, face or body. Face-only meshes omit body controls. Each preview starts from the selected result, keeping its camera and texture. Reset restores that result. **Save copy** adds a new History entry with the previous mesh available for comparison. Export the saved copy as GLB or OBJ. Rebuilding from photos starts a new fit.

완성된 모델을 열고 **조형** 탭에서 **두상**, **얼굴**, **바디**를 선택하세요. 전신 모델에서 두상이나 얼굴로 전환하면 머리가 확대됩니다. 슬라이더를 선택하고 방향키를 누르면 0.1mm씩 바뀝니다. 표시값은 대략적인 이동량이며, 폭은 양쪽에 적용됩니다. 삼각형 뒤집힘을 방지하기 위해 변형량을 줄이면 적용 비율이 표시됩니다.

**원본 보기**로 조절 전과 비교하고, 값 옆의 화살표로 한 항목만 되돌리거나 **전체 초기화**로 모든 항목을 되돌릴 수 있습니다. **조형 결과 저장**을 누르면 작업 기록에 새 모델이 추가됩니다. 저장한 모델에서 조형을 다시 시작하면 저장된 형태가 기준값 0이 됩니다.

새 전신 모델은 골반 폭에 맞게 엉덩이 골을 자동으로 조형합니다. 이미 만든 전신은 **조형 → 바디 → 골반 → 엉덩이 골 깊이**에서 변경한 후 **조형 결과 저장**을 누르세요. 왼쪽과 오른쪽이 함께 움직이고 중앙선은 골반 아래를 돌아 앞쪽에서 부드럽게 끝납니다. 허벅지 사이가 좁은 체형은 아래쪽 조절량이 줄어듭니다. 0 mm는 중앙을 평평하게 만들고 초기화는 사본을 열었을 때의 깊이로 되돌립니다. 수치는 모델의 중앙선과 인접한 양쪽 정점 사이의 앞뒤 차이로, 사진에서 측정한 신체 치수가 아닙니다. 두꺼운 옷의 경우 깊이를 줄여 보세요.

New full-body fits use the native Body v4 midline. The fold wraps under the pelvis, tapers at the front and adapts to the spacing between the inner thighs. Sculpt → Body → Hips → Gluteal cleft depth adjusts existing results. This centered control displays the current depth in model millimetres. The catalog supplies baseMm and a fitted limit up to 40 mm. Preview and save send the signed delta from baseMm as gluteCleft with no side suffix. Reset restores the input shape. The automatic pass leaves the original GNM weights, vertex order and face-only path intact.

The manual catalog has 131 controls across 22 regions on full-body results, including 68 across 10 head and face regions. Manual sculpting does not require an AI review session. The AI controls listed later retain their original limits.

### Local editing contract

- The sculpt panel owns temporary slider values. The viewport applies only the latest response for the current result. Leave sculpting before changing the result, posing, reviewing or exporting. Unsaved previews never replace a job.
- The authenticated Studio tab posts a JSON object of nonzero adjustments in approximate millimetres to `/api/sculpt/{id}/preview` or `/api/sculpt/{id}/save`. Save echoes the preview's `X-Studio-Source` digest. The server resolves the completed source locally. It rejects invalid modes, names, ranges, stale sources and conflicting operations. The separate AI review protocol and its permission checks are unchanged.
- The geometry engine applies the same bounded edit for both operations. Preview returns `SCP1`, a little-endian float32 safety scale, then one block per unique GLB POSITION accessor until EOF. Each block contains its uint32 accessor index and uint32 vertex count followed by float32 XYZ positions and then XYZ normals, all little-endian. No photos or textures are returned by preview.
- Saving creates a new local job with the source as `base.glb`, edited GLB and OBJ, and revision metadata. The response is the completed job record. History, comparisons and downloads use that record. Existing jobs and rig settings stay intact.

## Edit a character with an AI assistant

[Connect Studio](../README.md#ai-editing) · [한국어 연결 안내](../README.ko.md#ai-편집)

Open a finished Studio job and choose **AI edit → Edit a copy**. Copy the prompt and add a specific request in your own words.

> Narrow the jaw slightly, bring the nose tip forward about 2 mm and compare both profiles. Leave the texture alone.

> 턱 폭을 조금 줄이고 코끝을 약 2mm 앞으로 내 주세요. 텍스처는 유지하고 양쪽 옆모습을 비교해 주세요.

After checking the code and the selected job, choose **Allow edits on copies**. You can leave input thumbnails off. Keep the tab open so the viewer can render each edited version. Use History to return to any earlier version. Rebuilding from the original photos starts a new fit and does not replay these edits.

### How a connected client edits

1. Call `gnm_review_request` with `{"edit":true}`. Show the code to the user. A request expires after two minutes. The user may decline, allow review only or grant editing permission.
2. Call `gnm_review_status`. Wait for `state` to be `approved`, check `canEdit`, and take the current `reviewId` from the response. Never infer permission from the request alone.
3. Call `gnm_review_view` with that ID and `kind` set to `clay`, `texture` or `wire`. Inspect the current mesh before changing it.
4. Call `gnm_review_edit` with that ID and a `changes` object. For the example above, the object could be `{"jawWidth":-1.5,"noseProjection":2}`. Only include changes the user requested.
5. Read status again. Use the **new** ID and wait for `preparing` to become false. Compare `before` with `clay` and inspect the textured view. After a saved edit, `before` is the preceding clay image. On an original fit, it may instead show the pre-correction mesh. Inspect the latest mesh before a further edit or report.
6. Send a brief report with `gnm_review_submit` or end access with `gnm_review_disconnect`. Each edit is saved immediately. Ending access leaves saved versions available in History.

If a preview stalls, bring the Studio tab forward and retry the preview there. Check History before repeating an edit. Changes accumulate on the last copy.

### AI controls

Use 1–10 numeric controls per edit, with at least one nonzero value. Shape values describe approximate local movements in millimetres. A width adjustment moves both sides, so the total width may change by more than the specified value. The effect tapers into surrounding vertices. Studio can reduce a requested change to avoid flipping triangles. Inspect the result and check `scale`, `moved`, `maxShiftMm` and `textureChanged` in the response.

| Area | Controls and allowed range |
| --- | --- |
| Nose | `noseProjection` ±5, `noseWidth` ±4 |
| Mouth | `lipProjection` ±3, `lipWidth` ±4, `lipFullness` ±2 |
| Chin and cheeks | `chinLength` ±6, `chinProjection` ±5, `jawWidth` ±5, `cheekWidth` ±4 |
| Brows and ears | `browHeight` ±3, `earSpread` ±5 |
| Torso, full body only | `shoulderWidth` ±12, `waistWidth` ±12, `hipWidth` ±10, `chestDepth` ±10 |
| Limbs, full body only | `upperArmRadius` ±5, `thighRadius` ±7, `calfRadius` ±5 |
| Surface smoothing | `smoothFace` 0–100%, `smoothBody` 0–100% (full body only) |
| Main texture | `shadowLift` 0–25%, `brightness` ±15% |

Positive projection moves a feature forward. Positive chin length lowers the chin, brow height raises the brows and ear spread moves the ears outward. Positive width, radius, depth and fullness increase the named feature. Texture adjustments apply to the main texture as a whole. Geometry-only OBJ exports do not carry texture changes.

## Scope and privacy

The tools work on native Studio meshes. They cannot execute scripts, edit arbitrary files or replace a job in place. Each new revision stores its mesh, a comparison mesh and local copies of the normalized inputs. Share input thumbnails only when you intend to send them to the client. Even rendered views can reveal identity.

Approval is bound to one client and one revision chain for up to 15 minutes. Disconnecting, revoking in Studio, expiry or a submitted report ends future access. If you revoke while an edit is being computed, Studio rechecks permission before saving. Data already received by the client may remain with its provider.


## 사진에 맞춰 조형하기

**설정 → 실험실 → 조형 → 사진 맞춤**을 켜고 조형 탭의 **사진 맞춤**에서 두상이나 전신을 선택한 뒤 **사진에 맞추기**를 누르면 해당 부위의 모양이 사진 윤곽에 가까워집니다. 점을 끌거나 슬라이더로 맞춘 정도를 조절하세요. **사진 맞춤 저장**은 바뀐 부분에 사진을 다시 입히고 작업 기록에 새 모델을 남깁니다. 원본은 그대로 유지됩니다.

한 번의 편집에서 사진 맞춤과 직접 조형을 합쳐 최대 128단계까지 되돌릴 수 있습니다. 점이나 슬라이더를 한 번 드래그하면 한 단계입니다. Ctrl+Z로 되돌리고 Ctrl+Y 또는 Ctrl+Shift+Z로 다시 실행합니다. 저장하거나 편집을 종료하면 기록은 초기화됩니다. 저장한 모델은 먼저 맞춘 부위가 아니라 처음 불러온 사진과 모델을 기준으로 외곽선을 표시합니다.

## Photo fit in the sculpting workspace

1. Open a completed face or combined body job with its original images. Enable **Settings → Lab → Sculpt → Photo matching**, then open Photo fit in Sculpt. The amber line follows the photographed silhouette and the teal sections show the approximate 3D envelope. Switch between the head and body where available. Select front, left, right or back to inspect the outline from that camera.
2. Click a handle to fit it to its measured limit. Click again to return that adjustment to zero, or drag along the guide. The percentage is the fraction of travel toward the target. The distance next to a feature is the estimated full travel, including depth, in model millimetres.
3. **Fit to photos** applies the available targets in the selected group. Undo and Redo share the latest 128 edits in the current session. A drag is one edit. Saving or closing starts a new history. Back in **Sculpt**, existing sliders and brush strokes still apply. The overlay guides these photo controls. It does not hard-clip arbitrary freehand brush strokes.
4. Compare the original and clay preview before saving. **Save photo fit** creates a new History entry. The original photographic registration is reused across revisions. The side guides follow the original pose at several heights while retaining the measured widths. It projects visible camera detail onto the adjusted areas and interpolates hidden scalp color behind extended ears. The original images and mesh stay intact.
5. The optional AI editing bridge accepts the same photo-based adjustments as percentages up to 100. This requires the normal edit grant, explicit source-preview sharing and inspection of the current mesh and source views. Use only supported features. Original full-resolution images stay local.

The envelope uses registered silhouettes and approximately orthographic cameras. It estimates shape from visible outlines, so it cannot establish exact hidden depth, concave anatomy or missing features. Without a side view, only the frontal contour is available. This workflow starts from a valid GNM mesh. It cannot recover a completely failed initial fit or create new topology. Verify extreme adjustments in profile before export.
