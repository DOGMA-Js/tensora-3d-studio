"""Local-only derived GLB. The caller has already checked the Studio cookie and key."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import shutil

_lock=Lock()
def export_copy(handler,pipe,key,n):
    h=handler.headers
    if ('X-GNM-Client' in h or h.get_all('Origin')!=[handler.server.origin]
            or len(h.get_all('X-Studio-Key',[]))!=1 or h.get_all('X-Studio-Bust-Topology')!=['1']):
        return handler.error(403)
    if n:return handler.error(400)
    if not _lock.acquire(blocking=False):return handler.error(409,'보강 사본 생성 중입니다.')
    try:
        from .bust_export import build
        with TemporaryDirectory(prefix='tensora-topology-') as temp:
            folder=Path(temp)
            with pipe.LOCK:
                rec=pipe.records.get(key,{})
                if rec.get('id')!=key or rec.get('status')!='done' or not rec.get('combined') or not rec.get('auto'):
                    return handler.error(404)
                if rec.get('editInfo') or rec.get('bustSix') or rec.get('photoCurves') or rec.get('localChest'):
                    return handler.error(422,'기존 가슴 보정과 조형을 적용하기 전의 작업을 선택하세요.')
                for name in ('model.glb','body-views.json','front.png','view1.png','view2.png','view6.png','view7.png'):
                    src=pipe.JOBS/key/name
                    if not pipe._local(src):return handler.error(422,'카메라 정보와 원본 사진 5장이 필요합니다.')
                    shutil.copyfile(src,folder/name)
            dest=folder/'enhanced.glb'
            try:build(folder,dest)
            except (ValueError,KeyError,IndexError,ArithmeticError):
                return handler.error(422,'가슴 윤곽 또는 토폴로지 검사 실패로 사본을 만들지 않았습니다.')
            with pipe.LOCK:
                if pipe.records.get(key) is not rec or rec.get('status')!='done':return handler.error(409)
            return handler.file(dest)
    finally:
        _lock.release()
