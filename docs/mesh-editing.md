# Edit a character with an AI assistant

[Connect Studio](../README.md#ai-editing) · [한국어 연결 안내](../README.ko.md#ai-편집)

Open a finished Studio job and choose **AI edit → Edit a copy**. Copy the prompt and add a specific request in your own words.

> Narrow the jaw slightly, bring the nose tip forward about 2 mm and compare both profiles. Leave the texture alone.

> 턱 폭을 조금 줄이고 코끝을 약 2mm 앞으로 내 주세요. 텍스처는 유지하고 양쪽 옆모습을 비교해 주세요.

After checking the code and the selected job, choose **Allow edits on copies**. You can leave input thumbnails off. Keep the tab open so the viewer can render each edited version. Use History to return to any earlier version. Rebuilding from the original photos starts a new fit and does not replay these edits.

## How a connected client edits

1. Call `gnm_review_request` with `{"edit":true}`. Show the code to the user. A request expires after two minutes. The user may decline, allow review only or grant editing permission.
2. Call `gnm_review_status`. Wait for `state` to be `approved`, check `canEdit`, and take the current `reviewId` from the response. Never infer permission from the request alone.
3. Call `gnm_review_view` with that ID and `kind` set to `clay`, `texture` or `wire`. Inspect the current mesh before changing it.
4. Call `gnm_review_edit` with that ID and a `changes` object. For the example above, the object could be `{"jawWidth":-1.5,"noseProjection":2}`. Only include changes the user requested.
5. Read status again. Use the **new** ID and wait for `preparing` to become false. Compare `before` with `clay` and inspect the textured view. After a saved edit, `before` is the preceding clay image. On an original fit, it may instead show the pre-correction mesh. Inspect the latest mesh before a further edit or report.
6. Send a brief report with `gnm_review_submit` or end access with `gnm_review_disconnect`. Each edit is saved immediately. Ending access leaves saved versions available in History.

If a preview stalls, bring the Studio tab forward and retry the preview there. Check History before repeating an edit. Changes accumulate on the last copy.

## Controls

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
