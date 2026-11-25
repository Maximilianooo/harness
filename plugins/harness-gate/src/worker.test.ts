import { assert, mockHost, mountWorker, test } from 'orca/testing'
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { execFileSync } from 'node:child_process'
import * as main from './worker'

const root = mkdtempSync(join(tmpdir(), 'orca-gate-'))
const other = join(root,'other')
const git = (...args: string[]) => execFileSync('git',['-C', root,'-c','core.hooksPath='+join(root,'no-hooks'),...args],{
  encoding:'utf8',windowsHide:true,env:{...process.env,GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:join(root,'no-config')}
}).trim()
const team = 'https://github.com/data-satanism/demo'
const message = 'Публикация в командный репо требует одобрения владельца'
const personal = 'https://github.com/Maximilianooo/demo'
const send = (text: string) => ({ terminalId: 't', text, enter: true, inputKind: 'driving' as const })
process.on('exit', () => rmSync(root,{recursive:true,force:true}))
git('init','-q','-b','main')
const tree = git('write-tree')
function commit(subject: string) {
  return git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit-tree',tree,'-m',subject)
}
const head = commit('approved'), stale = commit('other')
git('update-ref','refs/heads/main',head)
git('update-ref','refs/heads/topic',stale)
git('update-ref','refs/heads/dupe',head)
git('update-ref','refs/tags/dupe',stale)
git('remote','add','origin',personal)
git('remote','add','publish',personal)
git('config','remote.publish.pushurl',team)
git('remote','add','mixed',personal)
git('config','--add','remote.mixed.pushurl',team)
git('config','--add','remote.mixed.pushurl',personal)
git('worktree','add','-q','--detach',other,head)
const dir = join(root,'.harness-orca','approvals')
mkdirSync(dir,{recursive:true})
function marker(repo: string, content: string) {
  writeFileSync(join(dir,'push-'+repo+'-'+head+'.granted'),content)
}
marker('demo','2026-11-25T10:32:00Z Synthetic test only\n')
marker('bad-date','2026-02-30T10:32:00Z Fixture\n')
marker('bad-reason','2026-02-28T10:32:00Z   \n')

async function mounted(path = root) {
  const host = mockHost({results:{
    'workspace.list': {workspaces:[{id:'ws',hostId:'local',kind:'worktree',path,name:'test',branch:'main'}],truncated:false},
    'terminal.list': {terminals:[{id:'t'}],truncated:false}
  }})
  return mountWorker(main,{host})
}

const cases: [string,string,boolean][] = [
  ['valid-marker','git push '+team+' HEAD',true],
  ['missing-marker','git push '+team+'2 HEAD',false],
  ['foreign-sha','git push '+team+' topic',false],
  ['explicit-ref','git push '+team+' +refs/heads/main:refs/heads/release',true],
  ['multi-ref','git push '+team+' main topic',false],
  ['delete','git push '+team+' :refs/heads/main',false],
  ['implicit-ref','git push '+team,false],
  ['unknown-ref','git push '+team+' nowhere',false],
  ['ambiguous-ref','git push '+team+' dupe',false],
  ['mixed-pushurl','git push mixed main',false],
  ['pushurl','git push publish topic',false],
  ['personal-origin','git push origin topic',true],
  ['personal-explicit','gh pr create -R Maximilianooo/demo',true],
  ['exact-host','git push '+team.replace('github.com','github.com.test')+' topic',true],
  ['exact-owner','git push '+team.replace('satanism','satanisms')+' topic',true],
  ['quoted-prose','printf "%s\\n" "git push '+team+' topic"',true],
  ['multiline','echo ok\ngit push '+team+' topic',false],
  ['continued','git push \\\r\n"'+team+'" topic',false],
  ['create-current','gh -R data-satanism/demo pr create --title "demo" --body ok',true],
  ['create-missing','gh pr create --repo=data-satanism/demo2',false],
  ['create-foreign','gh pr create --head fork:main -R data-satanism/demo',false],
  ['merge-match','gh pr merge --match-head-commit '+head+' 7 -R data-satanism/demo',true],
  ['merge-url','gh pr merge '+team+'/pull/7',false],
  ['merge-short','gh pr merge '+team+'/pull/7 --match-head-commit '+head.slice(0,7),false],
  ['bad-date','git push '+team.replace('demo','bad-date')+' HEAD',false],
  ['bad-reason','git push '+team.replace('demo','bad-reason')+' HEAD',false],
]
for (const [name,text,allow] of cases) test(name,async () => {
  const w = await mounted()
  const event = send(text)
  assert.deepEqual(await w.hooks.fire('terminal.send',event), allow ? {kind:'continue',event} : {kind:'deny',reason:message})
  assert.deepEqual(w.logs,[allow ? 'allow' : 'deny'])
  await w.deactivate()
})
test('foreign-worktree',async () => {
  const w = await mounted(other)
  assert.equal((await w.hooks.fire('terminal.send',send('git push '+team+' HEAD'))).kind,'deny')
})
for (const agent of ['codex', 'opencode']) {
  for (const inputKind of ['driving', 'orchestration', 'launch'] as const) {
    test('terminal-' + agent + '-' + inputKind, async () => {
      const terminalId = 'term_' + agent
      const host = mockHost({results:{
        'workspace.list': {workspaces:[
          {id:'ws-other',hostId:'local',kind:'worktree',path:other,name:'other',branch:null},
          {id:'ws-target',hostId:'local',kind:'worktree',path:root,name:'target',branch:'main'}
        ],truncated:false},
        'terminal.list': ({workspaceId}: {workspaceId:string}) => ({
          terminals:[{id:workspaceId === 'ws-target' ? terminalId : 'term_other'}],truncated:false
        })
      }})
      const w = await mountWorker(main,{host})
      const event = {terminalId,inputKind,text:'git push publish main',enter:true}
      assert.deepEqual(await w.hooks.fire('terminal.send',event),{kind:'continue',event})
      assert.deepEqual(await w.hooks.fire('terminal.send',{...event,text:'git push publish topic'}),
        {kind:'deny',reason:message})
      assert.deepEqual(w.logs,['allow','deny'])
      await w.deactivate()
    })
  }
}
test('unknown-terminal',async () => {
  const w = await mounted()
  assert.equal((await w.hooks.fire('terminal.send',{...send('git push '+team+' HEAD'),terminalId:'missing'})).kind,'deny')
})
test('team-host-timeout',async () => {
  const host = mockHost({results:{'workspace.list':() => { throw Object.assign(Error(),{code:'timeout'}) }}})
  const w = await mountWorker(main,{host})
  assert.equal((await w.hooks.fire('terminal.send',send('git push '+team+' HEAD'))).kind,'deny')
})
test('unresolved-remote',async () => {
  const host = mockHost({results:{'workspace.list':() => { throw Error() }}})
  const w = await mountWorker(main,{host})
  assert.equal((await w.hooks.fire('terminal.send',send('git push origin main'))).kind,'continue')
})
for (const [name,agent,tool,input,expected] of [
  ['claude-deny','claude','Bash',{command:'git push '+team+' topic'},'deny'],
  ['codex-observe','codex','exec_command',{cmd:'git push '+team+' topic'},'observe'],
  ['opencode-observe','opencode','bash',{command:'git push '+team+' topic'},'observe'],
  ['input-type','claude','Bash',{command:42},'skip'],
  ['tool-type','claude','Read',{command:'git push '+team+' topic'},'skip'],
] as const) test(name,async () => {
  const w = await mounted()
  const event = {workspaceId:'ws',agent,tool,input}
  assert.deepEqual(await w.hooks.fire('agent.tool.before',event),
    expected === 'deny' ? {kind:'deny',reason:message} : {kind:'continue',event})
  assert.deepEqual(w.logs,expected === 'skip' ? [] : [expected])
})
