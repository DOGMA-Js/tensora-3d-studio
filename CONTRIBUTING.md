# Contributing to TENSORA 3D Studio

We welcome bug reports and suggestions for improvements. Please [open an issue](https://github.com/DOGMA-Js/tensora-3d-studio/issues) without including code submissions or private data. Feedback does not require CLA acceptance.

**We review external code contributions only when the project maintainer has specifically requested them.** If invited, please keep your pull request within the agreed scope.

[한국어 안내](#한국어-안내)

## Preparing an invited contribution

1. Read the [project license](LICENSE) and [Contributor License Agreement v1.2](CLA.md). Confirm you have the rights to submit the change and grant the permissions in the CLA, including any necessary employer approval. If you need to settle terms first, discuss them before submitting code.
2. Create a branch in your public fork from the latest upstream `main`. Keep each PR focused on one change. If you split a contribution, use a separate branch for each PR and explain any dependencies.
3. [Open a pull request](https://github.com/DOGMA-Js/tensora-3d-studio/compare) against `DOGMA-Js/tensora-3d-studio:main`. Link any related issue, describe the change, and explain what you tested and what remains untested. Identify third-party material, sources and licenses. Leave out private photos, personal data, credentials and generated assets.

Opening a PR does not count as CLA acceptance. You can start with a draft for feedback. The `CLA / consent` check can report missing consent until all required comments are present on the final revision. A maintainer reviews the change and verifies consent before merging.

## Giving consent

The PR opener, every commit author and every co-author must accept the current head. The only exception is the grant recipient’s own comment. It is waived when GitHub confirms that DOGMA-Js owns this upstream repository, opened the PR against its `main` branch, and made the latest update to the source branch in this same repository. The verifier matches fixed account and repository IDs. Admin access alone grants no exception.

Every other contributor must still comment, including on mixed PRs. If the exception cannot be confirmed, the normal comment rules apply. Unlinked authors, incomplete evidence and changes during verification still block approval. The required `CLA / consent` check runs on every PR.

1. Include all authors and use standard Git `Co-authored-by:` trailers for joint work. Use an address linked to each contributor’s own GitHub account, such as their GitHub-provided no-reply address.
2. Copy the **full 40-character lowercase SHA of the latest PR commit** from the Commits tab. Use the head commit, even if your own last change was earlier.
3. Each person who must accept the CLA must post a new, separate comment from their own GitHub account in the PR’s **Conversation** tab. Replace `FULL_COMMIT_SHA` below with that SHA. Copy only the sentence, including its final period.

```text
I agree to the TENSORA 3D Studio Contributor License Agreement v1.2 for my contributions in this pull request through commit FULL_COMMIT_SHA.
```

After a push, rebase or force-push that changes the head, **each required signer must comment again** for the new SHA. This also applies if you return to a previous SHA. Wait until the next second after opening the PR or updating the branch. An edited, deleted or minimized comment cannot count. Post a fresh comment to correct a mistake. A checkbox, PR description, review, quote or proxy acceptance cannot sign for anyone else. Do not post email addresses, signatures or identity documents.

The check compares GitHub timestamps for the PR, its source branch and each comment. It reads the latest branch activity before and after collecting comments, including for fork submissions. Missing, ambiguous or changing evidence prevents approval. If GitHub has not indexed a push yet, wait for the branch activity to appear and rerun the verification. A private or unavailable fork may require a new PR from an accessible branch. Do not send a personal token to a maintainer.

## Before merging

- Require the commit status **`CLA / consent`** on the current head. Wait for the latest run, including any comment edits or deletions. Recheck after any change. Never merge on an older green status, a missing run or an API error.
- Check actual authorship, authority and third-party rights manually. The workflow verifies account links and comments. It cannot establish legal authority or detect undisclosed contributors. Record the agreement version, PR, head SHA and each required acceptance permalink and any verified recipient exception in the PR, and preserve the accepted agreement version.
- Fix unlinked authors or malformed trailers before resubmitting. GitHub shares statuses across PRs for the same SHA. Use a unique head for each open PR. More than 100 authors on one commit or incomplete API results block verification.
- Protect the default branch, status source and workflow files, review changes to the agreement and verifier together, and require this status. Keep merges paused if protection is unavailable or unverified. Events and status updates are asynchronous. Immediately before merging, rerun the consent check for the PR from the default branch. Confirm that it finished successfully for this PR and current revision, the same head is still present and each comment is still visible. A previous success for the same SHA is insufficient. Stop if the check or the latest push cannot be verified.

The workflow loads only the verifier from the default branch. It reads GitHub metadata and publishes a commit status without checking out or executing PR code. To test locally with Node.js 24, run `node --test .github/cla.test.mjs`. The tests use synthetic data and need no token.

## 한국어 안내

오류 제보와 기능 개선 제안을 환영합니다. 누구나 [이슈](https://github.com/DOGMA-Js/tensora-3d-studio/issues)에 의견을 남겨 주세요. 코드나 개인정보는 제외해 주세요. 의견을 남길 때는 CLA에 동의할 필요가 없습니다.

**외부 코드 기여는 프로젝트 관리자가 별도로 요청한 경우에만 검토합니다.** 요청받으신 범위에 맞춰 PR을 올려 주세요.

### 초대받은 기여자의 PR 준비

1. [프로젝트 라이선스](LICENSE)와 [기여자 라이선스 계약 v1.2](CLA.md)를 읽고, 소속 기관의 허가 등 기여에 필요한 권한을 확인해 주세요. 별도로 협의할 조건이 있다면 코드를 제출하기 전에 먼저 논의해 주세요.
2. 공개 포크에서 원본 저장소의 최신 `main`을 기준으로 작업 브랜치를 만들어 주세요. 여러 PR로 나누는 경우 각각 별도 브랜치를 사용하고, 적용 순서가 있다면 알려 주세요.
3. [PR 작성 화면](https://github.com/DOGMA-Js/tensora-3d-studio/compare)에서 대상 저장소와 브랜치를 `DOGMA-Js/tensora-3d-studio:main`으로 지정해 주세요. 관련 이슈, 변경 내용, 테스트한 범위와 확인하지 못한 부분, 제3자 자료의 출처와 라이선스를 적어 주세요. 개인 사진, 개인정보, 인증 정보, 생성 결과물은 제외해 주세요.

### CLA 동의와 병합

PR을 연 분과 각 커밋의 작성자·공동 작성자는 최신 커밋에 동의해야 합니다. 권리를 받는 DOGMA-Js 본인이 원본 저장소를 소유하고, 같은 저장소의 브랜치에서 `main`으로 PR을 열고 해당 브랜치를 마지막으로 갱신한 경우에만 본인 댓글을 면제합니다. GitHub의 고정 계정 ID와 저장소 ID를 대조하며 관리자 권한만으로는 면제되지 않습니다.

공동 작업에서도 다른 기여자는 각자 동의해야 합니다. 면제 조건을 확인할 수 없으면 일반 동의 절차를 따릅니다. 작성자 계정이 연결되지 않았거나 검증 자료가 불완전하거나 검사 중 변경되면 병합을 보류합니다. 모든 PR에서 `CLA / consent` 검사를 유지합니다.

PR을 여는 것만으로 CLA에 동의한 것으로 처리되지 않습니다. 초안(Draft PR)으로 먼저 의견을 받아도 됩니다. 동의 댓글이 모두 등록되기 전에는 `CLA / consent` 검사에 동의 누락이 표시될 수 있습니다.

1. 커밋 작성자와 공동 작성자 모두 각자 GitHub 계정에 연결된 이메일 주소를 사용해 주세요. 공동 작업은 커밋에 `Co-authored-by:`로 표시해 주세요.
2. 변경이 끝나면 PR의 **Commits** 탭에서 최신 커밋 SHA 40자 전체를 복사해 주세요. 동의가 필요한 분은 각자 본인 계정으로 **Conversation** 탭에 [위 영문 동의문](#giving-consent) 한 문장만 새 댓글로 남겨 주세요. `FULL_COMMIT_SHA`를 복사한 소문자 SHA로 바꾸고 마지막 마침표까지 포함해 주세요.
3. PR 개설이나 마지막 브랜치 변경과 같은 초에 등록한 댓글은 인정되지 않습니다. 최신 커밋이 바뀌면 이전 SHA로 되돌린 경우에도 동의 대상자 모두 다시 동의해야 합니다. 수정·삭제·숨김 처리된 댓글은 새로 작성해 주세요.

관리자는 병합 전에 해당 PR의 최신 커밋에서 `CLA / consent`가 통과했는지, 필요한 동의 댓글과 본인 면제 근거, 제출 권한, 제3자 라이선스를 직접 확인합니다. 확인이 끝날 때까지 병합을 보류합니다. CLA는 영문 계약이 기준입니다.
