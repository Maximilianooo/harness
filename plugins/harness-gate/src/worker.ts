import type { OrcaWorkerApi } from 'orca/worker'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { open, realpath } from 'node:fs/promises'
import { isAbsolute, join } from 'node:path'
import { commands, publication, sha, teamUrl } from './commands'

const run = promisify(execFile)
const denial = 'Публикация в командный репо требует одобрения владельца'

async function workspace(orca: OrcaWorkerApi, signal: AbortSignal, workspaceId?: string | null, terminalId?: string) {
  const { workspaces } = await orca.host.call('workspace.list', {}, { signal })
  const rows = workspaces.filter(w => w.hostId === 'local' && (!workspaceId || w.id === workspaceId))
  const matches = terminalId ? (await Promise.all(rows.map(async w => {
    const { terminals } = await orca.host.call('terminal.list', { workspaceId: w.id }, { signal })
    return terminals.some(t => t.id === terminalId) ? w : undefined
  }))).filter(Boolean) : workspaceId ? rows : []
  const path = matches.length === 1 && matches[0]?.path
  if (!path || !isAbsolute(path) || /^[/\\]{2}/.test(path)) throw Error()
  return realpath(path)
}

async function approved(root: string, repo: string, id: string) {
  if (!sha(id)) return false
  const path = join(root, '.harness-orca', 'approvals', 'push-' + repo + '-' + id.toLowerCase() + '.granted')
  if (await realpath(path) !== path) return false
  const file = await open(path, 'r')
  try {
    const stat = await file.stat()
    if (!stat.isFile() || stat.size > 1024) return false
    const buffer = Buffer.alloc(1025)
    const { bytesRead } = await file.read(buffer)
    if (bytesRead !== stat.size) return false
    const data = buffer.subarray(0, bytesRead)
    const line = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(data)
    const m = /^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) ([^\r\n]+)(?:\r?\n)?$(?![\s\S])/.exec(line)
    if (!m || m[1].startsWith('0000') || new Date(m[1]).toISOString() !== m[1].replace('Z','.000Z')) return false
    const reason = m[2]
    return reason.trim() === reason && [...reason].length <= 160 && !/[\p{C}\p{Z}]/u.test(reason.replaceAll(' ', ''))
  } finally { await file.close() }
}

export default function activate(orca: OrcaWorkerApi) {
  async function check(text: string, terminal?: string, ws?: string | null, observe = false, override = false) {
    const plans = []
    let changed = override
    for (const words of commands(text)) {
      const p = publication(words)
      if (p) plans.push({ p, changed })
      else if (!['echo','printf','pwd'].includes(words[0])) changed = true
    }
    let scoped = plans.some(({p}) => !!p.repo)
    function finish(ok: boolean) {
      orca.log(observe ? 'observe' : ok ? 'allow' : 'deny')
      if (!observe && !ok) return { deny: denial }
    }
    if (observe || !plans.length) return finish(true)
    const controller = new AbortController()
    let timer
    const timeout = new Promise<boolean>(done => {
      timer = setTimeout(() => { controller.abort(); done(!scoped) }, 1200)
    })
    async function evaluate() {
      const cwd = await workspace(orca, controller.signal, ws, terminal)
      const git = async (...args: string[]) => {
        const { stdout, stderr } = await run('git', ['-c', 'core.warnAmbiguousRefs=true', '-C', cwd, ...args], {
          env: { ...process.env, GIT_ALLOW_PROTOCOL: '', GIT_NO_LAZY_FETCH: '1', GIT_OPTIONAL_LOCKS: '0' },
          timeout: 350, maxBuffer: 65536, windowsHide: true, signal: controller.signal
        })
        if (stderr.trim()) throw Error()
        return stdout.replace(/[\r\n]+$/, '')
      }
      if (await realpath(await git('rev-parse','--show-toplevel')) !== cwd) return !scoped
      for (const {p, changed} of plans) {
        let repo = p.repo
        if (!repo && p.dest && /^[\w][\w.-]*$/.test(p.dest)) {
          let urls: string[]
          try { urls = (await git('remote','get-url','--push','--all',p.dest)).split(/\r?\n/) }
          catch { continue }
          repo = urls.map(teamUrl).find(Boolean)
          if (repo && urls.length !== 1) return false
        }
        if (!repo) continue
        scoped = true
        if (changed || !p.valid) return false
        if (p.kind === 'merge') {
          if (!await approved(cwd, repo, p.match!)) return false
          continue
        }
        if (p.kind === 'create') {
          const branch = await git('symbolic-ref','--quiet','HEAD')
          if (!branch.startsWith('refs/heads/') || !await approved(cwd, repo, await git('rev-parse','--verify',branch))) return false
          continue
        }
        // These configurations can add refs even to an explicit refspec.
        const config = await git('config','--name-only','--list')
        if (config.split(/\r?\n/).some(k => k === 'push.followtags' || k === 'remote.' + p.dest + '.mirror')) return false
        for (const spec of p.refs!) {
          const [src, dst, extra] = spec.replace(/^\+/, '').split(':')
          if (extra !== undefined || (dst !== undefined && !/^[\w][\w./-]*$/.test(dst))) return false
          let id: string
          if (src === 'HEAD' || sha(src) || /^refs\/(?:heads|tags)\/[\w./-]+$/.test(src)) {
            id = await git('rev-parse','--verify','--end-of-options',src)
          } else {
            if (!/^[\w][\w./-]*$/.test(src)) return false
            const refs = (await git('show-ref', '--', src)).split(/\r?\n/)
            if (refs.length !== 1 || !['refs/heads/'+src,'refs/tags/'+src].includes(refs[0].split(' ')[1])) return false
            id = refs[0].split(' ')[0]
          }
          if (!await approved(cwd, repo, id)) return false
        }
      }
      return true
    }
    try { return finish(await Promise.race([evaluate(), timeout])) }
    catch { return finish(!scoped) }
    finally { clearTimeout(timer) }
  }
  orca.hooks.on('terminal.send', e => check(e.text, e.terminalId))
  orca.hooks.on('agent.tool.before', e => {
    const input = e.input
    if (!input || typeof input !== 'object' || Array.isArray(input)) return
    const cmd = e.tool === 'Bash' || e.tool === 'bash' ? input.command :
      e.tool === 'exec_command' ? input.cmd : undefined
    if (typeof cmd === 'string') return check(cmd, e.terminalId, e.workspaceId, e.agent !== 'claude',
      input.workdir !== undefined || input.cwd !== undefined)
  })
}
