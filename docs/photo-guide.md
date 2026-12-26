# Make the 12 photos for Body + Head

[한국어](photo-guide.ko.md) · [Back to TENSORA 3D Studio](../README.md)

Use **eight full-body T-poses and four head close-ups of the same adult**. Each file contains one view. Keep the face, proportions, outfit, lighting and camera settings consistent. You can shoot the set with a camera or create a fictional adult with an image generator.

> **Before you generate.** Clothes and hair do not become separate meshes. Their shapes and colors can remain on the body or head. This includes underwear. For a character you plan to dress or style later, start with a completely bald, barefoot adult in plain, opaque underwear only.

## Copy the prompts in Studio

**Generation size**　Generate one square PNG per view. Use the highest native size available for the whole set within 16 MB per file. Start at 4K (4096 × 4096). If unsupported or too large, use 2K (2048 × 2048), then 1K (1024 × 1024). Request one image at a time if necessary. Do not split a grid or upscale smaller images.

1. Choose **Open photo guide** on your first visit. You can reopen **Photo guide** beside Help. Describe the face and build, for example “an adult woman with brown eyes and an oval face.” Leave the field empty to use the example. The prompts already specify a bald scalp and underwear. You can change the interface language in Settings. The prompt instructions remain in English, and Studio inserts your description as typed.
2. Choose **Copy 12 views + ZIP prompt** and paste it into your image generator. The prompt requests all 12 images in one downloadable `TENSORA-12-Inputs.zip` file if the tool supports attachments. For a collage or inconsistent faces, use the single-view workflow below.
3. For single images, choose **Copy front reference** and make `Body/00.png`. Check the face, posture, fingers and feet. Keep this exact file for every later request.
4. Attach `Body/00.png` in the generator, then click one filename in Studio and paste its prompt. Repeat for the other seven body views and `Head/00.png`. For the remaining three head views, attach **both** front files each time. Reuse the generator’s identity reference feature if available.
5. To retry a view, keep the original references and copy just that view again. **Preview prompt** shows the current text. If clipboard access is blocked, copy the selected text manually with Ctrl+C or ⌘C.
6. If you made one view at a time, choose **Copy ZIP-only prompt** and paste it into the same chat. Attach the 12 originals if the tool cannot access them. If ZIP creation is unavailable, save the PNGs individually and use the folder layout below.

Studio prepares the text locally. It does not send reference images or contact an image generator. Only share images you are authorized to use with your chosen service.

## Name each view

Left and right refer to the screen. The nose points left in 02 and right in 06. Body and head files share slot numbers but have different side angles.

| Body | Head | Direction seen by the camera |
| --- | --- | --- |
| `Body/00.png` | `Head/00.png` | Straight front, 0° |
| `Body/01.png` | — | Front three-quarter, 45° toward screen left |
| `Body/02.png` | `Head/02.png` | Nose toward screen left. Body 90°, head 85° |
| `Body/03.png` | — | Back three-quarter, 135° toward screen left |
| `Body/04.png` | `Head/04.png` | Straight back, 180° |
| `Body/05.png` | — | Back three-quarter, 135° toward screen right |
| `Body/06.png` | `Head/06.png` | Nose toward screen right. Body 90°, head 85° |
| `Body/07.png` | — | Front three-quarter, 45° toward screen right |

## Shoot with a camera

- **Prepare the space.** Use a pure white floor and seamless white background. Light the person evenly from both sides so no shadow falls across the backdrop. Remove props, glasses and jewelry. Wear only plain, opaque charcoal briefs and, for women, a matching opaque strapless, backless adhesive bra. Keep the same underwear in every view. Leave feet bare.
- **Body camera.** Use a level tripod, avoid wide-angle lenses, and disable mirroring, filters and background blur. Lock distance, zoom, exposure and white balance. Turn the whole person in 45° steps on one marked spot.
- **Full body.** Set the camera near the midpoint of the standing person. Extend both arms horizontally at shoulder height with elbows straight and palms down. Point the feet forward and keep them slightly apart. Leave white space around the crown, fingertips, heels and toes. In profile, the far hand and leg may be hidden by the near ones. Keep the pose unchanged.
### Four head views

The [original Korean head prompt](head-prompt.ko.md) is also available under **Head · 4** in the Studio photo guide. For a combined character, use `Body/00.png` to make `Head/00.png` first. Use both front images as references for the other three views.

Keep the subject still and upright, chin level, eyes naturally open and looking forward relative to the body, and lips gently closed. Move the camera only. Use a long lens and keep **2.20 m from the camera to each target**, with 0° roll. Measure each horizontal angle independently from the front. Both sides are 5° toward the front from a full profile.

| File | Horizontal angle | Camera height relative to target | Aim |
| --- | --- | --- | --- |
| `Head/00.png` | Front 0° | About 7.7 cm above the midpoint between the eyes | Down 2° |
| `Head/02.png` | Nose toward screen left, 85° | About 7.7 cm below the nearer eye | Up 2° |
| `Head/04.png` | Back 180° | Level with the midpoint between the ear centers | Level 0° |
| `Head/06.png` | Nose toward screen right, 85° | About 7.7 cm below the nearer eye | Up 2° |

Set the square framing on the front shot. Leave about 5% above the crown and use about 80% of the frame height from crown to chin. Widen this first framing to include the neck and shoulder tops if needed. Lock focal length, field of view, zoom, crop size, lighting, exposure and white balance, then recenter only.

Keep the crown, ears, nose tip, chin and back of the head in frame. Preserve the ear folds and natural asymmetry of the jaw. Capture the right view independently without mirroring the left.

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
<summary>Body/00.png · master front reference</summary>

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
Head/00.png — Front, 0 degrees. Place the camera about 7.7 cm above the midpoint between the eyes and aim 2 degrees down. Keep the eyes level and the facial midline vertical.
Head/02.png — Left, 85 degrees from the front. Nose points to screen left. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Show the near ear rim and folds, nostril, lips and jaw-to-neck contour.
Head/04.png — Back, 180 degrees. Place the camera at the height of the midpoint between the ear centers and aim horizontally, 0 degrees. Include the back of the head, backs of both ears and nape.
Head/06.png — Right, 85 degrees from the front. Nose points to screen right. Place the camera about 7.7 cm below the nearer eye and aim 2 degrees up. Preserve this side’s ear, nose, lips, jaw and skin details. Never mirror Head/02.png.

When all 12 views are ready, create and attach one downloadable TENSORA-12-Inputs.zip. Keep the original PNGs at full resolution. Put Body/ and Head/ directly at the root of the ZIP with exactly the 12 file paths listed above. Include no other files.

Reopen the ZIP and check that all 8 body and 4 head PNGs are readable and each requested view appears once. If any views are missing or ambiguous, identify them and ask for them before packing. Never substitute a duplicate or a mirrored view.

If you cannot create or attach a ZIP, say so and provide the individual PNGs with their intended paths. Only give a download link if the file actually exists.
```

</details>

## Optional hand and foot close-ups

The guide can request 12 inputs and four extra references together. Studio reads only the 12 input images. Keep close-ups separate from the ZIP. Attach the same Body/00.png when using the following prompts individually.

```text
Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Create two separate high-resolution PNG reference photos of the same adult's hands from Body/00.png. Hands-Back.png shows the backs of both hands. Hands-Palm.png shows both palms. Use the same subject, skin tone, nail details, lighting and scale. Place the subject's right hand on screen left and left hand on screen right in each image. Show the appropriate anatomical thumb orientation for each view. Include both wrists and a short part of the forearms. Point fingertips upward. Keep all ten digits relaxed, straight, separated, fully visible and in focus. Each hand should span at least 768 pixels from wrist to fingertip. Use a perpendicular camera and even diffuse light on plain white. No labels, accessories, mirrored duplicates, crops or collages.
```

```text
Generate each view as its own square PNG. Choose the highest native size supported for every image in the set, up to 16 MB per file. Use 4K (4096 × 4096) if available. If 4K is unavailable or exceeds the file limit, use 2K (2048 × 2048). If 2K is also unavailable or too large, generate at 1K (1024 × 1024). Use one size throughout. If the tool can only create one image at a time, generate the views separately. Never split a grid into individual views or upscale a smaller image.

Create two separate high-resolution PNG reference photos of both bare feet of the same adult from Body/00.png. Feet-Top.png is a perpendicular view from above. Feet-Front.png is a low frontal view at toe height. Keep the feet flat, parallel, slightly apart and pointing forward, with the same resting toe spread in both views. Preserve the inner big toe, four smaller toes in their natural length order, nail beds, toe gaps, ankles and heel outline as visible from each angle. Include the entire feet and both ankles in frame. Keep scale, skin tone and lighting consistent. Use a neutral white background with soft diffuse light. No labels, mirrored duplicates, stretched toes, props or collages.
```
