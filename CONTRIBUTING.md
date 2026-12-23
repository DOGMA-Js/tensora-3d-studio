# Contributing to TENSORA 3D Studio

**Current intake is issues only.** Pull request creation is disabled. Keep it disabled until the repository can enforce a required status. Test with a maintainer-only pull request before opening external intake. If you have access, use an issue for feedback and leave out private data and code submissions. All merges are on hold until the required protection rules have been applied and tested. The instructions below cover authorized PRs and future submissions.

Before submitting work, read the [project license](LICENSE) and [Contributor License Agreement v1.2](CLA.md). Confirm you have permission from any employer or other rights holder. Describe the change and tests, list third-party material with its source and license, and remove private data, images, credentials and generated assets.

## Giving consent

1. Open your pull request. Include all authors and use standard Git `Co-authored-by:` trailers for joint work. Use an address linked to each contributor’s own GitHub account, such as their GitHub-provided no-reply address.
2. Copy the **full 40-character lowercase SHA of the latest PR commit** from the Commits tab. Use the head commit, even if your own last change was earlier.
3. The PR opener, every commit author and every co-author must each post a new, separate comment from their own GitHub account in the PR’s **Conversation** tab. Replace `FULL_COMMIT_SHA` below with that SHA. Copy only the sentence, including its final period.

```text
I agree to the TENSORA 3D Studio Contributor License Agreement v1.2 for my contributions in this pull request through commit FULL_COMMIT_SHA.
```

After a push, rebase or force-push that changes the head, **everyone must comment again** for the new SHA. This also applies if you return to a previous SHA. Wait until the next second after opening the PR or updating the branch. An edited, deleted or minimized comment cannot count. Post a fresh comment to correct a mistake. A checkbox, PR description, review, quote or proxy acceptance cannot sign for anyone else. Do not post email addresses, signatures or identity documents.

The check compares GitHub timestamps for the PR, its source branch and each comment. It reads the latest branch activity before and after collecting comments, including for fork submissions. Missing, ambiguous or changing evidence prevents approval. If GitHub has not indexed a push yet, wait for the branch activity to appear and rerun the verification. A private or unavailable fork may require a new PR from an accessible branch. Do not send a personal token to a maintainer.

## Before merging

- Require the commit status **`CLA / consent`** on the current head. Wait for the latest run, including any comment edits or deletions. Recheck after any change. Never merge on an older green status, a missing run or an API error.
- Check actual authorship, authority and third-party rights manually. The workflow verifies account links and comments. It cannot establish legal authority or detect undisclosed contributors. Record the agreement version, PR, head SHA and each acceptance permalink in the PR, and preserve the accepted agreement version.
- Fix unlinked authors or malformed trailers before resubmitting. GitHub shares statuses across PRs for the same SHA. Use a unique head for each open PR. More than 100 authors on one commit or incomplete API results block verification.
- Protect the default branch, status source and workflow files, review changes to the agreement and verifier together, and require this status. Keep merges paused if protection is unavailable or unverified. Events and status updates are asynchronous. Immediately before merging, rerun the consent check for the PR from the default branch. Confirm that it finished successfully for this PR and current revision, the same head is still present and each comment is still visible. A previous success for the same SHA is insufficient. Stop if the check or the latest push cannot be verified.

The workflow loads only the verifier from the default branch. It reads GitHub metadata and publishes a commit status without checking out or executing PR code. To test locally with Node.js 24, run `node --test .github/cla.test.mjs`. The tests use synthetic data and need no token.

## 한국어 안내

현재 PR 생성은 꺼 두었으며 접근 권한이 있는 분의 이슈만 접수합니다. 보호 규칙을 설정할 수 있게 되면 관리자 전용 시험을 먼저 진행합니다. 필수 보호 규칙을 설정하고 작동을 확인할 때까지 모든 병합을 보류합니다.

PR을 연 분과 모든 커밋 작성자·공동 작성자는 [CLA v1.2](CLA.md)을 읽고 각자 본인 계정으로 PR 대화에 위 영문 한 문장만 새 댓글로 남겨 주세요. `FULL_COMMIT_SHA`에는 PR의 최신 커밋 SHA 40자 전체를 넣어 주세요. 이전 SHA로 되돌린 경우에도 전원이 다시 동의해야 합니다. PR 개설이나 마지막 브랜치 변경과 같은 초에 등록한 댓글은 인정되지 않습니다. GitHub에서 최신 변경이나 댓글을 확인하지 못하면 병합을 보류해 주세요. 댓글을 수정하거나 삭제한 경우에는 새 댓글을 작성해 주세요. 병합 전 관리자는 최신 상태와 각 동의 댓글, 제출 권한 및 제3자 라이선스를 직접 확인해 주세요. 영문 계약이 기준입니다.
