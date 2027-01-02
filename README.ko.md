# TENSORA 3D Studio 1.2.0 by CHIEFLEE

**[릴리즈 로그](https://dogma-js-tensora-3d-studio.static.hf.space/release-log/index.html?lang=ko)** · **[Windows용 1.2.0 다운로드](https://github.com/DOGMA-Js/tensora-3d-studio/releases/download/v1.2.0/TENSORA-3D-Studio-1.2.0.zip)** · [소스 ZIP](https://github.com/DOGMA-Js/tensora-3d-studio/archive/refs/heads/main.zip) · [사용설명서](#사용설명서) · [Windows 설치](#설치) · [English](README.md)

[Google GNM](https://github.com/google/GNM)을 활용해 사진으로 고해상도 3D 메시를 만들고 리깅과 표정을 조정하는 로컬 도구입니다. CHIEFLEE가 독립적으로 개발했으며 Google의 공식 제품이 아닙니다.

시연에 등장하는 인물은 AI로 만든 가상의 성인입니다. [연습용 예제 사진 12장](docs/media/example-c/photos.zip)

## 표정과 시선

[![남성 A · 여성 B · 여성 A](docs/media/v120/expressions.webp)](docs/media/v120/expressions.webp)

남성 A · 여성 B · 여성 A　[표정 영상 보기 · 15초 · 1080p · 60fps](docs/media/v120/expressions.mp4)

발화 표정은 55프레임의 추적 데이터를 다듬어 적용했습니다. Tears of Steel (2012) · (CC) Blender Foundation · [mango.blender.org](https://mango.blender.org/sharing/) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)

### 기본 표정 10종

[![얼굴 전용 모델의 기본 표정 10종](docs/media/v120/expression-presets.webp)](docs/media/v120/expression-presets.webp)

## 걷기

| 기본 걷기 · 0.75배속 | 9cm 하이힐 · 큰 보폭 · 0.75배속 |
|:---:|:---:|
| [![기본 걷기 · 0.75배속](docs/media/v120/walk-075.webp)](docs/media/v120/walk-075.webp) | [![9cm 하이힐 · 큰 보폭 · 0.75배속](docs/media/v120/heels-075.webp)](docs/media/v120/heels-075.webp) |

## 팔을 올릴 때의 어깨 변형

같은 동작에서 GNM 기본 리그와 체형 맞춤 리그의 어깨와 겨드랑이 윤곽을 비교해 보세요.

[![팔 올리기 · GNM 기본 리그와 체형 맞춤 리그](docs/media/v120/shoulder-comparison.webp)](docs/media/v120/shoulder-comparison.webp)

## 사진과 복원 결과

각 모델의 회전 영상 아래에서 입력 사진과 정면·사선 결과를 비교하세요. 헤어는 복원 후 적용했고 여성 B에는 체형 조형도 적용했습니다.

| 남성 A · 페더 픽시 | 여성 B · 실버 하이 포니 | 여성 A · 블론드 하이 포니 |
|:---:|:---:|:---:|
| [![남성 A · 페더 픽시](docs/media/v120/male-360.webp)](docs/media/v120/male-360.webp) | [![여성 B · 실버 하이 포니](docs/media/v120/woman-b-360.webp)](docs/media/v120/woman-b-360.webp) | [![여성 A · 블론드 하이 포니](docs/media/v120/woman-a-360.webp)](docs/media/v120/woman-a-360.webp) |

| 남성 A · 전신 | 남성 A · 얼굴 |
|:---:|:---:|
| [![남성 A · 전신](docs/media/v120/male-body.webp)](docs/media/v120/male-body.webp) | [![남성 A · 얼굴](docs/media/v120/male-head.webp)](docs/media/v120/male-head.webp) |

| 여성 B · 전신 | 여성 B · 얼굴 |
|:---:|:---:|
| [![여성 B · 전신](docs/media/v120/woman-b-body.webp)](docs/media/v120/woman-b-body.webp) | [![여성 B · 얼굴](docs/media/v120/woman-b-head.webp)](docs/media/v120/woman-b-head.webp) |

| 여성 A · 전신 | 여성 A · 얼굴 |
|:---:|:---:|
| [![여성 A · 전신](docs/media/v120/woman-a-body.webp)](docs/media/v120/woman-a-body.webp) | [![여성 A · 얼굴](docs/media/v120/woman-a-head.webp)](docs/media/v120/woman-a-head.webp) |

## 작업실

| 밝은 테마 | 어두운 테마 |
|:---:|:---:|
| [![밝은 테마](docs/media/v120/studio-light.webp)](docs/media/v120/studio-light.webp) | [![어두운 테마](docs/media/v120/studio-dark.webp)](docs/media/v120/studio-dark.webp) |

## 전신과 두상 복원

여성 A의 같은 사진으로 1.0.1과 1.2.0을 비교했습니다. 귀 앞과 관자놀이, 뒷목의 피부 결을 살펴보세요.

얼굴 복원과 카메라 보정에 기술과 아이디어를 기여해 주신 [JS190-prog](https://github.com/JS190-prog)님께 감사드립니다.

| 전신 복원 · 원본, 1.0.1, 1.2.0 | 두상 복원 · 원본, 1.0.1, 1.2.0 |
|:---:|:---:|
| [![전신 복원 · 원본, 1.0.1, 1.2.0](docs/media/v120/reconstruction-body.webp)](docs/media/v120/reconstruction-body.webp) | [![두상 복원 · 원본, 1.0.1, 1.2.0](docs/media/v120/reconstruction-face.webp)](docs/media/v120/reconstruction-face.webp) |

[![전신 모델의 관자놀이와 뒷목 확대](docs/media/v120/reconstruction-body-detail.webp)](docs/media/v120/reconstruction-body-detail.webp)

## 체형 조형 전후

| 정면 · 조형 전과 후 | 사선 · 조형 전과 후 |
|:---:|:---:|
| [![정면 · 조형 전과 후](docs/media/v120/sculpt-neutral-front.webp)](docs/media/v120/sculpt-neutral-front.webp) | [![사선 · 조형 전과 후](docs/media/v120/sculpt-neutral-three.webp)](docs/media/v120/sculpt-neutral-three.webp) |

## 헤어 스타일과 물리

| 스타일 선택과 색상 조절 | 움직임에 반응하는 세 갈래 땋기 |
|:---:|:---:|
| [![스타일 선택과 색상 조절](docs/media/v120/braid.webp)](docs/media/v120/braid.webp) | [![움직임에 반응하는 세 갈래 땋기](docs/media/v120/hair-motion.webp)](docs/media/v120/hair-motion.webp) |

전력질주 모션도 추가했습니다. 앞으로 더 다양한 모션을 제공할 예정입니다. [시연 자료 출처](docs/dependencies.md#demo-media-inputs-and-exports)

## 설치

Studio를 처음 실행하면 **여성 예시 C**의 사진 12장이 채워집니다. **메시 생성**을 눌러 바로 체험하거나 **예시 비우기**로 내 사진을 준비하세요.

### Windows에서 바로 실행하기

**필수 조건**은 Windows x64, 자동 설치에 쓰는 Windows 기본 제공 PowerShell 5.1, 최초 설치 시 인터넷 연결, WebGL 2 지원 브라우저입니다. Python과 Git은 미리 설치하지 않으셔도 됩니다.

1. **ZIP 전체**를 본인만 쓰고 파일을 저장할 수 있는 폴더에 풀어 주세요. `C:\TS`처럼 짧은 영문 경로를 권장합니다.
2. **`Start-TENSORA-3D-Studio.cmd`**를 더블클릭하세요. [구성 요소별 고지](NOTICE)를 확인한 뒤 설치 안내가 나오면 **Y**를 한 번 누르세요.
3. 설치 5단계가 끝날 때까지 창을 열어 두세요. **[2/5]**에서 패키지 설치에 몇 분이 걸릴 수 있습니다. 창에 경과 시간과 새로 기록된 패키지 수가 표시됩니다. 이후 모델 파일 8개를 확인합니다. **Studio is ready**와 함께 주소가 나오면 Studio를 사용할 수 있습니다. Windows의 기본 설치 경로에 어사이드, Microsoft Edge 또는 Google Chrome이 있으면 탭과 주소창이 없는 전용 창이 열립니다. 지원하는 브라우저를 찾지 못하면 기본 브라우저를 사용합니다. 창이 열리지 않으면 WebGL 2 기본 브라우저를 확인하고 시작 파일을 다시 실행하세요. 다음에도 같은 파일을 더블클릭하시면 됩니다.
4. 첫 화면에서 **Studio 시작**(영어로는 **Open Studio**)을 누르면 같은 창에서 작업실이 열립니다.

실행기는 이미 설치된 64비트 CPython 3.12를 우선 사용합니다. 없으면 python.org에서 공식 Python 3.12.10 Windows x64 ZIP을 내려받아 압축 파일의 SHA-256과 실행 파일의 디지털 서명을 확인한 뒤 설치 위치의 `runtime` 폴더에 설치합니다. 관리자 권한이나 시스템 `PATH` 변경 없이 `.venv`를 만들고 패키지와 지정된 버전의 Google GNM 소스, 모델 파일 8개(약 3.6 GB)를 받습니다. GNM 소스 압축 파일도 SHA-256으로 검증합니다.

**설치가 중단됐다면** 같은 실행기를 다시 열고 **Y**를 누르세요. 설치 경로가 길거나 한글이 포함돼 있거나 기존 Python 환경을 시작할 수 없으면 실행기가 `%LOCALAPPDATA%\TS3D` 아래의 짧은 폴더를 사용합니다. 기존 환경과 사진, 작업 기록은 지우지 않습니다. 설치 창에 표시된 드라이브의 여유 공간을 확인하세요. [경로 오류 해결](docs/requirements.ko.md#설치와-실행-조건)

**권장 환경**은 AVX2를 지원하는 x64 CPU의 논리 프로세서 6개 이상, RAM 16 GiB, 설치 전 여유 공간 20 GiB입니다. 3D 편집기를 함께 실행한다면 RAM 32 GiB를 권장합니다. 전신 12장 시험에서 생성 프로세스는 최대 약 9.4 GiB를 사용했습니다. 생성은 CPU에서 처리하며 전용 GPU와 CUDA는 필요하지 않습니다. [실측 범위와 저장 공간 안내](docs/requirements.ko.md)를 참고하세요.

<details>
<summary>수동 설치와 실행 환경 설정</summary>

아래 명령을 사용하려면 64비트 CPython 3.12와 `py` 실행기를 별도로 설치하세요. `studio.py`가 있는 폴더에서 PowerShell을 열고 순서대로 실행하세요. 관리자 권한은 필요하지 않습니다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -I -B tools\install-packages.py
.\.venv\Scripts\python.exe setup_models.py
.\.venv\Scripts\python.exe setup_models.py --verify-only
.\Start-TENSORA-3D-Studio.cmd
```

모델 가중치는 공개 소스에 포함하지 않습니다. 설치 도구가 파일 해시와 머리·전신 정점 대응을 검사합니다. `--verify-only`는 다운로드 없이 설치된 모델을 확인합니다.

- **실행 주소**는 기본적으로 [127.0.0.1:18462/welcome/](http://127.0.0.1:18462/welcome/)이며 별도 검수용 설정은 포트 `18468`을 사용합니다. 기존 바로 가기용 `Start-GNM-Studio.cmd`는 `Start-TENSORA-3D-Studio.cmd`를 호출하기만 합니다. 콘솔에 직접 띄우려면 가상환경에서 `python studio.py --port 18462`를 실행하세요.
- **기존 모델을 쓰려면** 설치와 실행 전에 `GNM_HOME`을 `models`의 상위 폴더로 지정하세요. 기본값은 Studio 폴더입니다. 외부 가상환경을 쓰려면 `GNM_PYTHON`에 해당 환경의 Python 실행 파일 전체 경로를 지정하고 실행기를 여세요.
- **한국어로 바꾸려면** 처음에는 영어로 열립니다. **Settings → Language**에서 맨 위의 한국어를 선택하세요. 영어, 일본어, 중국어 간체도 지원합니다. 언어와 테마는 브라우저에 저장됩니다.

- **로컬 연결 보안** — 시작 파일은 현재 OS 사용자만 읽을 수 있는 보호된 자격으로 2분 유효한 일회용 연결을 엽니다. 주소나 쿠키만으로 요청 키가 다시 발급되지 않습니다. 요청 키는 해당 탭의 세션 저장소에만 유지되어 일반적인 같은 탭 새로고침에 사용할 수 있습니다. 인증이 만료되면 미저장 변경을 보존한 채 시작 파일로 새 창을 여세요. 창을 닫거나 절전 상태에서도 서비스는 유지되며 설정의 **실행기 종료**로 안전하게 종료하세요. 포그라운드 실행 시 다른 콘솔에서 `python studio.py --port 18462 --open`으로 새 창을 여세요. 같은 OS 사용자 권한의 다른 프로그램이나 관리자까지 격리하는 방식은 아니므로 설치 폴더를 개인 전용으로 보관하세요.
- **의존성 잠금** — Windows x64 CPython 3.12에서는 자동·수동 설치 모두 `constraints-win-cp312.txt`를 사용합니다. `ai-edge-litert`가 요구하는 `backports-strenum`은 Python 3.12를 지원하는 1.2.8로 고정했습니다. `python -I -B tools/check-windows-lock.py`로 154개 휠의 메타데이터와 기록된 해시를 오프라인에서 대조할 수 있습니다. 설치기가 휠 해시를 강제하지는 않습니다. Node 빌드는 `npm ci`를 사용합니다.

</details>

## 사용설명서

1. **얼굴**에서는 정면 한 장으로 시작해 좌측·후면·우측을 추가할 수 있습니다. **전신+얼굴**에서는 전신 T자 8장과 같은 인물의 얼굴 4장을 사용합니다. [사진 가이드](docs/photo-guide.ko.md)에 파일명과 각도, 프롬프트를 정리했습니다. 사진 12장이 든 ZIP은 압축을 풀지 않고 **ZIP 불러오기**로 열거나 스튜디오에 끌어 놓으세요.
2. 화면을 기준으로 02는 코가 왼쪽, 06은 오른쪽을 향해야 합니다. 전신 정면과 얼굴 근접 사진의 인상과 비율이 일치하는지 확인하세요.
3. 생성 후 텍스처·클레이·와이어프레임으로 돌려 보고 자동 보정 결과를 확인하세요. 필요하면 측면 기준과 형상 반영률을 바꿔 새로 만드세요. 100%는 추정한 형상을 최대한 반영하는 설정이며 사진과 완전히 일치한다는 뜻은 아닙니다.
4. 형상은 **OBJ**, 텍스처가 포함된 모델은 **GLB**, 관절과 표정까지 담으려면 **리깅 GLB**로 저장하세요. 전신 예시에서 관절 88개와 모프 타깃 735개를 확인했습니다.

<details>
<summary>내보내기와 결과물 전달</summary>

**리깅 모델 납품** · 리깅 GLB를 새로 저장하면 `exports/`에 확장자만 다른 ZIP도 생깁니다. 고객에게는 이 ZIP을 전달하세요. 동일한 GLB와 `NOTICE.txt`, Apache 2.0 라이선스 전문, Salvador Medina의 메시 자료에 대한 MIT 고지가 들어 있습니다. 전달 전에 모델에 포함된 텍스처를 살펴보고 사진과 초상을 공유할 권한이 있는지 확인하세요. [결과물 이용 조건](OUTPUT-LICENSE.md)을 참고하세요.

전신은 GNM의 기본 인체 형상을 바탕으로 실루엣을 맞추고 텍스처를 입힙니다. 가려진 부분은 추정합니다. 원근 차이, 촬영 각도, 헐렁한 옷, 그림자 때문에 이음새나 왜곡이 생길 수 있습니다. 결과의 치수는 추정값입니다.

</details>

<details>
<summary>생성과 조형 도구</summary>

**메시 생성**에서 귀 윤곽 추정, 뾰족귀 자동 복원과 겨드랑이 음영 분리를 설정합니다. 사진 맞춤은 **설정 → 실험실 → 조형**에서 켭니다. 모델 화면 왼쪽 위의 **텍스처 조명 비교**는 저장한 파일을 바꾸지 않습니다.

**조형**에서는 Shape Atlas, 부분 텍스처 보정, 인체 디라이팅과 좌우 대칭 가이드를 사용할 수 있습니다. 원본을 유지하려면 **사본 저장**을 선택하세요.

**메시 생성 → 프리셋 텍스처**에서 팔 위아래, 다리 안쪽, 정수리를 선택하세요. 사진이 선명한 곳은 원본을 유지하고 가려진 곳은 주변 피부색에 맞춥니다. **피부 그라데이션**의 기본값은 70%입니다. 변경 사항은 새로 생성할 때 적용됩니다.

의상이나 무늬가 피부처럼 보이면 **가려진 피부 보정**을 끄고 다시 생성해 비교하세요.

</details>

<details>
<summary>표정 적용과 내보내기</summary>

1. 완성한 얼굴이나 전신 모델을 열고 **부위 · 리깅 → 기본 표정**에서 원하는 표정을 고릅니다.
2. **표정 강도**를 0~100%로 조절합니다. 새 표정은 표정 채널 383개만 바꿉니다. 체형과 관절 자세는 유지됩니다. **무표정**을 선택하면 표정만 초기화됩니다. 개별 표정 채널을 수정하면 **직접 조정**으로 표시됩니다.
3. 기본 10종 외에 추천 8종과 실험 82종을 선택할 수 있습니다. E 번호 옆의 비율은 조합을 만들 때 사용한 강도입니다. 슬라이더 100%는 해당 조합 그대로이며, ⚠ 표시가 있는 표정은 눈꺼풀이 겹치면 강도를 낮추세요.
4. **표정 모션**에서 선택하고 **재생**으로 확인한 뒤 **리깅 GLB 저장**을 누릅니다. 기본값은 현재 표정과 자세만 저장합니다. **현재 표정**은 무표정에서 선택한 표정으로 바뀌었다 돌아오는 2초 동작입니다. **기본 + 추천**은 18개를 연속으로 미리 보여 주고 각각 별도 클립으로 저장합니다.
5. **영상 표정**은 예시 C의 15초 표정 변화, **발화**는 2.25초의 얼굴 움직임입니다. 두 옵션을 공유할 때 ZIP의 NOTICE.txt에 있는 [출처](docs/dependencies.md#demo-media-inputs-and-exports)를 유지하세요. 음성, 고개 회전, 시선, 걷기와 달리기는 포함되지 않습니다. 재생하려면 모프 타깃 애니메이션을 지원하는 뷰어에서 클립을 선택하세요. 모션을 선택한 상태에서 저장 메뉴의 **GLB**를 누르면 리깅 GLB로 저장됩니다. **Blender · Studio Look**은 재질과 표정 액션이 포함된 .blend를 저장합니다. Blender에서 타임라인을 재생하고 여러 액션은 NLA 편집기에서 선택하세요. **OBJ**는 원본 정적 model.obj와 모션이 들어 있는 GLB를 ZIP에 함께 저장합니다. 모션을 해제하면 기존 저장 방식으로 돌아갑니다.

**Blender · Studio Look**을 선택하면 원본 텍스처와 리그, 조형실 조명을 재현하는 재질, 현재 그림자 완화 값을 한 파일에 담습니다. Blender가 별도 프로세스로 열리고 완료되면 새 .blend 파일과 고지 ZIP이 exports 폴더에 생깁니다. Blender 5.2.6에서 확인했습니다. 자동 탐색에 실패하면 시작 전에 환경 변수 TENSORA_BLENDER에 Blender 실행 파일의 절대 경로를 지정하세요. 일반 GLB와 OBJ를 저장할 때는 Blender가 필요 없습니다.

**Unity · Blender**는 기존 GLB용 [Blender 스크립트](integrations/blender/README.md)와 [Unity 재질 도구](integrations/unity/README.md)를 별도 ZIP으로 저장합니다. 이 재질은 카메라를 따라가는 조명을 재현합니다. 장면 조명을 쓰려면 원래 재질로 복원하세요. Unity 도구는 실기 검증 전입니다.

**Blender에서 표정 조정하기** · ZIP으로 받았다면 압축을 풀고 **파일 → 가져오기 → glTF 2.0**에서 리깅 GLB를 선택하세요. 메시를 선택한 뒤 **오브젝트 데이터 속성 → 셰이프 키(Shape Keys)**에서 표정 값을 조절할 수 있습니다. 머리가 여러 메시로 나뉘었다면 눈·각막·입도 각각 확인하세요. [기본 표정 10종](presets/expressions.json) 중 다른 표정을 적용하려면 Studio에서 고른 뒤 리깅 GLB를 다시 저장하세요. 별도 Blender 애드온은 필요 없습니다.

기본 표정은 미소, 활짝 웃기, 놀람, 찡그리기, 눈 가늘게 뜨기, 입술 내밀기, 왼쪽·오른쪽 윙크, 눈 감기, 한쪽 미소입니다. 모델에 따라 눈꺼풀이 많이 접히거나 윗니가 두드러지면 표정 강도를 낮춰 보세요.

**정밀 법선 선택 내보내기** — 내보내기 메뉴의 **리깅 GLB · 정밀 법선**은 모든 표정·형태 morph의 NORMAL 변형을 추가합니다. 기존 리깅 GLB와 Blender Studio Look은 용량과 속도를 위해 기존 동작을 유지합니다. 전신과 비슷한 37,249정점/73,728삼각형/735 morph 합성 시험에서 GLB가 약 153→305MiB로 커졌고 계산·스트리밍에 약 14.5초가 걸렸습니다(클라우드 CPU, 실제 GNM 모델이나 Windows 시간 아님). 여러 키를 섞거나 관절을 돌릴 때의 법선은 glTF의 가산 근사이며, 가져오는 도구의 지원에 따라 보이는 결과가 다릅니다. Blender 4.3.2의 합성 GLB 셰이프 키 가져오기는 통과했지만 해당 가져오기 도구가 morph NORMAL을 직접 사용하지는 않습니다.

</details>

## 개인정보와 로컬 저장

신뢰할 수 있는 개인용 PC에서 사용하세요. 서버는 이 PC의 루프백 주소에서만 열리고 브라우저 세션, 요청 키, 출처를 검사합니다. 새 브라우저 세션은 현재 OS 사용자의 보호된 일회용 시작 티켓이 필요합니다. 같은 사용자 계정의 프로그램과 관리자는 여전히 신뢰 경계에 포함됩니다. 포트를 외부에 공개하거나 공유 폴더와 클라우드 동기화 폴더에서 실행하지 마세요.

설치 후 형상 계산·자동 보정·3D 미리보기는 로컬에서 처리합니다. 입력 사진, 생성 메시, 검수 보고서는 `jobs/`에, 내보낸 파일은 `exports/`에 남습니다. 저장소나 문의 글에 이 폴더와 `logs/`, 임시 파일, 모델 캐시를 첨부하지 마세요. 배포할 때는 새 소스 사본을 사용하고 처리·공유 권한이 있는 사진만 사용하세요.

## AI 편집

완성한 메시에 원하는 수정 사항을 말하면 연결한 AI가 사본을 만들고 수정 전후를 비교할 수 있습니다. 이 기능을 사용하려면 Node.js 24.2 이상과 stdio를 지원하는 MCP 클라이언트가 필요합니다. **AI 편집 → MCP 연결 방법 → 이 PC용 설정 복사**를 누르고 사용하는 MCP 클라이언트의 설정에 붙여넣으세요. 이미 다른 서버가 있다면 기존 설정을 보존하고 `gnm-studio` 항목만 추가하세요.

실행 중인 Studio의 설치 경로와 포트가 자동으로 들어갑니다. 폴더를 옮기거나 포트를 바꾸면 설정을 다시 복사하세요. 설정에 PC 사용자 이름이 포함될 수 있으니 공개하지 마세요. 브라우저에서 복사가 차단되면 **설정 표시 및 선택**을 누르고 직접 복사한 뒤 설정을 숨기세요.

Studio는 실행 환경에서 Node.js 경로를 찾습니다. 찾지 못하면 클라이언트에서 `node` 명령을 실행할 수 있어야 합니다. 별도로 설치한 Node.js를 쓰려면 Studio를 시작하기 전에 `GNM_NODE` 환경변수에 이 PC의 Node.js 실행 파일 절대 경로를 지정하세요. 설정을 복사하는 것만으로 검수 권한이 생기지는 않습니다.

1. 클라이언트를 다시 시작하고 완성된 모델을 엽니다. **AI 편집 → 사본 편집**에서 요청문을 복사한 뒤 아래 예시처럼 바꿀 부분을 덧붙여 AI에 보내세요.
2. 2분 안에 양쪽의 여섯 자리 번호와 대상 작업을 대조하고 **사본 편집 허용**을 누르세요. **검수만 허용**을 선택하면 AI는 변경 사항을 저장할 수 없습니다. 입력 사진 축소본 공유는 별도 선택이며, 전신+얼굴 작업에서는 전신 8장과 얼굴 근접 4장이 포함됩니다.
3. Studio를 열어 두세요. 수정할 때마다 **작업 기록**에 사본이 하나씩 생깁니다. **편집 전 / 편집 후**로 비교하고 원하는 버전을 골라 내보내세요. 원본으로 돌아가려면 작업 기록에서 처음 모델을 열면 됩니다.

> 코끝을 약 2mm 앞으로 내고 턱을 살짝 짧게 해 주세요. 다른 곳은 그대로 두고 정면과 옆모습을 비교해 주세요.

한 번 승인하면 해당 클라이언트가 선택한 작업과 그 작업에서 만든 새 사본의 렌더 이미지, 일부 메시 수치와 설정을 최대 15분 동안 확인할 수 있습니다. 사본을 만들어도 시간이 연장되지 않습니다. 연결 해제, 만료 또는 보고서 제출로 권한이 끝납니다. [지원하는 부위와 MCP 호출 예시](docs/mesh-editing.md)를 확인하세요.

렌더 이미지에서도 인물을 식별할 수 있습니다. 외부 AI를 사용하면 승인한 이미지와 수치를 해당 서비스가 전송받아 보관할 수 있습니다. 이미 받은 자료는 연결을 해제해도 회수할 수 없습니다. 사용 전에 서비스의 처리 조건을 확인하세요.

## 개발과 출처

3D 뷰어와 선택 기능인 MCP 서버의 빌드 결과를 포함했습니다. 소스 수정 후에는 Node.js 24 환경에서 `npm ci`와 `npm run build`를 차례로 실행하세요. 모델 계산에는 Python을 사용합니다.

TENSORA 3D Studio는 **[DOGMA-Js](https://github.com/DOGMA-Js)**(CHIEFLEE)가 제작·유지보수하며 Google과 독립적으로 개발한 프로젝트입니다. 위 예시는 개별 작업 결과이며 정밀도 측정 자료로 쓸 수 없습니다.

## 기여자 (Contributors)

### [JS190-prog](https://github.com/JS190-prog)

**얼굴 형상 복원 및 텍스처 품질 개선**

- 촬영 거리를 고려한 카메라 원근 보정
- 정면·측면 사진을 활용한 다중 시점 얼굴 형상 복원
- 사진 간 색상 편차 및 텍스처 경계 개선
- 목 기울기 보정 및 눈 각막 재질 개선

TENSORA 3D Studio의 얼굴 복원 기술을 한 단계 발전시켜 주신 JS190-prog님께 진심으로 감사드립니다. 직접 연구하고 개발하신 기술을 아낌없이 공유해 주신 덕분에 더욱 정교하고 자연스러운 3D 인물 복원이 가능해졌습니다.

## 라이선스와 후원

TENSORA 3D Studio는 [커뮤니티 라이선스 v1.1](LICENSE)에 따라 소스를 공개하는 **Source Available** 방식입니다. 개인과 기업은 내부 제작에 무료로 사용하고 수정할 수 있습니다. 필요한 고지를 유지하면 비상업적 포크도 무료로 배포할 수 있습니다.

- **리깅 엔진**  [A13까지의 리깅 엔진 파일](NOTICE) 중 자체 개발분은 [MIT 라이선스](engine/tensora_rig/LICENSE)로 제공하며 상업적 이용도 가능합니다. GNM 기반 자료에는 [별도 조건](THIRD-PARTY-NOTICES.md)이 적용됩니다.
- **결과물 판매**  직접 만든 모델을 판매하거나 외주로 납품하고 유료 게임과 영상에 사용할 수 있습니다. 사진과 모델에 포함된 제3자 자료는 [결과물 이용 정책](OUTPUT-LICENSE.md)을 확인하세요.
- **고객에게 기능 제공**  프로그램을 상업적으로 배포하거나 고객이 상용 제품·웹 서비스·API에서 피팅·생성·편집·내보내기 기능을 직접 이용할 수 있게 하려면 [별도 서면 계약](COMMERCIAL.md)이 필요합니다. 상용 서비스의 무료 등급, 광고·제휴 수익이나 잠재 고객 확보·데이터 수익화를 위한 생성 서비스, 유료 강의·멤버십에 포함된 배포본이나 이용권도 해당됩니다. 강사 본인이 직접 시연하며 교육비를 받는 것은 가능합니다.
- **기여 안내**  [이슈](https://github.com/DOGMA-Js/tensora-3d-studio/issues)로 오류 제보와 기능 개선 제안을 받습니다. [외부 코드 기여](CONTRIBUTING.md#한국어-안내)는 프로젝트 관리자가 별도로 요청한 경우에만 검토합니다. [기여자 라이선스 계약 v1.2](CLA.md)

소스나 오프라인 설치본을 배포하기 전에 [배포 점검표](docs/distribution.md)를 확인하세요. [저작권 고지](NOTICE), [제3자 라이선스](THIRD-PARTY-NOTICES.md), [데모 미디어 이용 조건](docs/dependencies.md#demo-media-inputs-and-exports)을 확인하세요. Google GNM과 외부 구성 요소에는 각자의 라이선스가 적용됩니다.

[☕ Buy Me a Coffee로 개발 후원하기](https://buymeacoffee.com/dogmajs) · 후원은 선택 사항이며 별도의 라이선스 권한을 부여하지 않습니다.
