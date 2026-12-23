# TENSORA Studio Look for Blender

표준 텍스처 GLB 또는 리깅 GLB를 조형실과 비슷한 조명으로 확인하는 선택형 스크립트입니다. Blender 5.2.6의 Cycles CPU에서 확인했습니다. 별도 설치, 인터넷 연결, 외부 패키지가 필요하지 않습니다.

1. Blender에서 **File → Import → glTF 2.0**으로 표준 GLB를 불러오세요.
2. **Object Mode**에서 모델 메시를 선택하세요. 얼굴 모델은 눈, 입, 각막까지 함께 선택하세요. 선택한 Armature 또는 Empty 아래의 메시도 대상입니다.
3. **Scripting → Text Editor → Open**에서 [tensora_look.py](tensora_look.py)를 열고 **Run Script**를 누르세요. **Apply / update**를 선택하고 **OK**를 누르세요. 그림자 완화는 조형실 기본값이 0입니다. 사진에 그림자가 강하면 0.53부터 비교해 보세요. 1에서는 각막을 제외하고 원본 색만 표시합니다.
4. **Rendered** 보기에서 확인하세요. 같은 세션에서 **F3 → TENSORA Studio Look**으로 값을 바꾸거나 **Restore**로 원래 재질을 복원할 수 있습니다. Blender를 다시 열었다면 스크립트를 한 번 더 실행하세요.

조형실과 비교할 때는 같은 포즈와 구도에서 **Orthographic**, 색상 관리 **Standard**, Look **None**, Exposure **0**, Gamma **1**을 권장합니다. 원본 해상도를 유지하려면 텍스처 크기 제한도 확인하세요. 스크립트는 카메라, 장면 조명, 색상 관리, 이미지와 원본 파일을 변경하거나 자동 저장하지 않습니다.

기본 셰이더에 연결된 sRGB 사진을 Blender가 선형 색상으로 변환한 뒤 조명과 반사를 계산합니다. 조형실 조명은 카메라를 따라 움직이며, 피부에는 Blender의 근거리 주변광 차폐를 사용합니다. 조형실의 방향별 차폐, 각막 합성, 렌더러의 필터 차이로 세부 그림자와 반사에 차이가 남습니다. 실제 조명과 상호작용하는 PBR 재질이나 GLB 재출력이 필요할 때는 **Restore**를 먼저 실행하세요.

## Blender Python

Only use the standard TENSORA textured or rigged GLB. Select the imported meshes or their rig in Object Mode. Open the script in Blender's Text Editor, run it, and confirm **Apply / update**. Use **F3 → TENSORA Studio Look → Restore** to return to the original materials. Compare in Cycles Rendered view with an orthographic camera, Standard view transform, None look, exposure 0 and gamma 1. The script never saves or changes scene settings. Re-run it after restarting Blender to register the command again.

Importing the module does not modify the scene. The functions below return the number of affected material slots. Apply creates object-level material overrides, preserving the original material references and mesh data. Reapplying rebuilds overrides from the originals. Restore before editing the generated materials, relighting with scene lamps or exporting a PBR model.

```python
import bpy
from tensora_look import apply_look, restore_look  # folder on Blender's Python path

objects = list(bpy.context.selected_objects)
apply_look(objects, relief=0.0)  # 0 = full lighting, 1 = base color under clear cornea
# When finished
restore_look(objects)
```
