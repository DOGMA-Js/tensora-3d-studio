"""Calibrate head views and bake them onto the fitted body mesh only."""
from copy import copy
from pathlib import Path
import json, sys
from runtime import HEAD, head_to_body, CAMERA_RANGE
import cv2
import numpy as np
from PIL import Image
import body, body_views, face, face_views
from body_views import ramp

def progress(p,label):
    print("PROGRESS",p,label,file=sys.__stdout__,flush=True)

def _lens(fit, distance_cm, *, fit_fov=None):
    """Check the initial pinhole fit before reusing it for the native head solve."""
    try:
        meta = json.loads((fit/'fit.json').read_text('utf8'))
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict):
        return None
    meters, angle = meta.get('distance_m'), meta.get('fov_degrees')
    if (type(meters) not in (float, int) or meters != distance_cm/100 or
            type(angle) not in (float, int) or not 1 < angle < 120 or
            (fit_fov is not None and angle != fit_fov)):
        return None
    return round(distance_cm*10., 0), float(angle)


def _texture_optics(options):
    if 'textureDistance' not in options or 'textureFov' not in options:
        return None
    distance, fov = options['textureDistance'], options['textureFov']
    if (not face.valid_distance_cm(distance, (40, 500)) or
            type(fov) not in (int, float) or not 4 <= fov <= 100):
        raise face.InputError('텍스처 투영 거리는 40~500cm, 가로 화각은 4~100도로 설정해 주세요.')
    return round(distance*10., 0), float(fov)


def _texture_camera(xyz, aligned, skin, width, optics, camera):
    """Aim a pinhole at the registered centre of the head in this photograph."""
    from body_head_camera import PerspectiveCamera

    head = xyz[skin]
    centre = (head.min(0) + head.max(0)) * .5
    if camera is None:
        # At zero shape strength, only the original registered points are available.
        local = np.column_stack((head - centre, np.ones(len(head))))
        transform = np.linalg.lstsq(local, aligned[skin], rcond=None)[0]
        u, v = transform[:3].T
        u = u / np.linalg.norm(u)
        v = v - (v @ u) * u
        v = v / np.linalg.norm(v)
        rotation = np.stack((u, v, np.cross(v, u)))
        offset = transform[3]
    else:
        rotation = camera.R
        offset = camera.project(centre[None])[0]
    distance, fov = optics
    focal_px = width / (2. * np.tan(np.deg2rad(fov) * .5))
    return PerspectiveCamera(R=rotation, anchor=centre, scale=focal_px / distance,
                             inv_dist=1. / distance, offset=offset)


def portrait(job):
    folder=job/'head'
    if folder.is_symlink() or folder.resolve().parent!=job:
        raise face.InputError("얼굴 사진 저장 경로를 확인해 주세요.")
    config=job/'portrait.json'
    opts=json.loads(config.read_text('utf8')) if config.is_file() else {}
    if not isinstance(opts, dict) or not isinstance(opts.get('portraitLab', {}), dict):
        raise face.InputError('얼굴 사진의 복원 설정을 확인해 주세요.')
    lab=opts.get('portraitLab',{})
    texture_optics = _texture_optics(opts)
    if type(lab.get('cameraDistance', False)) is not bool:
        raise face.InputError('촬영 거리 보정 설정을 확인해 주세요.')
    measured=lab.get('cameraDistance') is True
    distance=opts.get('distance',None if measured else face.CAMERA_CM)
    fit_optics = face.fit_fov_options(opts)
    if not face.valid_distance_cm(distance, CAMERA_RANGE):
        raise face.InputError('촬영 거리는 20~1000cm 사이로 설정해 주세요.')
    fit=folder/'fit'
    face.progress=lambda p,label:progress(3+int(.40*p),label)
    def cached():
        if not face.cache_valid(folder, fit, distance, measured=measured, **fit_optics):
            return None
        return _lens(fit, distance, **fit_optics) if measured else ()

    lens = cached()
    if lens is None:
        with Image.open(folder/'front.png') as photo:
            face.fit_portrait(folder,photo.convert('RGB'),fit,distance,measured=measured,**fit_optics)
        lens = cached()
    if lens is None:
        raise face.InputError("얼굴 기준점 저장 결과와 촬영 거리를 확인해 주세요.")
    auto = job/'auto.json'
    automatic = (auto.is_file() and
                 json.loads(auto.read_text('utf8')).get('enabled') is True)
    subject = Portrait(folder,fit,opts.get('identity',0),opts.get('earDetail',False),
                       opts.get('profileSide','auto'), automatic=automatic,
                       photo_preset=opts.get('photoPreset',0), skin_gradient=opts.get('skinGradient',0))
    if measured:
        subject.camera_distance_mm, subject.initial_fov_deg = lens
    subject.texture_optics = texture_optics
    subject.remove_texture = opts.get('textureMode') == 'remove'
    subject.defer_ears = opts.get('deferEars') is True
    subject.head_pitch = opts.get('headPitch', 0)
    subject.head_offset = opts.get('headOffset', 0)
    return subject

def restrict_ear(slot,photo,points,weight,template,ears,*,tri=None,scale=None,raw_ear_points=None):
    """Suppress scalp vertices in lateral views whose 2D projection hits the photo's ear.

    Rasterizes the exact union of raw + photo-registered ear silhouettes so ZERO
    ghost-ear pixels leak onto the scalp behind the ear, while keeping the margin tight
    (2.0..6.5 mm) so crisp hair/skin from lateral & back photos wraps right up to the ear!
    """
    h, w = photo[0].shape[:2]
    for sign in (1,-1):
        side=template[:,0]*sign>0
        ear=ears & side
        xy=points[ear]
        lo,hi=xy.min(0),xy.max(0)
        extent=np.maximum(hi-lo,1.)
        center=(lo+hi)*.5
        if slot!=4 and (slot==2)!=(sign>0):
            weight[ear]=0
            continue
        if slot==4:
            # Back view: mask out protruding ear silhouette cleanly so view4 never ghosts
            # the back of the ear onto adjacent retroauricular scalp!
            ear_mask=np.zeros((h,w),np.uint8)
            px_per_mm=float(scale) if (scale is not None and scale>0.5) else float(extent[1]/56.0)
            hull=cv2.convexHull(np.rint(points[ear]).astype(np.int32))
            cv2.fillConvexPoly(ear_mask,hull,255)
            dist_px=cv2.distanceTransform((ear_mask==0).astype(np.uint8),cv2.DIST_L2,5)
            around=side&~ear
            d_mm=cv2.remap(dist_px,points[around].astype('f')[:,None,:],None,cv2.INTER_LINEAR).ravel()/max(px_per_mm,0.5)
            weight[around]*=ramp(d_mm,1.0,4.5)
            continue
        if raw_ear_points is None:
            gray=cv2.cvtColor(photo[0],cv2.COLOR_RGB2GRAY).astype('f')
            sigma=max(1.,extent[1]*.04)
            texture=np.abs(gray-cv2.GaussianBlur(gray,(0,0),sigma))
            yy,xx=np.nonzero((texture>4)&(photo[1]>0))
            offsets=(np.column_stack((xx,yy))-center)/extent
            importance=np.minimum(texture[yy,xx],30)*np.exp(-.5*((offsets/[.50,.32])**2).sum(1))
            if importance.sum()>1:
                shift=np.average(offsets,axis=0,weights=importance)
                points[ear]+=np.clip(shift,[-.42,-.16],[.42,.16])*extent
        # Rasterize the exact 2D union of the photo-registered ear AND raw projected ear
        # (slightly padded by 2 mm to also cover the cast shadow right behind the outer helix).
        ear_mask=np.zeros((h,w),np.uint8)
        px_per_mm=float(scale) if (scale is not None and scale>0.5) else float(extent[1]/56.0)
        sets=[points[ear]]
        if raw_ear_points is not None:
            sets.append(raw_ear_points[ear])
        for pts_e in sets:
            hull=cv2.convexHull(np.rint(pts_e).astype(np.int32))
            cv2.fillConvexPoly(ear_mask,hull,255)
        # Because Stage 2A already aligns the 3D ear to the exact photo ear position,
        # keep the masking rim razor-tight (0.5..3.2 mm) so crisp hair/skin wraps right
        # up to the ear border with ZERO wide blurry halo and ZERO ghost ear!
        pad_px=max(1,int(round(1.5*px_per_mm)))
        k=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*pad_px+1,2*pad_px+1))
        ear_mask=cv2.dilate(ear_mask,k)
        dist_px=cv2.distanceTransform((ear_mask==0).astype(np.uint8),cv2.DIST_L2,5)
        around=side&~ear
        d_mm=cv2.remap(dist_px,points[around].astype('f')[:,None,:],None,cv2.INTER_LINEAR).ravel()/max(px_per_mm,0.5)
        weight[around]*=ramp(d_mm,0.5,3.2)


def _camera_visibility(points, depth_mm, skin_faces, n_verts):
    """Ray-triangle self-occlusion visibility for a camera view (0=occluded, 1=visible)."""
    from body_portrait_surface import visibility
    active_ids, inv = np.unique(skin_faces, return_inverse=True)
    sub_faces = inv.reshape(-1, 3)
    vis_sub = visibility(points[active_ids].astype(float), depth_mm[active_ids].astype(float), sub_faces)
    out = np.ones(n_verts, dtype=float)
    out[active_ids] = vis_sub
    return out


def _harmonize_view_colors(images, uvs, weights, active, skin_exterior, ears):
    """Match exposure only where views blend, preserving single-view sRGB.

    A side photo often shows a brighter cheek than the grazing edge of the
    front photo. That seam is not a measurement of the ear's exposure.
    Estimate paired colour ratios on reliable overlaps and interpolate them
    over a coarse image grid, anchored to unity in single-camera regions.
    """
    adjusted = list(images)
    gains = {}
    valid, samples = [], []
    for image, uv in zip(images, uvs):
        h, w = image.shape[:2]
        valid.append((uv[:, 0] >= 0) & (uv[:, 0] < w - 1) &
                     (uv[:, 1] >= 0) & (uv[:, 1] < h - 1))
        samples.append(cv2.remap(image, uv.astype('f')[:, None, :], None,
                                 cv2.INTER_LINEAR)[:, 0].astype(float))

    for col, references in ((1, (0,)), (3, (0,)), (2, (1, 3))):
        if col >= len(images):
            continue
        image, uv = images[col], uvs[col]
        use = active & skin_exterior & valid[col] & (weights[:, col] > .01)
        gains[str(2 * col)] = [1., 1., 1.]
        if not use.any():
            continue
        delta = np.zeros_like(samples[col])
        for ref in references:
            if ref >= len(images):
                continue
            common = use & ~ears & valid[ref] & (weights[:, ref] > .01)
            # Ignore black, clipped and badly mismatched samples. A paired
            # median resists small pose errors around the eye and hairline.
            src, dst = samples[col], samples[ref]
            good = (common & (weights[:, col] > .15) & (weights[:, ref] > .15)
                    & (np.minimum(src, dst).min(1) > 12)
                    & (np.maximum(src, dst).max(1) < 250)
                    & (np.abs(src - dst).max(1) < 55))
            if good.sum() < 20:
                continue
            gain = np.clip(np.median(dst[good] / src[good], axis=0), .86, 1.16)
            delta[common] += (gain - 1.) * ramp(weights[common, ref], 0., .40)[:, None]
        if not delta.any():
            continue

        h, w = image.shape[:2]
        step = max(1., max(h, w) / 192.)
        gh, gw = int(np.ceil(h / step)), int(np.ceil(w / step))
        grid = np.zeros((gh, gw, 4), np.float32)
        ix, iy = (uv[use] * [gw / w, gh / h]).astype(int).T
        np.add.at(grid, (iy, ix), np.column_stack((delta[use], np.ones(len(ix)))))
        grid = cv2.GaussianBlur(grid, (0, 0), 2.)
        field = grid[:, :, :3] / (grid[:, :, 3:] + .02)
        # Protect the entire projected ear, including recesses between
        # vertices. These pixels also feed the high-resolution ear charts.
        pinna = use & ears
        if pinna.any():
            hull = cv2.convexHull(np.rint(uv[pinna] * [gw / w, gh / h]).astype(np.int32))
            mask = np.zeros((gh, gw), np.uint8)
            cv2.fillConvexPoly(mask, hull, 1)
            field *= ramp(cv2.distanceTransform(1 - mask, cv2.DIST_L2, 3), 1.5, 5.)[:, :, None]
        # Report the mean local gain over contributing samples, not a
        # global exposure correction. Preserve black and white endpoints.
        gains[str(2 * col)] = (1. + field[iy, ix].mean(0, dtype=float)).round(4).tolist()
        corrected = image.copy()
        for channel in range(3):
            scale = cv2.resize(field[:, :, channel], (w, h), interpolation=cv2.INTER_LINEAR)
            src = image[:, :, channel].astype(np.float32)
            change = np.minimum(src, 3. * (255. - src)) * scale
            corrected[:, :, channel] = np.rint(src + change).clip(0, 255).astype(np.uint8)
        adjusted[col] = corrected
    return adjusted, gains


class Portrait:
    def __init__(self,folder,fit,percent=0,detail=False,profile_side='auto', *, automatic=False, photo_preset=0, skin_gradient=0):
        if type(percent) is not int or not 0<=percent<=100 or type(detail) is not bool:
            raise face.InputError('얼굴 형상 반영률과 귀 설정을 확인해 주세요.')
        if profile_side not in ('auto','2','6'):
            raise face.InputError('얼굴 형상 기준 측면을 확인해 주세요.')
        if (type(photo_preset) is not int or not 0<=photo_preset<=7 or
                type(skin_gradient) is not int or not 0<=skin_gradient<=100 or (skin_gradient and not photo_preset)):
            raise face.InputError('프리셋 텍스처 설정을 확인해 주세요.')
        self.photo_preset=photo_preset
        self.skin_gradient=skin_gradient
        self.automatic=automatic
        self.folder=folder
        self.profile_side=profile_side
        self.percent=percent
        self.detail=detail
        self.ear_reports={}
        progress(39,"얼굴 정면 기준점과 사진 방향 정렬")
        with np.load(HEAD) as d:
            template=d['template_vertex_positions']
            tri=d['triangles']
            self.mirror=d['mirror_indices']
            if not np.array_equal(self.mirror[self.mirror],np.arange(len(template))):
                raise face.InputError('GNM 머리 좌우 대응표를 확인해 주세요.')
            groups=dict(zip(d['vertex_group_names'],d['vertex_groups']>.5))
        with np.load(fit/'geometry.npz') as d:
            vertices=d['vertices']
            self.pt=d['vertices2d'].astype('f')
            if percent:
                from t_face import indices
                self.observed=d['landmarks'].astype(float)
                ids=indices()
                if (ids.shape!=(729,) or not np.allclose(self.pt[ids],d['projected'],atol=.02)
                        or not np.allclose(d['world'][ids],d['worldLandmarks'],atol=1.e-6)):
                    raise face.InputError('정면 사진의 GNM 추적점 번호가 일치하지 않습니다.')
            if not np.array_equal(tri,d['faces']) or not np.isfinite(self.pt).all():
                raise face.InputError("얼굴 기준점과 모델이 일치하지 않습니다.")
        self.vertices=vertices
        self.active_vertices=vertices.copy()
        self.ear_delta=np.zeros_like(vertices,dtype=float)
        front=cv2.imdecode(np.fromfile(fit/'source.png',np.uint8),1)
        self.front=front
        x,y,z=template.T
        alpha=ramp(z,.039,.089)*ramp(y,.18,.211)*(1-ramp(y,.322,.370))*(1-ramp(abs(x),.054,.074))
        # Also retain real frontal photo texture on the visible front neck & collarbones!
        neck_front = (ramp(z, .005, .055) * (1 - ramp(y, .178, .208)) * ramp(y, .072, .112) *
                      (1 - ramp(abs(x), .058, .098)))
        alpha = np.maximum(alpha, neck_front)
        alpha[groups['hockey_mask']&(abs(x)<.052)&(y>.202)&(y<.333)]=1
        alpha[groups['ears']]=0
        border=np.median(np.vstack([front[0],front[:len(front)//2,0],front[:len(front)//2,-1]]),axis=0)
        fg=(np.max(abs(front.astype('f')-border),axis=2)>18).astype('uint8')
        d=cv2.distanceTransform(fg,cv2.DIST_L2,5)
        margin=cv2.remap(d,self.pt[:,None],None,cv2.INTER_LINEAR).ravel()
        alpha*=ramp(margin*627/len(front),2,14)
        shell=face_views.Silhouette(vertices.astype(float)*1000,tri[groups['skin'][tri].all(1)],groups['skin_exterior'])
        normals=body.normals(vertices,tri)
        self.surface=template,groups,tri,margin*627/len(front)
        self.ear_valid={}
        front_tex=body_views.pad_colors(front,cv2.erode(fg,np.ones((3,3),'uint8')))
        self.cameras=[(front_tex,self.pt,alpha)]
        self._aux_fits={}
        self.scores={}
        self.profiles={}
        self.side_points={}
        self.side_sigma={}
        self.detections={}
        self.slots=[0]
        for slot in (2,4,6):
            self.slots.append(slot)
            fit2,photo=face_views.capture(folder,slot,shell)
            if ((self.percent or detail) and slot in (2,6) and
                    profile_side in ('auto',str(slot))):
                from side_tracks import detect
                progress(40,"얼굴 형상 기준 측면과 GNM 729개 추적점 확인")
                self.profiles[slot]=photo
                self.side_points[slot],self.detections[str(slot)]=detect(slot,photo[0],self.side_sigma)
            _,weight=profile_tint(photo,fit2,shell,normals,template,groups['skin_exterior'])
            lift=shell.top-shell.xyz[:,1]
            u=fit2['centre']+fit2['scale']*(shell.xyz@fit2['axis']+fit2['tilt']*(lift-105.))
            v=fit2['y'][0]+fit2['scale']*(lift-shell.depth[0])
            points=np.column_stack((u,v))
            if detail and slot in (2,6):
                from body_ear_detail import refine
                raw_pts=points.copy()
                points,delta,report=refine(slot,photo,points,template,groups,tri,fit2['scale'])
                if not np.isfinite(points).all() or not np.isfinite(delta).all():
                    raise face.InputError('귀 보정 좌표를 확인해 주세요.')
                side=groups['ears']&((template[:,0]>0)==(slot==2))
                self.ear_delta[side]=delta[side]
                self.ear_reports[str(slot)]=report
                restrict_ear(slot,photo,points,weight,template,groups['ears'],tri=tri,scale=fit2['scale'],raw_ear_points=raw_pts)
            else:
                restrict_ear(slot,photo,points,weight,template,groups['ears'],tri=tri,scale=fit2['scale'])
            margin=cv2.remap(cv2.distanceTransform(photo[1],cv2.DIST_L2,5),
                            points.astype('f')[:,None,:],None,cv2.INTER_LINEAR).ravel()
            self.ear_valid[slot//2-1]=ramp(margin/fit2['scale'],.7,4.)
            padded=body_views.pad_colors(cv2.cvtColor(photo[0],cv2.COLOR_RGB2BGR),
                                         cv2.erode(photo[1],np.ones((3,3),'uint8')))
            self.cameras.append((padded,points,weight))
            self._aux_fits[slot]=(fit2,photo,shell.top,shell.depth[0])
            self.scores[str(slot)]=round(float(fit2['score']),3)
        self.mapping=head_to_body()
        if detail:
            from body_portrait_surface import profile_border
            self.ear_border=profile_border(self)

    def align_cameras(self, solved_vertices):
        """Project final protected vertices through the cameras that fit their shape."""
        template, groups, tri, _ = self.surface
        self.active_vertices = solved_vertices.astype(float)
        self.vertices = solved_vertices.astype(np.float32)
        shell = face_views.Silhouette(
            self.active_vertices * 1000.0,
            tri[groups['skin'][tri].all(1)],
            groups['skin_exterior'],
        )
        normals = body.normals(self.active_vertices, tri)
        from expression_fit import photo_vertices
        cameras = getattr(self, 'photo_cameras', {})
        if 0 in cameras:
            from face_detail import _front_mask
            self.pt = cameras[0].project(photo_vertices(self, shell.xyz, 0)).astype('f')
            self.cameras[0] = (self.cameras[0][0], self.pt, self.cameras[0][2])
            distance = cv2.distanceTransform(_front_mask(self.front), cv2.DIST_L2, 5)
            margin = cv2.remap(distance, self.pt[:, None], None, cv2.INTER_LINEAR).ravel()
            self.surface = template, groups, tri, margin * 627 / len(self.front)
        for slot in (2, 4, 6):
            if slot not in self._aux_fits:
                continue
            col = slot // 2
            padded, _, _ = self.cameras[col]
            fit2, photo = face_views.capture(self.folder, slot, shell)
            cam = cameras.get(slot)
            if cam is not None:
                points = cam.project(photo_vertices(self, shell.xyz, slot))
                projection_fit = dict(fit2, scale=cam.scale, camera=cam.R[2])
            else:
                lift = shell.top - shell.xyz[:, 1]
                u = fit2['centre'] + fit2['scale'] * (shell.xyz @ fit2['axis'] + fit2['tilt'] * (lift - 105.0))
                v = fit2['y'][0] + fit2['scale'] * (lift - shell.depth[0])
                points = np.column_stack((u, v))
                projection_fit = fit2
            _, weight = profile_tint(photo, projection_fit, shell, normals, template,
                                        groups['skin_exterior'], projection=points if cam is not None else None)
            # An ear already fitted in 3D must not receive a second 2D translation.
            raw_pts = points if cam is not None else None
            if self.detail and slot in (2, 6) and cam is None:
                from body_ear_detail import refine
                raw_pts = points.copy()
                points, _, _ = refine(slot, photo, points, template, groups, tri, fit2['scale'])
            restrict_ear(slot, photo, points, weight, template, groups['ears'], tri=tri,
                         scale=projection_fit['scale'], raw_ear_points=raw_pts)
            margin = cv2.remap(cv2.distanceTransform(photo[1], cv2.DIST_L2, 5),
                               points.astype('f')[:, None, :], None, cv2.INTER_LINEAR).ravel()
            if slot in (2, 6):
                self.ear_valid[col - 1] = ramp(margin / projection_fit['scale'], 0.7, 4.0)
            if slot == 4 and cam is not None:
                # The contour mask closes tiny gaps above the ears. Exclude
                # background-coloured pixels there before atlas filtering.
                rgb, foreground = photo
                bg = np.median(rgb[:max(1, len(rgb)//100)].reshape(-1, 3), axis=0)
                edge = cv2.distanceTransform(foreground, cv2.DIST_L2, 5)
                gap = (edge < 5.*cam.scale) & (np.max(abs(rgb.astype('f')-bg), axis=2) < 24.)
                clean = cv2.erode((foreground.astype(bool) & ~gap).astype('uint8'), np.ones((3, 3), 'uint8'))
                padded = body_views.pad_colors(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), clean)
                self.rear_margin = cv2.remap(cv2.distanceTransform(clean, cv2.DIST_L2, 5),
                                             points.astype('f')[:, None], None, cv2.INTER_LINEAR).ravel()/cam.scale
            self.cameras[col] = (padded, points, weight)
            self._aux_fits[slot] = (fit2, photo, shell.top, shell.depth[0])

    def shape(self,model,v):
        from body_portrait_surface import apply_shape
        # A body auto pass can export this same Portrait twice. Re-project
        # from the original fit and images, never the previous body bake.
        if not hasattr(self, '_capture'):
            self._capture = self.vertices, self.surface, tuple(self.cameras)
        self.vertices, self.surface, cameras = self._capture
        self.cameras = list(cameras)
        self.pt = self.cameras[0][1]
        self.active_vertices = self.vertices.copy()
        self.__dict__.pop('_photo_images', None)
        self.__dict__.pop('_texture_bake', None)
        return apply_shape(self,model,v)

    def ear_tiles(self,src,uv,faces,texture):
        from body_portrait_surface import bake_ears
        return bake_ears(getattr(self, '_texture_bake', self),src,uv,faces,texture)

    def _texture_portrait(self):
        from expression_fit import photo_vertices
        from face_detail import _front_mask

        projected = copy(self)
        projected.cameras = list(self.cameras)
        projected.photo_cameras = dict(getattr(self, 'photo_cameras', {}))
        template, groups, tri, _ = self.surface
        skin = groups['skin_exterior'] & ~groups['ears'] & (template[:, 1] > .18)
        xyz = self.active_vertices.astype(float) * 1000.
        for slot in self.slots:
            # Missing portrait views keep their fixed, zero-weight camera slots.
            img, aligned, confidence = self.cameras[slot // 2]
            camera = projected.photo_cameras.get(slot)
            sample_xyz = photo_vertices(self, xyz, slot)
            lens = _texture_camera(sample_xyz, aligned, skin, img.shape[1], self.texture_optics, camera)
            points = lens.project(sample_xyz).astype('f')
            if camera is not None:
                projected.photo_cameras[slot] = lens
            if slot == 0 or (slot == 4 and camera is not None):
                mask = _front_mask(self.front) if slot == 0 else self._aux_fits[slot][1][1]
                margin = cv2.remap(cv2.distanceTransform(mask, cv2.DIST_L2, 5),
                                   points[:, None, :], None, cv2.INTER_LINEAR).ravel()
                if slot == 0:
                    projected.pt = points
                    projected.surface = template, groups, tri, margin * 627 / len(self.front)
                else:
                    projected.rear_margin = margin / lens.scale
            projected.cameras[slot // 2] = (img, points, confidence)
        return projected

    def head_sources(self,ids,head):
        # Keep the facial cameras independent of body colour. Use per-camera 3D
        # self-occlusion visibility so neither the chin nor the ears project a
        # ghost copy onto the neck or retroauricular scalp behind them.
        template,groups,tri,front_margin=self.surface
        x,y,z=template.T
        active=np.zeros(len(x),bool)
        active[ids[head]]=True
        skin_faces = tri[groups['skin'][tri].all(1)]
        pos_mm = self.active_vertices.astype(float) * 1000.0
        n_verts = len(x)

        # Build lightweight skin adjacency matrix once for smooth visibility & seam blending.
        from scipy.sparse import coo_matrix, diags
        from scipy.sparse.linalg import spsolve
        surface = tri[active[tri].all(1)]
        a_e = surface.ravel(); b_e = surface[:, [1, 2, 0]].ravel()
        elen = np.linalg.norm(pos_mm[a_e] - pos_mm[b_e], axis=1)
        ew = 1.0 / np.clip(elen, 0.5, 8.0)
        graph = coo_matrix((ew, (a_e, b_e)), shape=(len(x), len(x))).tocsr()
        graph = graph + graph.T
        deg = np.maximum(np.asarray(graph.sum(1)).ravel(), 1e-9)

        def _smooth_scalar(arr, steps=5):
            out = arr.astype(float).copy()
            for _ in range(steps):
                out = 0.5 * out + 0.5 * ((graph @ out) / deg)
            return out

        # 1) 3D self-occlusion visibility scoped smoothly to concave occlusion zones:
        #    - Front view: under-chin / jaw / neck where chin occludes neck.
        #    - Side views: around the ear pinna & lateral jaw/neck, leaving convex rear cranium intact.
        photo_cameras = getattr(self, 'photo_cameras', {})
        front_depth = pos_mm @ photo_cameras[0].R[2] if 0 in photo_cameras else pos_mm[:, 2]
        front_vis_raw = _camera_visibility(self.cameras[0][1], front_depth, skin_faces, n_verts)
        self.front_visibility = front_vis_raw
        front_zone = 1.0 - ramp(y, 0.205, 0.240)
        front_vis = 1.0 - front_zone * (1.0 - _smooth_scalar(front_vis_raw, steps=5))

        ear = groups['ears']
        from scipy.spatial import cKDTree
        ear_dist = cKDTree(template[ear] * 1000.0).query(template * 1000.0)[0]
        side_zone = np.maximum(1.0 - ramp(ear_dist, 14.0, 26.0), 1.0 - ramp(y, 0.205, 0.235))
        side_vis = {}
        profile_visibility = {}
        for slot, depth_vec in ((2, pos_mm[:, 0]), (4, -pos_mm[:, 2]), (6, -pos_mm[:, 0])):
            col = slot // 2
            if slot in self.slots and (slot in (2, 6) or slot in photo_cameras):
                if slot in photo_cameras:
                    depth_vec = pos_mm @ photo_cameras[slot].R[2]
                raw_vis = _camera_visibility(self.cameras[col][1], depth_vec, skin_faces, n_verts)
                if slot == 4:
                    self.rear_visibility = raw_vis
                    side_vis[col] = raw_vis
                else:
                    profile_visibility[slot] = raw_vis
                    side_vis[col] = 1.0 - side_zone * (1.0 - _smooth_scalar(raw_vis, steps=2))
            else:
                side_vis[col] = np.ones(n_verts, dtype=float)

        nrm = body.normals(self.active_vertices.astype(float), tri)
        facing = nrm[:, 2]
        ny = nrm[:, 1]

        front=self.cameras[0][2].copy()
        core_strict=groups['nose_region']|groups['upper_lip']|groups['lower_lip']
        for key in ('left_orbital_region','right_orbital_region','left_brow_region','right_brow_region','middle_brow_region'):
            core_strict|=groups[key]
        # Only protect forward-facing chin vertices in core so downward-facing
        # submental vertices never sample the stretched chin-to-neck shadow edge.
        chin_front = groups['chin_region'] & (ny > 0.02) & (facing > 0.45)
        core = core_strict | chin_front
        front[core_strict]=1.
        chin_soft = ramp(ny, -0.08, 0.28) * ramp(facing, 0.28, 0.72)
        front[groups['chin_region']] = np.maximum(front[groups['chin_region']], chin_soft[groups['chin_region']])
        front=np.maximum(front,ramp(z,.062,.108)*ramp(y,.172,.195)*(1-ramp(y,.342,.396))*
                         (1-ramp(abs(x),.049,.080))*ramp(front_margin,1.5,9)*ramp(ny,-.05,.30))
        front=np.maximum(front,ramp(z,.045,.079)*ramp(y,.277,.301)*(1-ramp(y,.325,.36))*
                         (1-ramp(abs(x),.054,.071))*ramp(front_margin,3.,12.))
        if 0 in photo_cameras:
            # On the crown and temples the original camera sees real detail.
            # Avoid replacing it with interpolated skin from a distant seam.
            visible_head = (ramp(z, .0, .022) * ramp(y, .201, .234) * ramp(front_margin, 1.5, 8.)
                            * front_vis_raw * ramp(ear_dist, 4., 12.))
            front = np.maximum(front, visible_head)
        front[groups['ears']]=0.
        # Apply smoothed 3D front self-occlusion AND front-facing normal falloff outside
        # strict facial features so front.png NEVER bleeds sideways onto the lateral jawline
        # (eliminating the pale diagonal overlap seam on the side of the jaw!).
        front_face_ok = ramp(facing, 0.36, 0.74)
        if 0 in photo_cameras:
            front_face_ok = np.maximum(front_face_ok, ramp(facing, .17, .69) * ramp(y, .21, .235))
        front[~core_strict] *= front_vis[~core_strict] * front_face_ok[~core_strict]
        front[core_strict]=1.

        # Apply 3D self-occlusion to lateral and rear cameras so the ear pinna
        # never ghosts onto the retroauricular scalp or lateral neck behind it.
        aux_cols = []
        ear = groups['ears']
        for col in (1, 2, 3):
            w_col = self.cameras[col][2].copy()
            w_col[~ear] *= side_vis[col][~ear]
            aux_cols.append(w_col)
        aux = np.column_stack(aux_cols)

        if 4 in photo_cameras:
            # The rear photograph also sees the nape and the rims of the jaw.
            # Project it only on skin in front of the depth buffer at that pixel.
            rear_incidence = nrm @ photo_cameras[4].R[2]
            rear_conf = (self.rear_visibility * ramp(self.rear_margin, .5, 3.)
                         * ramp(rear_incidence, .045, .54) * ramp(y, .14, .18)
                         * ramp(z, .078, .046) * groups['skin_exterior'])
            # Let a lateral image dominate at grazing rear angles. Preserve
            # directly visible detail under the ears where V16 filled a seam.
            lateral = np.maximum(aux[:, 0], aux[:, 2])
            rear_conf *= 1. - .87*ramp(lateral, .40, .84)*ramp(rear_incidence, .76, .26)
            aux[:, 1] = np.maximum(aux[:, 1], rear_conf)
        aux[ear,1]=0.
        for col,sign in ((0,1),(2,-1)):
            use=ear&(sign*x>0)
            aux[use,col]=self.ear_valid[col][use]
            aux[ear&~use,col]=0.
        temple=ramp(y,.264,.286)*(1-ramp(y,.321,.341))*ramp(z,.029,.052)
        if not photo_cameras:
            aux[~ear]*=1-temple[~ear,None]
        aux=aux**2
        tot=aux.sum(1)
        aux/=np.maximum(tot[:,None],1e-10)
        reliability=ramp(np.sqrt(tot),.006,.073)
        if photo_cameras:
            # Compare the incidence angles of the usable sources on the
            # convex cheek and forehead. Keep the original GNM feature core.
            side_inc = np.maximum.reduce([np.maximum(0., nrm @ cam.R[2]) * (aux[:, sl // 2 - 1] > .01)
                                          for sl, cam in photo_cameras.items() if sl in (2, 6)] or [np.zeros_like(y)])
            facing_front = np.clip(nrm @ photo_cameras[0].R[2], 0., 1.)
            share = facing_front**3 / np.maximum(facing_front**3 + .068 * side_inc**3, 1.e-8)
            domain = (ramp(y, .199, .229) * ramp(z, .025, .065) * ramp(front_margin, 1., 7.)
                      * ramp(ear_dist, 2., 11.) * reliability * (~core))
            front += domain * (share * front_vis_raw - front)
            front[core] = 1.
        front=np.where((tot<1e-5)&(front>.15),1.,front)
        other=aux*((1-front)*reliability)[:,None]
        weights=np.column_stack((front,other))

        # Smoothly feather ONLY the genuinely downward-facing submental under-chin shelf
        # (ny < -0.30, |x| < 42 mm) while keeping crisp side-profile jawline & entire neck photo texture!
        submental_band = ramp(y, 0.160, 0.178) * (1.0 - ramp(y, 0.198, 0.220)) * (1.0 - ramp(np.abs(x), 0.036, 0.056))
        underside = submental_band * ramp(z, 0.025, 0.072) * (1.0 - ramp(ny, -0.45, -0.10))
        weights[:, 0] *= 1.0 - underside
        if self.percent or self.detail:
            jaw = submental_band * ramp(z, 0.030, 0.075) * (1.0 - ramp(ny, -0.68, -0.32))
            jaw = _smooth_scalar(jaw, steps=5)
            weights *= 1.0 - jaw[:, None]
        # Feather upper-forehead frontal grazing so buzz-cut/hairline side texture wraps smoothly over the crown.
        upper_graze = ramp(y, 0.315, 0.365) * (1.0 - ramp(facing, 0.30, 0.72))
        if 0 not in photo_cameras:
            weights[:, 0] *= 1.0 - upper_graze
        # Feather view-weight transitions softly ONLY in the central under-chin transition.
        lower_blend = submental_band * (~ear).astype(float) * (~core_strict).astype(float)
        if np.any(lower_blend > 0.01):
            for c_idx in range(weights.shape[1]):
                sm_col = _smooth_scalar(weights[:, c_idx], steps=5)
                weights[:, c_idx] = (1.0 - lower_blend) * weights[:, c_idx] + lower_blend * sm_col

        from profile_color import refine_sources, select_temples, soften_lobe_shadow
        # Choose the dominant temple view before measuring overlap exposure.
        temples = select_temples(self, weights, nrm, profile_visibility, core_strict)
        # Always start from the original photo pixels. A second bake or a
        # geometry re-fit must not apply another layer of exposure correction.
        if not hasattr(self, '_photo_images'):
            self._photo_images = tuple(c[0] for c in self.cameras)
        raw_imgs = self._photo_images
        raw_uvs = [c[1] for c in self.cameras]
        harm_imgs, gains = _harmonize_view_colors(
            raw_imgs, raw_uvs, weights, active, groups['skin_exterior'], ear
        )
        for j in range(1, len(self.cameras)):
            img, pts, confidence = harm_imgs[j], self.cameras[j][1], self.cameras[j][2]
            if self.detail and j in (1, 3) and 2*j in photo_cameras:
                pinna = ear & ((x > 0) == (j == 1))
                img = soften_lobe_shadow(img, pts[pinna], photo_cameras[2*j].scale)
            self.cameras[j] = (img, pts, confidence)
        if self.detail:
            # Recompute ear seam border colors on the harmonized & realigned
            # lateral cameras so ear tiles and surrounding scalp match seamlessly.
            from body_portrait_surface import profile_border
            self.ear_border = profile_border(self)

        profile_detail = refine_sources(self, weights, nrm, profile_visibility, temples)
        visible=weights.sum(1)
        good=active&(visible>.60)
        colors=np.zeros((len(x),3),np.float64)
        for j,(img,uv,_) in enumerate(self.cameras):
            px=cv2.remap(img,uv.astype('f')[:,None,:],None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)[:,0]
            colors+=weights[:,j,None]*px
        colors/=np.maximum(visible[:,None],1e-10)

        # Edge-length-weighted harmonic extension across occluded neck & ear seams.
        if self.detail:
            seam,border=self.ear_border
            weights[seam]=0.
            if profile_detail:
                for col, sign in ((1, 1), (3, -1)):
                    use = seam & (sign*x > 0)
                    weights[use, col] = self.lobe_source[use]
            colors[seam]=border[seam]
            good[seam]=active[seam]
            ring=(graph@seam.astype(float)>0)&active&~seam&~ear
            if not photo_cameras:
                good[ring]=False
                weights[ring]=0.
        low=np.flatnonzero(active&~good)
        if len(low):
            if not good.any():raise ValueError('유효한 얼굴 표면 색상이 없습니다.')
            prior=np.median(colors[good],axis=0)
            L=diags(np.asarray(graph.sum(1)).ravel()+1.e-6)-graph
            colors[low]=spsolve(L[low][:,low],graph[low][:,good]@colors[good]+1.e-6*prior)
        neck=1-ramp(y,.136,.175)
        weights*=1-neck[:,None]
        fill=np.clip(1-neck-weights.sum(1),0,1)
        if not np.isfinite(colors[active]).all() or np.any(weights.sum(0)[np.asarray(self.slots)//2]<1):
            raise ValueError("방향별 얼굴 텍스처 영역을 찾지 못했습니다.")
        base_color = colors*fill[:, None]
        from profile_light import match_profiles
        lighting = match_profiles(self, weights, base_color, active, nrm, profile_visibility, ear_dist)
        if not np.isfinite(base_color[active]).all():
            raise ValueError("얼굴 안쪽 텍스처 색상을 확인해 주세요.")
        self.coverage=dict(
            bodyAboveNeckMax=float(neck[active&(y>=.175)].max()),
            frontCoreMin=float(weights[core&active,0].min()),
            interpolatedVertices=int(np.count_nonzero(active&(fill>.01))),
            occludedFrontVertices=int(np.count_nonzero(active&~core&(front_vis<.5))),
            occludedSideVertices=int(np.count_nonzero(active&~ear&((side_vis[1]<.5)|(side_vis[3]<.5)))),
            profileLighting=lighting, profileDetail=profile_detail, viewColorGains=gains, colorCorrection="local-overlap-bgr",
            weightError=float(np.max(abs(neck+fill+weights.sum(1)-1))),
        )
        if hasattr(self, 'skull'):
            fixed = active & (self.skull == 0.)
            direct = weights.sum(1)
            self.coverage['fixedNeckTexture'] = dict(
                fixedSkin=int(fixed.sum()), photoSamples=int((fixed & (direct > .01)).sum()),
                blended=int((fixed & (neck > .01) & (neck < .99)).sum()),
                bodyOnly=int((fixed & (neck >= .99)).sum()),
                perCamera=(weights[fixed] > .01).sum(0).tolist())
        return weights, neck, base_color


    def crown(self,weights,index=None):
        if self.photo_preset & 4:
            from photo_skin import CrownProjection
            template,groups,_,_=self.surface
            return CrownProjection(template,groups,weights.sum(1),index,self.skin_gradient)

    def apply(self,model,src,uv,faces,texture):
        self.__dict__.pop('_texture_bake', None)
        if getattr(self, 'texture_optics', None) is None:
            return self._apply_atlas(model,src,uv,faces,texture,self.pt)
        projected = self._texture_portrait()
        result = projected._apply_atlas(model,src,uv,faces,texture,self.pt)
        self._texture_bake = projected
        self.profile_luma = projected.profile_luma
        distance, fov = self.texture_optics
        result[2]['textureProjection'] = dict(distanceCm=distance / 10., horizontalFovDeg=fov)
        return result

    def _apply_atlas(self,model,src,uv,faces,texture,tile_points):
        progress(86,"전신 비율을 유지하며 얼굴 4방향 텍스처 합성")
        reverse=np.full(len(model.template),-1,int)
        reverse[self.mapping]=np.arange(len(self.mapping))
        ids=reverse[src]
        xy=uv*[2048,2304]
        tile=xy[:,1]>=2048
        head=(xy[:,0]<1024)&(xy[:,1]<1024)
        if np.any(ids[head|tile]<0) or np.any(head[faces].any(1)^head[faces].all(1)):
            raise ValueError("전신 머리 영역의 UV 구조가 변경되었습니다.")
        tris=faces[head[faces].all(1)]
        if not np.array_equal(src[faces],model.tri):
            raise ValueError("전신 정점 순서를 확인해 주세요.")
        weights,neck,fill=self.head_sources(ids,head)
        if getattr(self,'pending_ears',None):
            from ear_projection import underlay
            underlay(self,weights,neck,fill)
        attrs=[np.column_stack([xy-.5,neck[ids]]).astype('f')]
        images=[texture]
        for col, ((image,pt,_),weight) in enumerate(zip(self.cameras,weights.T)):
            if col == 2 and getattr(self, 'attached_neck', None) is not None:
                from neck_width import nape_samples
                pt = nape_samples(self, pt, weight)
            images.append(image)
            attrs.append(np.column_stack((pt[ids],weight[ids])).astype('f'))
        from profile_color import append_crown_detail
        append_crown_detail(self, ids, attrs, images)
        if getattr(self,'pending_ears',None):
            for a in attrs[1+len(self.cameras):]:
                a[:,2]*=1-self.ear_mask[ids]
        from front_color import bake_front
        from nostril_texture import bake_nose
        chart = (xy[tris]*2-.5).astype('f')
        crown = self.crown(weights, ids)
        face_atlas = body_views.bake(chart, tris, attrs, images, fill[ids].astype("f"),
                                     underlay=crown, measure=crown.adapt if crown and crown.gradient else None)
        bake_front(self, face_atlas, chart, ids[tris])
        bake_nose(self, face_atlas, chart, ids[tris])
        xy[head]=xy[head]*2+[2048,0]
        pts=tile_points[ids[tile]]
        lo=np.maximum(np.floor(pts.min(0)).astype(int)-10,0)
        hi=np.minimum(np.ceil(pts.max(0)).astype(int)+11,self.front.shape[1::-1])
        if (hi<=lo).any() or (pts<lo).any() or (pts>=hi).any():
            raise ValueError("정면에서 눈과 입이 모두 보이도록 촬영해 주세요.")
        patch=self.front[lo[1]:hi[1],lo[0]:hi[0]]
        atlas=np.zeros((max(2304,2048+len(patch)),4096,3),np.uint8)
        atlas[:2304,:2048]=texture
        atlas[:2048,2048:]=face_atlas
        atlas[2048:2048+len(patch),2048:2048+patch.shape[1]]=patch
        xy[tile]=pts-lo+[2048.5,2048.5]
        return xy/atlas.shape[1::-1],atlas,dict(slots=[0,2,4,6],scores=self.scores,coverage=self.coverage,
            weightSum=weights.sum(0).round(2).tolist(),crownVertices=crown.count if crown else 0,
            crownTransfer=crown.report if crown and crown.gradient else None,headSize=2048,atlas=list(atlas.shape[1::-1]))


def profile_tint(photo,fit,shell,normals,template,skin,*,projection=None):
    from face_views import ramp
    image,mask = photo
    calibrated_profile = projection is not None and abs(fit["camera"][0]) > .85
    if projection is None:
        lift = shell.top-shell.xyz[:,1]
        u = fit["centre"]+fit["scale"]*(shell.xyz@fit["axis"]+fit["tilt"]*(lift-105.))
        v = fit["y"][0]+fit["scale"]*(lift-shell.depth[0])
        projection = np.column_stack((u, v))
    mapping = projection.astype(np.float32)[:, None, :]
    def sample(a):
        return cv2.remap(a,mapping,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)[:,0]
    depth = sample(cv2.distanceTransform(mask,cv2.DIST_L2,3))/fit["scale"]
    tx,ty,tz = template.T
    facing = normals@fit["camera"]
    # Keep rear camera strictly on rear-facing occiput/nape (facing >= 0.28) so its
    # protruding left/right ears NEVER wrap forward onto the retroauricular scalp!
    is_back_cam = fit["camera"][2] < -0.5
    f_lo, f_hi = (0.28, 0.85) if is_back_cam else (0.20, 0.82)
    alpha = ramp(f_lo, f_hi, facing) * ramp(1.2, 6.5, depth) * ramp(.072, .112, ty)
    front_cut = np.where(ty > .205, ramp(.045, .107, tz), ramp(.068, .115, tz))
    if calibrated_profile:
        # Preserve the upper temple and lateral cheek when a calibrated
        # profile is available. Eyelids and lips remain frontal anchors.
        front_cut = ramp(.090, .124, tz)
    alpha *= 1 - front_cut
    alpha *= skin
    color = sample(image).astype(float)
    # Strongly shadowed brow pixels drift sideways when an auxiliary camera
    # does not exactly match the frontal expression. Reject using relative
    # luminance so that darker skin is handled consistently.
    temple = ramp(.27,.298,ty)*ramp(.369,.344,ty)*ramp(.018,.06,tz)
    luminance = color @ np.array([.213,.715,.072])
    reference = (alpha>.16)&(ty>.25)&(ty<.37)
    if np.count_nonzero(reference)>25:
        mid = max(1.,np.median(luminance[reference]))
        alpha *= 1.-temple*(1.-ramp(.57,.91,luminance/mid))
        alpha *= 1.-ramp(.251,.208,ty)*(1.-ramp(.39,.78,luminance/mid))
    return color,alpha
