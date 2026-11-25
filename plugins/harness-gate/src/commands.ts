// Literal argv only. Separators inside quotes remain part of one argument.
export function* commands(text: string) {
  let args: string[] = [], word = '', quote = '', started = false
  function finish() {
    if (started) args.push(word)
    word = ''
    started = false
  }
  for (let i = 0; i < text.length; i++) {
    const c = text[i], n = text[i + 1]
    if (quote !== "'" && (c === '\\' || c === '\x60')) {
      if (n === '\n' || (n === '\r' && text[i + 2] === '\n')) {
        i += n === '\r' ? 2 : 1
        continue
      }
      if (n && (n === '"' || (!quote && /[\s';|&#]/.test(n)))) {
        word += n
        started = true
        i++
        continue
      }
    }
    if (quote) {
      if (c === quote) quote = ''
      else word += c
    } else if (c === "'" || c === '"') {
      quote = c
      started = true
    } else if (c === '#' && !started) {
      while (i + 1 < text.length && text[i + 1] !== '\n') i++
    } else if (/\s|[;&|]/.test(c)) {
      finish()
      if (/[\n;&|]/.test(c) && args.length) {
        yield args
        args = []
      }
    } else {
      word += c
      started = true
    }
  }
  finish()
  if (args.length) yield args
}

function repoName(name?: string) {
  return name && /^[\w.-]+$/.test(name) && name !== '.' && name !== '..' ? name.toLowerCase() : undefined
}
export function teamUrl(url: string) {
  const m = /^(?:(?:https?|git|ssh|git\+ssh|ssh\+git):\/\/(?:[^/@\s]+@)?github\.com(?::\d+)?\/|(?:[\w.-]+@)?github\.com:)data-satanism\/([\w.-]+)\/?$/i.exec(url)
  return repoName(m?.[1].replace(/\.git$/i, ''))
}
export const sha = (s: string) => /^(?:[\da-f]{40}|[\da-f]{64})$/i.test(s) && !/^0+$/.test(s)

export function publication(words: string[]) {
  const [exe, ...args] = words
  if (exe === 'git' && args.shift() === 'push') {
    const flags = args.filter(a => a.startsWith('-'))
    const [dest, ...refs] = args.filter(a => !a.startsWith('-'))
    if (!dest) return
    return { kind: 'push', repo: teamUrl(dest), dest, refs,
      valid: flags.every(f => ['-u','--set-upstream','--force','-f','--'].includes(f)) && refs.length > 0 }
  }
  if (exe !== 'gh') return
  const pos: string[] = [], repos: string[] = [], matches: string[] = []
  let valid = true, head = false
  const values = ['--repo','-R','--head','-H','--base','-B','--title','-t','--body','-b','--match-head-commit']
  for (let i = 0; i < args.length; i++) {
    const [flag] = args[i].split('=')
    if (values.includes(flag)) {
      const v = args[i].includes('=') ? args[i].slice(flag.length + 1) : args[++i]
      if (!v) valid = false
      if (flag === '--repo' || flag === '-R') repos.push(v || '')
      if (flag === '--match-head-commit') matches.push(v || '')
      if (flag === '--head' || flag === '-H') head = true
    } else if (args[i].startsWith('-')) {
      if (!['--draft','--fill','--merge','--squash','--rebase','--delete-branch'].includes(args[i])) valid = false
    } else pos.push(args[i])
  }
  const [pr, kind, ...targets] = pos
  if (pr !== 'pr' || !['create','merge'].includes(kind)) return
  const destinations = repos.map(r => repoName(/^(?:github\.com\/)?data-satanism\/([\w.-]+)$/i.exec(r)?.[1]))
  if (kind === 'merge') for (const t of targets) {
    if (!/^\d+$/.test(t)) destinations.push(repoName(/^https:\/\/github\.com\/data-satanism\/([\w.-]+)\/pull\/\d+\/?$/i.exec(t)?.[1]))
  }
  const repo = destinations.find(Boolean)
  if (!repo) return
  valid &&= destinations.every(r => r === repo) && repos.length <= 1 && !head
  if (kind === 'merge') valid &&= targets.length <= 1 && matches.length === 1 && sha(matches[0])
  else valid &&= !targets.length && !matches.length
  return { kind, repo, valid, match: matches[0] }
}
