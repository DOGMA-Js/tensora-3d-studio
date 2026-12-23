# Make the 12 photos for Body + Head

[한국어](photo-guide.ko.md) · [Back to TENSORA 3D Studio](../README.md)

Use **eight full-body T-poses and four head close-ups of the same adult**. Each file contains one view. Keep the face, proportions, outfit, lighting and camera settings consistent. You can shoot the set with a camera or create a fictional adult with an image generator.

> **Before you generate.** Clothes and hair do not become separate meshes. Their shapes and colors can remain on the body or head. This includes underwear. For a character you plan to dress or style later, start with a completely bald, barefoot adult in plain, opaque underwear only.

## Copy the prompts in Studio

1. Choose **Open photo guide** on your first visit. You can reopen **Photo guide** beside Help. Describe the face and build, for example “an adult woman with brown eyes and an oval face.” Leave the field empty to use the example. The prompts already specify a bald scalp and underwear. You can change the interface language in Settings. The prompt instructions remain in English, and Studio inserts your description as typed.
2. Choose **Copy 12 views + ZIP prompt** and paste it into your image generator. The prompt requests all 12 images in one downloadable `TENSORA-12-Inputs.zip` file if the tool supports attachments. For a collage or inconsistent faces, use the single-view workflow below.
3. For single images, choose **Copy front reference** and make `Body/00.png`. Check the face, posture, fingers and feet. Keep this exact file for every later request.
4. Attach `Body/00.png` in the generator, then click one filename in Studio and paste its prompt. Repeat for the other seven body views and `Head/00.png`. For the remaining three head views, attach **both** front files each time. Reuse the generator’s identity reference feature if available.
5. To retry a view, keep the original references and copy just that view again. **Preview prompt** shows the current text. If clipboard access is blocked, copy the selected text manually with Ctrl+C or ⌘C.
6. If you made one view at a time, choose **Copy ZIP-only prompt** and paste it into the same chat. Attach the 12 originals if the tool cannot access them. If ZIP creation is unavailable, save the PNGs individually and use the folder layout below.

Studio prepares the text locally. It does not send reference images or contact an image generator. Only share images you are authorized to use with your chosen service.

## Name each view

Left and right are measured **on the screen**. In 02 the nose points left. In 06 it points right. Keep the head and torso aligned as the subject turns.

| Body | Head | Direction seen by the camera |
| --- | --- | --- |
| `Body/00.png` | `Head/00.png` | Straight front, 0° |
| `Body/01.png` | — | Front three-quarter, 45° toward screen left |
| `Body/02.png` | `Head/02.png` | Left profile, 90° |
| `Body/03.png` | — | Back three-quarter, 135° toward screen left |
| `Body/04.png` | `Head/04.png` | Straight back, 180° |
| `Body/05.png` | — | Back three-quarter, 135° toward screen right |
| `Body/06.png` | `Head/06.png` | Right profile, 90° |
| `Body/07.png` | — | Front three-quarter, 45° toward screen right |

## Shoot with a camera

- **Prepare the space.** Use a pure white floor and seamless white background. Light the person evenly from both sides so no shadow falls across the backdrop. Remove props, glasses and jewelry. Wear only plain, opaque charcoal briefs and, for women, a matching opaque strapless, backless adhesive bra. Keep the same underwear in every view. Leave feet bare.
- **Lock the camera.** Use a level tripod, avoid a wide-angle lens and disable mirroring, filters and portrait blur. Keep distance, zoom, exposure and white balance constant within each set. Mark a center point on the floor. Turn the whole person on that point, 45° per body view and 90° per head view.
- **Full body.** Set the camera near the midpoint of the standing person. Extend both arms horizontally at shoulder height with elbows straight and palms down. Point the feet forward and keep them slightly apart. Leave white space around the crown, fingertips, heels and toes. In profile, the far hand and leg may be hidden by the near ones. Keep the pose unchanged.
- **Head.** Reframe once at eye level, from just above the crown to the base of the neck and tops of the shoulders. Keep the chin level, eyes open, lips closed and expression neutral. Keep the scalp completely bald from crown to nape and leave the ears unobstructed. Check both ear outlines and the shape of the nose in the profiles. The rear view should show the back of the head.

## Check and import

- In **Body + Head**, choose **Load ZIP** or drop the photo ZIP into Studio. You can leave the archive compressed.
- Include only the 12 photos in `Body` (00–07) and `Head` (00, 02, 04, 06). One shared parent folder is fine. Use a standard ZIP with no password, stored or Deflate. The browser checks all 12 photos before replacing the current set. If the check fails, your previous photos stay in place.
- Compare the 12 images at full size. Check for a changed face, distorted pupils or ears, missing fingers, clipped toes, motion blur and reversed left/right views. Redo only the affected files. Keep a consistent scale within each set.
- Save separate, still JPG, PNG or WebP files. Each side must be 192–10,000 pixels. Each file must be at most 26 megapixels and 16 MB. A square canvas is convenient for the T-pose.
- Put the numbered files in sibling folders named `Body` and `Head`. In **Body + Head → Choose folder**, select the parent that contains both folders. If selecting all twelve as individual files, use names such as `Body_00.png` and `Head_00.png`. You can also select an image directly in its matching slot.
- Confirm that all 12 previews match the table before you start. If a view is wrong, select its slot to replace it.

## Ready-to-paste prompts

The example uses one fictional adult. Edit the face and build in the Appearance line consistently throughout. If the front reference shows scalp hair or outer clothing, remake it before creating the other views. Each expandable section contains a complete prompt.

<details>
<summary>Generate all 12 views and download a ZIP</summary>

```text
Create 12 separate square PNG files, one view per file. No collage, grid or contact sheet. Use the filenames below only when saving.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

First make Body/00.png and lock it as the reference for identity, bald scalp, underwear and pose. Use it for the other seven full-body views and Head/00.png. Use both front images as references for the other three head views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Body/00.png — Straight front, 0 degrees. Nose and torso face the camera squarely.
Body/01.png — Front three-quarter view, 45 degrees toward screen left.
Body/02.png — Exact profile, 90 degrees. Nose points to screen left.
Body/03.png — Rear three-quarter view, 135 degrees toward screen left. Show mostly the back.
Body/04.png — Straight back, 180 degrees. Face completely hidden.
Body/05.png — Rear three-quarter view, 135 degrees toward screen right. Show mostly the back.
Body/06.png — Exact profile, 90 degrees. Nose points to screen right.
Body/07.png — Front three-quarter view, 45 degrees toward screen right.

Close-up of the same head, from just above the crown to the base of the neck and tops of shoulders. Use a fixed eye-level camera, distance and scale for all four views. Keep a neutral expression, lips closed and eyes naturally open and aligned. Show the completely bald scalp, bare neck and shoulder tops. Keep the frame tight around the head. No collars, straps or jewelry. Preserve each ear’s shape, position and folds. Show only the features actually visible at this angle.

Head/00.png — Straight front, 0 degrees. Nose and torso face the camera squarely.
Head/02.png — Exact profile, 90 degrees. Nose points to screen left.
Head/04.png — Straight back, 180 degrees. Face completely hidden.
Head/06.png — Exact profile, 90 degrees. Nose points to screen right.

When all 12 views are ready, create and attach one downloadable TENSORA-12-Inputs.zip. Keep the original PNGs at full resolution. Put Body/ and Head/ directly at the root of the ZIP with exactly the 12 file paths listed above. Include no other files.

Reopen the ZIP and check that all 8 body and 4 head PNGs are readable and each requested view appears once. If any views are missing or ambiguous, identify them and ask for them before packing. Never substitute a duplicate or a mirrored view.

If you cannot create or attach a ZIP, say so and provide the individual PNGs with their intended paths. Only give a download link if the file actually exists.
```

</details>

<details>
<summary>Body/00.png · master front reference</summary>

```text
Create one square PNG. Save as Body/00.png. Do not print the filename on the image.

Create the master front reference for this character.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Straight front, 0 degrees. Nose and torso face the camera squarely.
```

</details>

<details>
<summary>Body/01.png</summary>

```text
Create one square PNG. Save as Body/01.png. Do not print the filename on the image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Front three-quarter view, 45 degrees toward screen left.
```

</details>

<details>
<summary>Body/02.png</summary>

```text
Create one square PNG. Save as Body/02.png. Do not print the filename on the image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Exact profile, 90 degrees. Nose points to screen left.
```

</details>

<details>
<summary>Body/03.png</summary>

```text
Create one square PNG. Save as Body/03.png. Do not print the filename on the image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Rear three-quarter view, 135 degrees toward screen left. Show mostly the back.
```

</details>

<details>
<summary>Body/04.png</summary>

```text
Create one square PNG. Save as Body/04.png. Do not print the filename on the image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Straight back, 180 degrees. Face completely hidden.
```

</details>

<details>
<summary>Body/05.png</summary>

```text
Create one square PNG. Save as Body/05.png. Do not print the filename on the image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Rear three-quarter view, 135 degrees toward screen right. Show mostly the back.
```

</details>

<details>
<summary>Body/06.png</summary>

```text
Create one square PNG. Save as Body/06.png. Do not print the filename on the image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Exact profile, 90 degrees. Nose points to screen right.
```

</details>

<details>
<summary>Body/07.png</summary>

```text
Create one square PNG. Save as Body/07.png. Do not print the filename on the image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Underwear only. Plain, opaque, matte charcoal briefs. For a woman, add a matching opaque strapless, backless adhesive bra with full coverage. No other clothing or accessories. Bare feet, bare legs, bare arms, bare shoulders and uncovered back. Keep this exact underwear identical in all eight body views.

Full body in a strict T-pose. Straight arms extend sideways at shoulder height, palms down, fingers extended, legs straight and feet slightly apart, pointing forward. Include the crown, both hands, fingertips, heels and toes with a small white margin on all sides. Keep camera height, distance, zoom and framing fixed across all body views. Allow natural limb overlap in profile.

Front three-quarter view, 45 degrees toward screen right.
```

</details>

<details>
<summary>Head/00.png</summary>

```text
Create one square PNG. Save as Head/00.png. Do not print the filename on the image.

Match the attached Body/00.png front reference exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Close-up of the same head, from just above the crown to the base of the neck and tops of shoulders. Use a fixed eye-level camera, distance and scale for all four views. Keep a neutral expression, lips closed and eyes naturally open and aligned. Show the completely bald scalp, bare neck and shoulder tops. Keep the frame tight around the head. No collars, straps or jewelry. Preserve each ear’s shape, position and folds. Show only the features actually visible at this angle.

Straight front, 0 degrees. Nose and torso face the camera squarely.
```

</details>

<details>
<summary>Head/02.png</summary>

```text
Create one square PNG. Save as Head/02.png. Do not print the filename on the image.

Match the attached Body/00.png and Head/00.png front references exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Close-up of the same head, from just above the crown to the base of the neck and tops of shoulders. Use a fixed eye-level camera, distance and scale for all four views. Keep a neutral expression, lips closed and eyes naturally open and aligned. Show the completely bald scalp, bare neck and shoulder tops. Keep the frame tight around the head. No collars, straps or jewelry. Preserve each ear’s shape, position and folds. Show only the features actually visible at this angle.

Exact profile, 90 degrees. Nose points to screen left.
```

</details>

<details>
<summary>Head/04.png</summary>

```text
Create one square PNG. Save as Head/04.png. Do not print the filename on the image.

Match the attached Body/00.png and Head/00.png front references exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Close-up of the same head, from just above the crown to the base of the neck and tops of shoulders. Use a fixed eye-level camera, distance and scale for all four views. Keep a neutral expression, lips closed and eyes naturally open and aligned. Show the completely bald scalp, bare neck and shoulder tops. Keep the frame tight around the head. No collars, straps or jewelry. Preserve each ear’s shape, position and folds. Show only the features actually visible at this angle.

Straight back, 180 degrees. Face completely hidden.
```

</details>

<details>
<summary>Head/06.png</summary>

```text
Create one square PNG. Save as Head/06.png. Do not print the filename on the image.

Match the attached Body/00.png and Head/00.png front references exactly in identity.

Appearance: Adult woman with brown eyes, an oval face and natural skin texture.

Neutral 3D modeling reference of one adult. The scalp is completely bald in every view, with smooth skin from forehead to nape. No scalp hair, stubble, hairline, wig or cap. Keep natural eyebrows and eyelashes. Leave the ears unobstructed. Use a solid pure white (#FFFFFF) background and floor with even diffuse light, no cast shadows, horizon, props, text, logo or watermark. Use a level, long-lens camera with minimal perspective distortion. Keep the same face, proportions, bald scalp, skin tone and lighting in every image. Turn the whole person as one unit. Keep the chin level and gaze straight ahead relative to the face. Never mirror a view.

Close-up of the same head, from just above the crown to the base of the neck and tops of shoulders. Use a fixed eye-level camera, distance and scale for all four views. Keep a neutral expression, lips closed and eyes naturally open and aligned. Show the completely bald scalp, bare neck and shoulder tops. Keep the frame tight around the head. No collars, straps or jewelry. Preserve each ear’s shape, position and folds. Show only the features actually visible at this angle.

Exact profile, 90 degrees. Nose points to screen right.
```

</details>

<details>
<summary>Package 12 existing views as a ZIP</summary>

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
Head/00.png — Straight front, 0 degrees. Nose and torso face the camera squarely.
Head/02.png — Exact profile, 90 degrees. Nose points to screen left.
Head/04.png — Straight back, 180 degrees. Face completely hidden.
Head/06.png — Exact profile, 90 degrees. Nose points to screen right.

When all 12 views are ready, create and attach one downloadable TENSORA-12-Inputs.zip. Keep the original PNGs at full resolution. Put Body/ and Head/ directly at the root of the ZIP with exactly the 12 file paths listed above. Include no other files.

Reopen the ZIP and check that all 8 body and 4 head PNGs are readable and each requested view appears once. If any views are missing or ambiguous, identify them and ask for them before packing. Never substitute a duplicate or a mirrored view.

If you cannot create or attach a ZIP, say so and provide the individual PNGs with their intended paths. Only give a download link if the file actually exists.
```

</details>
