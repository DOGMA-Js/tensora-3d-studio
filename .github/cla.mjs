// Trusted default-branch code. No checkout, dependency install or PR-controlled URLs.
export const context = 'CLA / consent'
export const statement = sha =>
  'I agree to the TENSORA 3D Studio Contributor License Agreement v1.2 for my contributions in this pull request through commit ' + sha + '.'

// Only the individual receiving the grant can omit their own comment.
// GitHub account and repository node IDs are public identities, not credentials.
const recipientId = 'U_kgDOE1H3ZQ'
const projectId = 'R_kgDOWeXYlg'

function recipientSubmission(author, source) {
  return author?.id === recipientId && source?.project === projectId
    && source.owner === recipientId && source.headProject === projectId
    && source.base === 'main' && source.actor === recipientId
}

function requireEvidence(condition, reason = 'Incomplete GitHub evidence') {
  if (!condition) throw new Error(reason)
}

// GitHub records timestamps to the second. Equal timestamps cannot prove order.
function instant(value) {
  requireEvidence(typeof value === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value))
  const time = Date.parse(value)
  requireEvidence(Number.isFinite(time) && new Date(time).toISOString() === value.replace('Z', '.000Z'))
  return time
}

function revision(activity, ref, sha) {
  requireEvidence(Array.isArray(activity) && activity.length === 1)
  const row = activity[0]
  requireEvidence(Number.isSafeInteger(row.id) && row.id > 0 && row.ref === ref && row.after === sha)
  requireEvidence(['push', 'force_push', 'branch_creation', 'pr_merge', 'merge_queue_merge'].includes(row.activity_type))
  instant(row.timestamp)
  return { id: row.id, at: row.timestamp, actor: row.actor?.node_id }
}

// GitHub resolves primary and Co-authored-by identities by account, without
// returning email fields. A missing identity or incomplete list blocks approval.
export function verify(sha, author, commits, comments, openedAt, revisionAt, source) {
  const cutoff = Math.max(instant(openedAt), instant(revisionAt))
  requireEvidence(/^[0-9a-f]{40}$/.test(sha) && commits.some(c => c.commit.oid === sha))
  const required = new Set([author?.id])
  for (const { commit } of commits) {
    const { totalCount, nodes } = commit.authors
    const trailers = commit.message.match(/^[ \t]*co-authored-by[ \t]*:/gim) ?? []
    requireEvidence(nodes.length === totalCount && totalCount === 1 + trailers.length,
      'Incomplete authors or malformed co-author trailers')
    for (const actor of nodes) required.add(actor.user?.id)
  }
  for (const id of required) {
    requireEvidence(typeof id === 'string' && id.length > 0, 'Unlinked contributor account')
  }
  // First validate every author and trailer, including those on earlier commits.
  if (recipientSubmission(author, source)) required.delete(recipientId)
  const accepted = new Set(comments
    .filter(c => c.lastEditedAt === null && c.isMinimized === false && c.body === statement(sha)
      && instant(c.createdAt) > cutoff)
    .map(c => c.author?.id))
  return [...required].filter(id => !accepted.has(id)).length
}

const fields = {
  commits: 'commits(first: 100, after: $after) { totalCount pageInfo { hasNextPage endCursor } nodes { commit { oid message authors(first: 100) { totalCount nodes { user { id } } } } } }',
  comments: 'comments(first: 100, after: $after) { totalCount pageInfo { hasNextPage endCursor } nodes { id body createdAt lastEditedAt isMinimized author { ... on User { id } } } }',
  open: 'pullRequests(first: 100, after: $after, states: [OPEN]) { totalCount pageInfo { hasNextPage endCursor } nodes { number headRefOid } }',
}

// Each page is bound to the same live PR and head. Check for gaps or repeats
// rather than silently accepting a partial page during concurrent changes.
async function inspectRevision(graphql, sha, readActivity) {
  let author, snapshot, branch, openedAt
  async function currentRevision() {
    return revision(await readActivity(branch.repository, branch.ref), branch.ref, sha)
  }
  async function read(kind) {
    const open = kind === 'open'
    const query = `query($owner: String!, $repo: String!, $number: Int!, $after: String) {
      repository(owner: $owner, name: $repo) {
        id owner { id }
        ${open ? fields.open : ''}
        pullRequest(number: $number) {
          id number state createdAt updatedAt baseRefName headRefOid headRefName
          headRepository { id nameWithOwner }
          author { ... on User { id } }
          ${open ? '' : fields[kind]}
        }
      }
    }`
    let after = null, count, number
    const items = new Map()
    do {
      const { repository } = await graphql(query, after)
      const pr = repository.pullRequest
      number ??= pr.number
      requireEvidence(pr.number === number)
      requireEvidence(pr.state === 'OPEN' && pr.headRefOid === sha, 'PR closed or head changed')
      const repositoryName = pr.headRepository?.nameWithOwner
      requireEvidence(pr.id && pr.headRepository?.id && typeof repositoryName === 'string'
        && /^[A-Za-z0-9-]+\/[A-Za-z0-9_][A-Za-z0-9_.-]*$/.test(repositoryName)
        && typeof pr.headRefName === 'string' && pr.headRefName.length > 0)
      instant(pr.createdAt)
      instant(pr.updatedAt)
      const source = { project: repository.id, owner: repository.owner?.id,
        headProject: pr.headRepository.id, base: pr.baseRefName }
      const identity = JSON.stringify([pr.id, source, repositoryName,
        pr.headRefName, pr.createdAt, pr.updatedAt])
      snapshot ??= identity
      requireEvidence(snapshot === identity, 'PR changed during verification')
      branch ??= { source, repository: repositoryName, ref: 'refs/heads/' + pr.headRefName }
      openedAt ??= pr.createdAt
      author ??= pr.author
      requireEvidence(author?.id && author.id === pr.author?.id, 'Cannot verify PR author')
      const page = open ? repository.pullRequests : pr[kind]
      count ??= page.totalCount
      requireEvidence(page.totalCount === count && Array.isArray(page.nodes))
      for (const item of page.nodes) {
        const id = open ? item.number : kind === 'commits' ? item.commit.oid : item.id
        requireEvidence(id && !items.has(id))
        items.set(id, item)
      }
      if (!page.pageInfo.hasNextPage) break
      requireEvidence(page.pageInfo.endCursor && page.pageInfo.endCursor !== after && items.size < count)
      after = page.pageInfo.endCursor
    } while (true)
    requireEvidence(items.size === count)
    if (open) requireEvidence(items.get(number)?.headRefOid === sha, 'Missing open PR')
    return [...items.values()]
  }
  const commits = await read('commits')
  // Query the actual source branch, even when the PR comes from a fork.
  // A force-push back to a previous SHA creates a different activity.
  const before = await currentRevision()
  const comments = await read('comments')
  // Commit statuses are shared across PRs, while consent is PR-specific.
  const open = await read('open')
  requireEvidence(open.filter(p => p.headRefOid === sha).length === 1, 'Ambiguous PR head')
  const after = await currentRevision()
  requireEvidence(before.id === after.id && before.at === after.at && before.actor === after.actor,
    'Branch changed during verification')
  const missing = verify(sha, author, commits, comments, openedAt, after.at, { ...branch.source, actor: after.actor })
  return { missing, branch }
}

export async function inspect(graphql, sha, readActivity) {
  return (await inspectRevision(graphql, sha, readActivity)).missing
}

export async function run(env = process.env, request = fetch) {
  const { GH_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID, PR_NUMBER, HEAD_SHA } = env
  const [owner, repo] = GITHUB_REPOSITORY.split('/')
  const number = Number(PR_NUMBER)
  requireEvidence(Number.isSafeInteger(number) && number > 0 && /^[0-9a-f]{40}$/.test(HEAD_SHA))
  async function post(path, body) {
    const response = await request('https://api.github.com/' + path, {
      method: 'POST', redirect: 'error', signal: AbortSignal.timeout(30000),
      headers: { Authorization: 'Bearer ' + GH_TOKEN, 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    requireEvidence(response.ok)
    const result = await response.json()
    requireEvidence(!result.errors)
    return result
  }
  const graphql = async (query, after) =>
    (await post('graphql', { query, variables: { owner, repo, number, after } })).data
  async function readActivity(repository, ref) {
    const params = new URLSearchParams({ ref, direction: 'desc', per_page: '1' })
    const headers = { Accept: 'application/vnd.github+json', 'Cache-Control': 'no-cache' }
    // Do not pass repository credentials for a contributor's fork.
    if (repository.toLowerCase() === GITHUB_REPOSITORY.toLowerCase()) headers.Authorization = 'Bearer ' + GH_TOKEN
    const res = await request('https://api.github.com/repos/' + repository + '/activity?' + params, {
      method: 'GET', headers, redirect: 'error', signal: AbortSignal.timeout(30000),
    })
    requireEvidence(res.ok)
    return res.json()
  }
  let sourceStatus
  let state = 'error', description = 'Insufficient or changed evidence. Check identities, branch activity and API access.'
  try {
    const { missing, branch } = await inspectRevision(graphql, HEAD_SHA, readActivity)
    // Use the same stable, unique PR and verified live revision as the CLA check.
    // A fork named develop must never qualify. Other targets cannot grant this status.
    if (branch.source.base === 'main') {
      const allowed = branch.source.project === projectId && branch.source.headProject === projectId
        && branch.repository.toLowerCase() === GITHUB_REPOSITORY.toLowerCase()
        && branch.ref === 'refs/heads/develop'
      sourceStatus = {
        context: 'Release / develop',
        state: allowed ? 'success' : 'failure',
        description: allowed ? 'Verified the upstream develop revision.' : 'Open a PR from this repository’s develop branch to main.',
      }
    }
    state = missing ? 'failure' : 'success'
    description = missing ? `Missing ${missing} current CLA acceptance(s). See CONTRIBUTING.md.` : 'CLA v1.2 requirements met for this head.'
  } catch {
    // Never print GitHub responses, commit messages, comment bodies or author details.
  }
  // Publish the source verdict before releasing the pending CLA status.
  const endpoint = 'repos/' + GITHUB_REPOSITORY + '/statuses/' + HEAD_SHA
  if (sourceStatus) await post(endpoint, sourceStatus)
  await post(endpoint, {
    context, state, description,
    target_url: `https://github.com/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}`,
  })
  if (state === 'success' && sourceStatus?.state === 'failure') return sourceStatus
  return { state, description }
}
