# TENSORA 3D Studio — 가벼운 런처 & 자동 업데이트 (초안)

Windows용 **가벼운 런처(`TENSORA-3D-Studio-Launcher.exe`) + GitHub Releases 자동 업데이트** 초안입니다.
Python 3.12 표준 라이브러리만 사용하며 외부 패키지 의존은 0입니다. 런처 EXE에는 Python·OpenCV·FFmpeg·모델을
묶지 않고, 기존 `Start-TENSORA-3D-Studio.cmd` 실행만 감싸는 역할을 합니다.

> 상태: **초안(Draft PR)** — Linux 단위 테스트만 수행했고 Windows 실기 `.exe` 빌드/실행/SmartScreen 확인은 미검증입니다.
>
> **워크플로 파일 위치 안내**: 워크플로 파일은 `.github/workflows/build-launcher.yml`로 이동해 사용합니다.
> 이 브랜치에서는 같은 내용을 `launcher_app/build-launcher.workflow.yml`에 두었습니다.
>
> - GitHub 웹 UI: 저장소의 `feat/launcher-updater` 브랜치에서 **Add file → Create new file** → 이름 `.github/workflows/build-launcher.yml` →
>   `launcher_app/build-launcher.workflow.yml` 내용 붙여넣기 → Commit.
> - 로컬(관리자 계정 자격 증명): `git mv launcher_app/build-launcher.workflow.yml .github/workflows/build-launcher.yml && git commit -m "Add build-launcher workflow" && git push`

## 구성 파일

| 파일 | 역할 |
| --- | --- |
| `launcher_app/updater.py` | SemVer 비교, GitHub Releases 조회, `SHA256SUMS.txt` 검증, 안전 ZIP 해제, 스테이지·백업·원자적 교체·자동 롤백, CLI |
| `launcher_app/launcher.py` | 런처 진입점: 업데이트 확인(5초 타임아웃) → 동의 창 → 다운로드/검증/적용 → `Start-TENSORA-3D-Studio.cmd` 실행 |
| `VERSION` | 설치본 버전 (`1.0.0`). 업데이트가 적용되면 새 버전으로 덮어씀 |
| `.github/workflows/build-launcher.yml` (이 브랜치에서는 `launcher_app/build-launcher.workflow.yml`) | PyInstaller `--onefile --noconsole` EXE 빌드, 업데이트 payload ZIP 생성, `SHA256SUMS.txt` 생성, artifact 업로드, 태그 push 시 **Draft Release** 첨부 |
| `tests/test_updater.py` | `unittest` 표준 라이브러리 단위 테스트 (SemVer, 체크섬, Zip Slip, 보호 폴더, 롤백 등) |
| `launcher_app/README.md` | 이 문서 |

기존 코어 파일(`studio.py`, `engine/*`, `pipeline.py`, `rig_service.py`, `setup_models.py`, `src/*`, `static/*`,
`Start-TENSORA-3D-Studio.cmd`, 루트 `README*.md`, `.github/workflows/cla.yml`)은 **수정하지 않았습니다**.

## 업데이트 흐름

1. 런처 실행 → 설치 폴더의 `VERSION`(없으면 기본값 `1.0.0`)을 현재 버전으로 읽음.
2. `https://api.github.com/repos/DOGMA-Js/tensora-3d-studio/releases/latest`를 **5초 타임아웃**으로 조회.
   - 오프라인·타임아웃·HTTP 오류·JSON 오류·Release 없음(404)은 경고만 남기고 **스튜디오 실행을 막지 않음**.
3. 새 버전(SemVer 비교)이 있고 업데이트 ZIP + `SHA256SUMS.txt` 자산이 있으면 동의 창 표시:
   - 메시지: `새 버전 vX.Y.Z가 있습니다 — 지금 업데이트 / 나중에` + Release 노트 요약
   - `tkinter` 창을 기본으로 쓰고, `tkinter`가 없거나 화면이 없는 환경이면 콘솔 프롬프트(`[y/N]`, 기본값 N)로 폴백.
   - 비대화형 stdin은 항상 "나중에"로 처리 — **동의 없이 자동 설치하지 않음**.
4. 동의 시:
   1. `SHA256SUMS.txt` 자산을 받아 업데이트 ZIP 항목의 해시를 찾음(항목이 없으면 설치 거부).
   2. ZIP을 임시 폴더로 스트리밍 다운로드하며 SHA-256 계산. 불일치 시 `.part` 파일을 **즉시 삭제**하고 중단.
      GitHub API가 자산 `digest`를 제공하면 `SHA256SUMS.txt`와 교차 검증.
   3. 적용 전에 스튜디오 실행 중 잠금(`tmp/studio.lock`)을 읽기 전용으로 확인 → 잠겨 있으면 파일을 전혀
      건드리지 않고 안내 후 중단(`studio.py`는 실행 중 `msvcrt.locking`/`fcntl.flock`으로 이 파일을 잠금).
   4. 설치 폴더 안 `_update_stage`에 안전 해제 → 보호 경로 제외 → 기존 파일을 `_backup_prev`에 복사하고
      `_backup_prev.manifest.json` 기록 → `os.replace`로 파일별 원자적 교체. 보호 경로 검사는 아카이브
      **원본 경로** 기준으로 해제 **전에** 수행해, Windows NTFS(대소문자 비구분)에서도 `Models/upper.npz` 같은
      이름이 `models`로 합쳐지지 않고 원래 표기 그대로 `skipped_protected`에 기록됩니다.
   5. 실패 시 `_backup_prev`에서 자동 복원(새로 만든 파일은 삭제, 새 폴더는 정리) 후 경고 표시.
   6. 성공 시 `VERSION`을 새 버전으로 기록하고 `_backup_prev`/`_update_stage` 정리.
5. `Start-TENSORA-3D-Studio.cmd`를 새 콘솔 창에서 실행(`cmd.exe /c`).

외부로 나가는 요청은 **HTTPS 전용**입니다(`http://`, `ftp://`, `file://` 등은 `UpdateError`로 거부).

### 보호 대상 (절대 덮어쓰기·백업·삭제 금지)

ZIP 안에 해당 경로가 들어 있어도 건너뛰고 결과의 `skipped_protected`에 기록합니다. 대소문자 구분 없이,
하위 경로의 구성 요소 이름까지 검사합니다. `.env.*`(예: `.env.local`)도 함께 보호합니다.

- 폴더: `.venv`, `models`, `outputs`, `projects`, `tmp`, `config`, `jobs`, `exports`, `logs`, `runtime`, `.git`
  (`jobs`, `exports`, `logs`, `runtime`은 실제 스튜디오가 작업물·내보내기·로그·런타임 상태를 쓰는 폴더)
- 파일: `settings.json`, `.env`, `launcher-settings.json`
- 내부 예약 이름: `_backup_prev`, `_update_stage`, `_backup_prev.manifest.json`

그 밖의 규칙:

- **덮어쓰기(overlay) 업데이트** — ZIP에 없는 기존 파일은 삭제하지 않습니다.
- **Zip Slip / Zip Bomb 차단** — 절대 경로, 드라이브 경로(`C:`), `..`/역슬래시 순회, 심볼릭 링크 항목,
  항목 20,000개 초과, 비압축 합계 4 GiB 초과는 `UnsafeArchiveError`로 거부하고 아무것도 변경하지 않습니다.
- **Windows 예약 장치명 차단** — 경로의 각 구성 요소가 `CON`, `PRN`, `AUX`, `NUL`, `COM1`~`COM9`, `LPT1`~`LPT9`
  (확장자가 붙은 `CON.txt`·`nul.json` 등, 대소문자 무관)이거나 `.`/공백으로 끝나면 `UnsafeArchiveError`로 거부합니다.
- **스튜디오 실행 중에는 적용 거부** — `tmp/studio.lock`이 잠겨 있으면 업데이트를 시작하지 않고 안내합니다.
- ZIP은 **루트 평면 구조**(`studio.py`, `src/...`처럼 래퍼 폴더 없음)를 가정합니다.

## Release 자산 규약

`build-launcher.yml`이 만드는 세 자산을 같은 Release에 첨부합니다.

| 자산 | 설명 |
| --- | --- |
| `TENSORA-3D-Studio-Launcher.exe` | 가벼운 런처 (`--onefile --noconsole`, PyInstaller) |
| `TENSORA-3D-Studio-<version>.zip` | 자동 업데이트 payload. 앱 파일이 아카이브 루트에 위치, `VERSION` 포함, `docs/media`·`.github` 제외(약 6 MB) |
| `SHA256SUMS.txt` | `sha256sum` 형식(`<hex>  <파일명>`) 두 자산 해시 |

- `workflow_dispatch` 실행: 빌드 + `python -m unittest` + artifact 업로드만 수행.
- `v*` 태그 push: 위 작업 후 `draft-release` job이 **Draft Release**를 만들고 세 자산을 첨부(이미 있으면 `--clobber` 업로드).
  릴리스 게시는 관리자가 검토 후 수동으로 합니다. 워크플로에는 `pull_request` 트리거가 없고,
  최상위 권한은 `contents: read`, 쓰기 권한은 `draft-release` job에만 있습니다. 공식 GitHub Actions는 커밋 SHA로 고정했습니다.
- 업데이트 ZIP에는 런처 EXE를 넣지 않습니다(실행 중 EXE는 Windows에서 교체 불가). 런처 자체 갱신은 별도 로드맵 항목입니다.
- Release가 아직 없으면 `/releases/latest`가 404 → 런처는 `no_release`로 조용히 넘어가고 스튜디오를 실행합니다.

## CLI 사용법

```bash
# 현재 버전
python launcher_app/updater.py --current-version
python launcher_app/updater.py --current-version --json

# 최신 Release 확인 (읽기 전용)
python launcher_app/updater.py --check
python launcher_app/updater.py --check --json

# 업데이트 적용 (대화형이면 확인 프롬프트, 비대화형은 --yes 필요)
python launcher_app/updater.py --apply --yes

# 오프라인 테스트: 로컬 JSON/ZIP/SHA256SUMS.txt로 확인·적용
python launcher_app/updater.py --check --release-json release.json --json
python launcher_app/updater.py --apply --zip TENSORA-3D-Studio-1.0.1.zip --sums SHA256SUMS.txt \
  --base-dir /path/to/install --new-version 1.0.1 --yes --json
python launcher_app/updater.py --apply --zip ... --sums ... --base-dir ... --yes --fail-after 1   # 롤백 확인용
```

런처 테스트 옵션(Linux/CI):

```bash
python launcher_app/launcher.py --check-only --base-dir .            # 확인 결과만 출력
python launcher_app/launcher.py --dry-run --base-dir .               # 확인·안내만, 다운로드/설치/실행 안 함
python launcher_app/launcher.py --skip-update-check --dry-run        # 확인 생략
python launcher_app/launcher.py --dry-run --release-json release.json  # 오프라인 시뮬레이션
```

공통 옵션: `--repo OWNER/NAME`(기본 `DOGMA-Js/tensora-3d-studio`), `--timeout`, `--base-dir`, `--json`,
`--assume-version`, `--new-version`, `--no-gui`, `--release-json`, `--zip`, `--sums`, `--yes`, `--fail-after`.

## 테스트

```bash
python3 -m unittest tests/test_updater.py -v
python3 -m py_compile launcher_app/updater.py launcher_app/launcher.py tests/test_updater.py
```

포함된 검증(75개): SemVer 파싱/비교(`1.0.0` vs `1.0.1`, `v1.0.1`, prerelease 규칙, build 무시),
`SHA256SUMS.txt` 파싱(텍스트/바이너리 모드, 주석, 중복 충돌), 일치/불일치 거부와 즉시 삭제,
Zip Slip(`../../evil.txt`, 절대 경로, 드라이브 경로, 역슬래시)·심볼릭 링크·과다 항목·
Windows 예약 장치명(`CON`, `nul.json`, `COM1`…, 끝이 `.`/공백)·비-HTTPS URL 차단,
보호 폴더/파일 100% 보존(내용·mtime, 해제 전 원본 경로 기준 스킵, `jobs`·`exports`·`logs`·`runtime` 포함),
`tmp/studio.lock` 잠금 중 적용 거부와 해제 후 적용, 로컬 ZIP 거절(`declined`) 시 무변경,
정상 업데이트, 강제 실패(`fail_after`, `fault_hook`) 시 롤백과 `VERSION` 복원, 중단된 이전 업데이트 복구,
Release 자산 선택, 런처 동의/오프라인 폴백, `--dry-run --json` 순수 JSON 출력, 워크플로 릴리스 노트 `$VERSION` 치환, CLI 종료 코드.

## 로컬 병합·테스트 가이드

이 브랜치는 신규 파일만 추가하므로 기존 파일과 충돌은 없습니다.

```bash
cd <tensora-3d-studio 로컬 저장소>
git fetch origin feat/launcher-updater
git checkout main
git merge --no-ff origin/feat/launcher-updater -m "Merge launcher/updater draft (feat/launcher-updater)"
python -m unittest tests/test_updater.py -v
python -m py_compile launcher_app/updater.py launcher_app/launcher.py tests/test_updater.py
```

- `main`에 병합하기 전에 먼저 시험해 보려면 `git merge --no-commit --no-ff origin/feat/launcher-updater`로 미리 보고,
  `git merge --abort`로 되돌릴 수 있습니다.
- PR(`Draft`)을 Ready로 바꾸거나 `main`에 병합하기 전에 **CLA 동의**가 필요합니다. PR 대화 탭에서 PR 연 사람과
  모든 커밋 작성자가 최신 헤드 SHA(40자)로 아래 문장을 각자 새 댓글로 남겨야 `CLA / consent` 상태가 통과합니다.

  ```text
  I agree to the TENSORA 3D Studio Contributor License Agreement v1.2 for my contributions in this pull request through commit FULL_COMMIT_SHA.
  ```

- `Workflow`는 `main`에 들어간 뒤에만 Actions 화면에서 실행/태그 트리거가 됩니다. Draft PR 브랜치에서는 수동 실행하지 않습니다.

## `Start-TENSORA-3D-Studio.cmd` 연동 팁

- 배치: 압축을 푼 폴더 **루트**(`Start-TENSORA-3D-Studio.cmd`와 같은 위치)에 `TENSORA-3D-Studio-Launcher.exe`를 둡니다.
  런처는 `--base-dir`를 주지 않으면 EXE가 있는 폴더를 설치 폴더로 씁니다.
- 런처는 `.cmd`를 수정하지 않고 `cmd.exe /c "%BASE%\Start-TENSORA-3D-Studio.cmd"`를 새 콘솔 창에서 띄웁니다.
  기존 바탕화면 바로가기는 그대로 동작합니다. 원하면 바로가기 대상만 런처 EXE로 바꾸면 됩니다.
- 업데이트 확인 없이 바로 실행하려면 `--skip-update-check`로 바로가기 인자를 추가하면 됩니다.
- 오프라인 환경에서는 확인이 5초 안에 실패하고 경고 후 그대로 스튜디오를 실행합니다.
- 선택 제안(이 PR에서는 수정하지 않음): 루트 `README.md`/`README.ko.md`의 "Before you start" 근처에 SmartScreen 안내 절을 추가하고,
  필요하면 `.cmd` 첫 줄에 런처 사용 안내 주석만 덧붙이는 정도를 제안합니다.

## Windows SmartScreen 안내 문구 초안

### 한국어

> **스마트스크린 경고가 떴나요?**
> 처음 실행할 때 Windows SmartScreen이 *"Windows에서 PC를 보호했습니다"* 라는 파란 창을 띄울 수 있습니다.
> `TENSORA-3D-Studio-Launcher.exe`는 오픈소스 런처로 아직 코드 서명 인증서가 없어 표시되는 경고입니다.
> **추가 정보 → 실행**을 누르면 계속할 수 있습니다. 받은 파일이 맞는지 궁금하다면 GitHub Releases의
> `SHA256SUMS.txt`에 있는 SHA-256 해시와 파일 해시를 비교해 주세요(`certutil -hashfile <파일> SHA256`).
> 실행 파일은 Python·모델을 묶지 않은 작은 런처 뿐이며, 소스 코드는 이 저장소의 `launcher_app/`에서 확인할 수 있습니다.

### English

> **Seeing a SmartScreen warning?**
> The first time you run `TENSORA-3D-Studio-Launcher.exe`, Windows SmartScreen may show *"Windows protected your PC"*.
> This is a tiny open-source launcher that is not code-signed yet. Choose **More info → Run anyway** to continue.
> To check your download, compare the SHA-256 in the release's `SHA256SUMS.txt` with
> `certutil -hashfile <file> SHA256`. The launcher bundles no Python, OpenCV, FFmpeg or models; its source is in `launcher_app/`.

## 로드맵 (향후)

- **Microsoft Store(MSIX)**: MSIX 패키징 + Store 신뢰 서명으로 SmartScreen 경고를 없애고 자동 업데이트 관리를 위임하는 방안.
  대용량 모델(.npz)·Python 런타임은 별도 다운로드로 두고 런처/스튜디오만 Store에 올리는 구조를 검토.
- **유료 OV 코드 서명 인증서**: OV(조직 실증) 인증서(클라우드 HSM/Azure Trusted Signing 등)로 EXE·설치본 서명,
  `signtool` 단계를 워크플로에 추가. SmartScreen 평판이 쌓일 때까지 시간이 걸리며, 단기적으로는 안내 문구와 SHA-256 검증으로 보완.
- **런처 자체 자동 업데이트**: 현재 실행 중 EXE는 교체하지 않으므로, 다음 실행 시 교체하는 self-replace 단계 또는
  EXE를 Release 자산으로 재다운로드하는 흐름 추가.
- **진행률 UI/로그 파일**: 동의 창 이후 다운로드 진행률 창과 `logs/launcher.log` 기록(현재는 콘솔/GUI 메시지만).

## 알려진 제한

- Windows 실기에서 PyInstaller 빌드 → `.exe` 실행 → tkinter 동의 창 → SmartScreen 동작은 **아직 확인하지 않았습니다**.
  Linux에서는 단위 테스트와 오프라인 `--dry-run`/`--check-only`/로컬 ZIP 적용만 검증했습니다.
- GitHub Releases가 아직 0개이므로 실제 Release 자산 다운로드 흐름은 테스트 더블(`urlopen_func`)로만 검증했습니다.
- ZIP은 루트 평면 구조만 지원합니다(래퍼 폴더 자동 제거 없음).
- `VERSION`이 ZIP에 있든 없든 `new_version`이 주어지면 새 버전 값으로 덮어씁니다.
