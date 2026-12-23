import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { context, inspect, run, statement, verify } from './cla.mjs'

const head = 'a'.repeat(40), old = 'b'.repeat(40)
const opener = { id: 'opener' }
const opened = '2026-03-08T11:00:00Z', pushed = '2026-03-08T11:00:01Z', signed = '2026-03-08T11:00:02Z'
const change = { id: 101, ref: 'refs/heads/change/one', after: head, timestamp: pushed, activity_type: 'push' }
const activity = async () => [change]
const commit = (oid, ...users) => ({ commit: {
  oid,
  message: 'Change' + users.slice(1).map(() => '\nCo-authored-by: Example <example.invalid>').join(''),
  authors: { totalCount: users.length, nodes: users.map(id => ({ user: id ? { id } : null })) },
} })
const commits = [commit(old, 'first'), commit(head, 'second', 'joint')]
const comment = id => ({ id: 'comment-' + id, author: { id }, createdAt: signed, body: statement(head), lastEditedAt: null, isMinimized: false })
const comments = ['opener', 'first', 'second', 'joint'].map(comment)
const missing = values => verify(head, opener, commits, values, opened, pushed)

test('all contributors accept the current head, including earlier authors', () => {
  assert.equal(missing(comments), 0)
  assert.equal(verify(head, opener, [commit(head, 'opener')], [comment('opener')], opened, pushed), 0)
})

for (const absent of comments) {
  test('deleted or missing consent by ' + absent.author.id, () => {
    assert.equal(missing([...comments.filter(c => c !== absent), comment('someone-else')]), 1)
  })
}

for (const [name, change] of Object.entries({
  edited: { lastEditedAt: '2026-01-01T00:00:00Z' }, minimized: { isMinimized: true },
  anonymous: { author: null }, bot: { author: {} },
  stale: { body: statement(old) }, short: { body: statement('aaaaaaa') },
  quote: { body: '> ' + statement(head) }, suffix: { body: statement(head) + '\nextra' },
  version: { body: statement(head).replace('v1.2', 'v1.1') },
})) {
  test(name + ' cannot count', () => assert.equal(missing([{ ...comments[0], ...change }, ...comments.slice(1)]), 1))
}

test('a new head invalidates every old acceptance and includes new authors', () => {
  const next = 'c'.repeat(40)
  assert.equal(verify(next, opener, [...commits, commit(next, 'third')], comments, opened, pushed), 5)
})

test('unlinked authors, unknown opener and truncated or malformed author lists block verification', () => {
  assert.throws(() => verify(head, null, commits, comments, opened, pushed))
  for (const row of [commit(head, null), commit(head, 'first', null)]) {
    assert.throws(() => verify(head, opener, [row], comments, opened, pushed))
  }
  const row = commit(head, 'first', 'joint')
  row.commit.authors.nodes.pop()
  assert.throws(() => verify(head, opener, [row], comments, opened, pushed))
  row.commit.authors.totalCount = 1
  assert.throws(() => verify(head, opener, [row], comments, opened, pushed))
  assert.throws(() => verify(head, opener, [commits[0]], comments, opened, pushed))
})

function fixture(modify = () => {}) {
  return async (query, cursor) => {
    const kind = query.includes('pullRequests(') ? 'open' : query.includes('comments(') ? 'comments' : 'commits'
    const values = { open: [{ number: 1, headRefOid: head }], commits, comments }[kind]
    const pr = { id: 'PR1', number: 1, author: opener, state: 'OPEN', headRefOid: head,
      headRefName: 'change/one', headRepository: { id: 'R1', nameWithOwner: 'demo/project' },
      createdAt: opened, updatedAt: signed }
    const page = {
      nodes: values.slice(Number(cursor), Number(cursor) + 2), totalCount: values.length,
      pageInfo: { hasNextPage: !cursor && values.length > 2, endCursor: '2' },
    }
    modify(kind, pr, page)
    const repository = { pullRequest: pr }
    if (kind === 'open') repository.pullRequests = page
    else pr[kind] = page
    return { repository }
  }
}

test('reads all pages and checks live head again before success', async () => {
  assert.equal(await inspect(fixture(), head, activity), 0)
  await assert.rejects(inspect(fixture((kind, pr) => { if (kind === 'open') pr.headRefOid = old }), head, activity))
  await assert.rejects(inspect(fixture((kind, pr) => { pr.state = 'CLOSED' }), head, activity))
  await assert.rejects(inspect(fixture((kind, pr, page) => { page.totalCount++ }), head, activity))
  await assert.rejects(inspect(fixture((kind, pr, page) => {
    if (kind === 'open') {
      page.nodes.push({ number: 2, headRefOid: head })
      page.totalCount++
    }
  }), head, activity))
  await assert.rejects(inspect(async () => { throw new Error('API unavailable') }, head, activity))
})

test('workflow and contributor instructions use one consent contract', () => {
  const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
  const workflow = read('./workflows/cla.yml')
  assert.ok(workflow.includes('context=' + context))
  assert.match(workflow, /types: \[created, edited, deleted\]/)
  assert.doesNotMatch(workflow, /\buses:|pull_request\.head|comment\.body/)
  for (const path of ['./pull_request_template.md', '../CONTRIBUTING.md', '../CLA.md']) {
    assert.ok(read(path).includes(statement('FULL_COMMIT_SHA')))
  }
})

for (const expected of ['success', 'failure', 'error']) {
  test('publishes ' + expected + ' to the live SHA with no PR content in status', async () => {
    const env = { GH_TOKEN: 'fake-test', GITHUB_REPOSITORY: 'demo/project', GITHUB_RUN_ID: '10', PR_NUMBER: '1', HEAD_SHA: head }
    const read = fixture((kind, pr, page) => {
      if (expected === 'failure' && kind === 'comments' && page.nodes[0].author.id === 'opener') {
        page.nodes[0] = comment('unrelated')
      }
    })
    const writes = []
    const result = await run(env, async (url, options) => {
      if (options.method === 'GET') {
        assert.equal(options.headers.Authorization, 'Bearer fake-test')
        assert.equal(url, 'https://api.github.com/repos/demo/project/activity?ref=refs%2Fheads%2Fchange%2Fone&direction=desc&per_page=1')
        return { ok: true, json: activity }
      }
      const body = JSON.parse(options.body)
      if (url === 'https://api.github.com/graphql') {
        if (expected === 'error') return { ok: true, json: async () => ({ errors: [{ message: 'private' }] }) }
        return { ok: true, json: async () => ({ data: await read(body.query, body.variables.after) }) }
      }
      writes.push({ url, body })
      return { ok: true, json: async () => ({}) }
    })
    assert.equal(result.state, expected)
    assert.equal(writes.length, 1)
    assert.equal(writes[0].url, 'https://api.github.com/repos/demo/project/statuses/' + head)
    assert.equal(writes[0].body.state, expected)
    assert.equal(writes[0].body.context, 'CLA / consent')
    assert.doesNotMatch(writes[0].body.description, /private|unrelated|@/)
  })
}

test('A → B → A needs fresh comments from every contributor after the return', async () => {
  const returned = '2026-03-08T11:02:00Z'
  const back = async () => [{ ...change, id: 103, activity_type: 'force_push', timestamp: returned }]
  assert.equal(await inspect(fixture(), head, activity), 0)
  assert.equal(await inspect(fixture(), head, back), 4)
  for (const [at, needed] of [[returned, 4], ['2026-03-08T11:02:01Z', 1]]) {
    const again = fixture((kind, pr, page) => {
      if (kind === 'comments') page.nodes = page.nodes.map(c =>
        c.author.id === 'joint' ? c : { ...c, createdAt: at })
    })
    assert.equal(await inspect(again, head, back), needed)
  }
  assert.equal(verify(head, opener, commits, comments.map(c => ({ ...c, createdAt: '2026-03-08T11:03:00Z' })), opened, returned), 0)
})

test('same-second, premature or undated acceptance cannot establish consent', () => {
  assert.equal(verify(head, opener, commits, comments, signed, pushed), 4)
  assert.equal(verify(head, opener, commits, comments, opened, signed), 4)
  assert.throws(() => missing([{ ...comments[0], createdAt: undefined }, ...comments.slice(1)]))
  assert.throws(() => verify(head, opener, commits, comments))
})

test('absent, malformed, deleted or mismatched source revision prevents success', async () => {
  for (const diff of [{ ref: 'refs/heads/other' }, { after: old }, { id: null }, { timestamp: null },
    { timestamp: '2026-02-31T00:00:00Z' }, { activity_type: 'branch_deletion' }]) {
    await assert.rejects(inspect(fixture(), head, async () => [{ ...change, ...diff }]))
  }
  await assert.rejects(inspect(fixture(), head, async () => []))
  await assert.rejects(inspect(fixture(), head, async () => { throw new Error('activity unavailable') }))
  await assert.rejects(inspect(fixture((kind, pr) => { pr.headRepository = null }), head, activity))
})

test('moving sources and changing comments cannot cross snapshots', async () => {
  let id = 200
  await assert.rejects(inspect(fixture(), head, async () => [{ ...change, id: ++id }]))
  for (const diff of [{ headRefName: 'elsewhere' }, { updatedAt: '2026-03-08T11:04:00Z' },
    { headRepository: { id: 'R2', nameWithOwner: 'demo/project' } }]) {
    await assert.rejects(inspect(fixture((kind, pr) => {
      if (kind === 'open') Object.assign(pr, diff)
    }), head, activity))
  }
})

test('public fork lookup is scoped to its source without forwarding the base token', async () => {
  const env = { GITHUB_REPOSITORY: 'demo/project', GITHUB_RUN_ID: '3', PR_NUMBER: '1', HEAD_SHA: head, GH_TOKEN: 'mock' }
  const reader = fixture((kind, pr) => { pr.headRepository.nameWithOwner = 'fork/copy' })
  let checks = 0
  const result = await run(env, async (url, options) => {
    if (options.method === 'GET') {
      checks++
      assert.ok(url.startsWith('https://api.github.com/repos/fork/copy/activity?'))
      assert.equal(options.headers.Authorization, undefined)
      assert.equal(options.redirect, 'error')
      return { ok: true, json: activity }
    }
    const body = JSON.parse(options.body)
    if (body.query) return { ok: true, json: async () => ({ data: await reader(body.query, body.variables.after) }) }
    return { ok: true, json: async () => ({}) }
  })
  assert.equal(checks, 2)
  assert.equal(result.state, 'success')
})
