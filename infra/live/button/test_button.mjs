// node --test test_button.mjs — AWS와 디스코드 없이 켜기, 끄기, 물어보기, 자동으로 끄기를 확인해요.
import assert from 'node:assert/strict'
import { generateKeyPairSync, sign } from 'node:crypto'
import { beforeEach, test } from 'node:test'

const { publicKey, privateKey } = generateKeyPairSync('ed25519')
Object.assign(process.env, {
  PUBLIC_KEY: Buffer.from(publicKey.export({ format: 'jwk' }).x, 'base64url').toString('hex'),
  CHANNEL: '100', SUBNETS: 'b,a,c',
})
const { ANSWER, KEEP, handler, io, panel } = await import('./index.mjs')

let now, servers, runs, full, later, message, dms, closed, posts, erased, whispers, asks, main
const find = (id) => servers.find((s) => s.id === id)
const tagsOf = (input) => Object.fromEntries(input.TagSpecifications[0].Tags.map((t) => [t.Key, t.Value]))
beforeEach(() => {
  now = 1_800_000_000; main = { id: 'i-main', state: 'running', since: now - 9999 }; servers = []; full = []; dms = []; closed = false; [runs, later, posts, erased, whispers, asks] = [[], [], [], [], [], []]
  message = { id: '200', embeds: [{ title: '🎥 라이브 서버' }], ...panel([], main, { live: false, main: true }) }
  io.now = () => now
  io.wait = async () => { // 기다리면 주소가 정해지고, 꺼지던 서버는 다 꺼져요
    for (const s of servers) if (s.state === 'stopping') s.state = 'stopped'
    for (const s of servers) s.ip = '1.2.3.4'
  }
  io.servers = async () => structuredClone(servers)
  io.main = async () => ({ ...main })
  io.start = async (id) => {
    if (id === 'i-main') return void (main.state = 'pending')
    if (full.length) throw Object.assign(new Error(), { name: 'InsufficientInstanceCapacity' })
    Object.assign(find(id), { state: 'running', since: now })
  }
  io.stop = async (id) => { (id === 'i-main' ? main : find(id)).state = 'stopping' }
  io.run = async (input) => {
    runs.push(input)
    if (full.includes(input.SubnetId)) throw Object.assign(new Error(), { name: 'InsufficientInstanceCapacity' })
    servers.push({ id: 'i-gpu', state: 'running', since: now, tags: tagsOf(input) })
  }
  io.tag = async (id, tags) => { for (const k in tags) find(id).tags[k] = String(tags[k]) }
  io.later = async (event) => { later.push(event) }
  io.hook = async () => '/webhooks/55/secret'
  io.discord = async (method, path, body) => {
    if (path === '/webhooks/55/secret/messages/200') {
      if (method === 'GET') return structuredClone(message)
      assert.ok(!body.embeds || main.state.startsWith('stop')) // 메인 서버가 켜져 있으면 카드는 상태 기록기의 것이에요
      return void Object.assign(message, body)
    }
    if (path === '/webhooks/1/secret') return void (whispers.push(body.content), asks.push(body.components))
    if (path === '/webhooks/1/secret/messages/@original') return void whispers.push(body.content)
    if (path === '/channels/100/messages?limit=100') return [
      { id: '9', author: { username: '오디비아 현황' } }, // 사람이 이름만 같게 쓴 글
      { id: '8', webhook_id: '55', author: { username: '오디비아' } }, // 장애 알림
      { id: '200', webhook_id: '55', author: { username: '오디비아 현황' } },
    ]
    if (path === '/users/@me/channels') {
      if (closed) throw new Error('403')
      return { id: `dm${body.recipient_id}` }
    }
    if (path.startsWith('/channels/dm')) return void dms.push({ to: path.match(/dm(\d+)/)[1], ...body })
    if (method === 'POST') { posts.push(body); return { id: '300' } }
    assert.equal(method, 'DELETE')
    erased.push(path)
  }
})

const request = (body, key = privateKey) => {
  const text = JSON.stringify(body)
  const signature = sign(null, Buffer.from('123' + text), key).toString('hex')
  return { requestContext: {}, headers: { 'x-signature-ed25519': signature, 'x-signature-timestamp': '123' }, body: text }
}
const click = (custom_id, user = '7', id = '200') => request({
  type: 3, channel_id: '100', data: { custom_id }, member: { nick: null, user: { id: user, username: 'hs', global_name: `혜성🎬${user}` } },
  message: { id, edited_timestamp: null }, application_id: '1', token: 'secret',
})
const press = async (...args) => {
  assert.deepEqual(JSON.parse((await handler(click(...args))).body), { type: 6 })
  await handler(later.pop())
}
const [MAIN, GPU] = [0, 1]
const label = (line) => message.components[line].components[0].label
const noOff = () => message.components[GPU].components[2].disabled
const pass = async (seconds) => { now += seconds; await handler({}) }

test('디스코드가 보내지 않은 요청은 거절해요', async () => {
  const other = generateKeyPairSync('ed25519').privateKey
  assert.equal((await handler(request({ type: 1 }, other))).statusCode, 401)
  assert.equal((await handler({ requestContext: {}, headers: {}, body: '{"type":1}' })).statusCode, 401)
  // 서명 없이 안쪽 일을 시키려는 요청
  assert.equal((await handler({ requestContext: {}, headers: {}, press: { id: 'on:gpu' } })).statusCode, 401)
  const changed = { ...click('off:gpu'), body: click('on:gpu').body }
  assert.equal((await handler(changed)).statusCode, 401)
  assert.deepEqual(JSON.parse((await handler(request({ type: 1 }))).body), { type: 1 })
  assert.equal(later.length, 0)
})

test('채널에는 켠 사람만 보이고, 자세한 내용은 켠 사람의 DM으로만 가요', async () => {
  await press('on:gpu', '7')
  assert.equal(runs[0].LaunchTemplate.LaunchTemplateName, 'audivia-live-gpu')
  assert.equal(label(GPU), '🟢 라이브 서버 켜짐 (켠 사람: 혜성7)')
  assert.equal(noOff(), false)
  assert.equal(message.content, `🟢 메인 서버 켜짐 · 1시간에 약 $0.05\n${label(GPU)} · 켠 지 0분, 총 $0.01 미만`)
  assert.equal(dms[0].to, '7')
  assert.match(dms[0].content, /^<@7> .*실행했습니다/)
  assert.match(dms[0].embeds[0].title, /라이브 서버를 실행했습니다/)
  assert.match(JSON.stringify(dms[0].embeds), /1\.2\.3\.4/)
  assert.doesNotMatch(JSON.stringify([message, posts]), /1\.2\.3\.4/)
  await press('off:gpu', '8')
  assert.equal(servers[0].state, 'stopped')
  assert.equal(dms[1].to, '7')
  assert.match(dms[1].content, /껐습니다. 끈 사람: <@8>/)
  assert.equal(label(GPU), '⚫ 라이브 서버 꺼짐')
  assert.equal(noOff(), true)
})

test('꺼진 메인 서버를 켜요', async () => {
  await press('on:main', '7')
  assert.match(dms[0].content, /이미 서버가 열려 있는 상태입니다. \(메인 서버\)/)
  assert.equal(main.state, 'running')
  main.state = 'stopping'
  await press('on:main', '7')
  assert.match(whispers[0], /꺼지는 중/)
  main.state = 'stopped'
  await handler({})
  assert.match(message.content, /^🔴 메인 서버 꺼짐 \(홈페이지 멈춤\)\n/)
  await press('on:main', '7')
  assert.equal(label(MAIN), '🟠 메인 서버 켜지는 중')
  assert.match(dms[1].content, /메인 서버를 켰습니다/)
})

test('옛 메시지의 일반 서버 버튼은 아무 일도 하지 않아요', async () => {
  for (const id of ['on:small', 'off:small']) await press(id)
  assert.deepEqual([runs.length, main.state], [0, 'running'])
})

test('이미 켜져 있으면 누른 사람에게 DM으로 알려요', async () => {
  await press('on:gpu', '7')
  await press('on:gpu', '9')
  assert.equal(runs.length, 1)
  assert.equal(dms.at(-1).to, '9')
  assert.match(dms.at(-1).content, /^<@9> 이미 서버가 열려 있는 상태입니다. \(라이브 서버, 켠 사람: <@7>\)/)
  assert.equal(whispers.length, 0)
  closed = true // DM을 막아 뒀으면 채널에서 그 사람에게만 보여요
  await press('on:gpu', '9')
  assert.match(whispers[0], /이미 서버가 열려 있는/)
})

test('끈 직후에 다시 켜면 기다리라고 해요', async () => {
  await press('on:gpu')
  find('i-gpu').state = 'stopping'
  await press('on:gpu')
  assert.match(whispers[0], /꺼지는 중/)
  assert.equal(runs.length, 1)
})

test('DM을 막아 둬도 서버는 켜지고 꺼져요', async () => {
  closed = true
  await press('on:gpu', '8')
  assert.equal(label(GPU), '🟢 라이브 서버 켜짐 (켠 사람: 혜성8)')
  await press('off:gpu', '8')
  assert.equal(servers[0].state, 'stopped')
  assert.equal(whispers.length, 0)
})

test('자리가 없으면 다음 구역에서 켜고, 모두 없으면 알려요', async () => {
  full = ['b']
  await press('on:gpu')
  assert.deepEqual(runs.map((r) => r.SubnetId), ['b', 'a'])
  servers = []; full = ['b', 'a', 'c']
  await press('on:gpu')
  assert.match(whispers[0], /자리가 없어서/)
})

test('동시에 눌러도 한 대만 켜요', async () => {
  await handler(click('on:gpu', '7')); await handler(click('on:gpu', '8'))
  await handler(later.shift())
  const list = io.servers
  let first = true // 두 번째가 볼 때 첫 번째 서버가 아직 목록에 없는 경우
  io.servers = async () => (first ? ((first = false), []) : list())
  io.run = async (input) => {
    assert.equal(input.ClientToken, runs[0].ClientToken)
    throw Object.assign(new Error(), { name: 'IdempotentParameterMismatch' })
  }
  await handler(later.shift())
  assert.equal(dms.at(-1).to, '8')
  assert.match(dms.at(-1).content, /이미 서버가 열려 있는/)
})

test('3시간마다 묻고, 계속 켜 두면 3시간 뒤에 다시 물어요', async () => {
  await press('on:gpu', '7')
  await pass(KEEP - 60)
  assert.equal(posts.length, 0)
  await pass(60)
  assert.match(posts[0].content, /^<@7> .*3시간째/)
  assert.deepEqual(posts[0].allowed_mentions, { users: ['7'] })
  await pass(60)
  assert.equal(posts.length, 1) // 한 번만 물어요
  await pass(ANSWER - 120)
  await press('keep', '9', '300')
  assert.match(dms.at(-1).content, /^<@7> ✅ <@9> 님이 계속 켜 두기로/)
  assert.deepEqual(erased, ['/channels/100/messages/300'])
  await pass(KEEP - 60)
  assert.equal(servers[0].state, 'running')
  assert.equal(posts.length, 1)
  await pass(60)
  assert.equal(posts.length, 2)
})

test('20분 동안 답이 없으면 꺼요', async () => {
  await press('on:gpu')
  await pass(KEEP + 300) // 늦게 물어도 답할 시간은 20분이에요
  await pass(ANSWER - 60)
  assert.equal(servers[0].state, 'running')
  await pass(60)
  assert.equal(servers[0].state, 'stopped')
  assert.match(dms.at(-1).content, /답이 없어서 자동으로 껐어요/)
  assert.deepEqual(erased, ['/channels/100/messages/300'])
  await press('keep', '7', '300')
  assert.match(whispers[0], /이미 끝난 질문/)
})

test('명령으로 켠 서버에는 묻지 않아요', async () => {
  servers = [{ id: 'i-9', state: 'running', ip: '1.2.3.4', since: now, tags: { Name: 'audivia-live' } }]
  await pass(KEEP * 2)
  assert.equal(posts.length, 0)
  assert.match(label(GPU), /명령으로 켬/)
})

test('실패하면 누른 사람에게 알려요', async () => {
  io.run = async () => { throw Object.assign(new Error('비밀'), { name: 'UnauthorizedOperation' }) }
  await press('on:gpu')
  assert.match(whispers[0], /하지 못했어요.*UnauthorizedOperation/)
  assert.doesNotMatch(whispers[0], /비밀/)
})

test('오래 걸려서 꺼진 서버도 1분을 다 기다리지 않고 이름표가 바뀌어요', async () => {
  servers.push({ id: 'i-gpu', state: 'stopping', since: now, tags: {} })
  const seen = []
  const { wait } = io
  io.wait = async (s) => { seen.push(label(GPU)); await wait(s) }
  await handler({})
  assert.deepEqual([...seen, label(GPU)], ['🟠 라이브 서버 꺼지는 중 (요금 멈춤)', '⚫ 라이브 서버 꺼짐'])
})

const air = (live, main = live) => {
  message.embeds = [live, main].map((n) => ({ fields: [{ name: 'CPU', value: '9%' }, { name: '받는 방송', value: `${n}개` }], title: '🎥 라이브 서버' }))
}

test('방송 중에 끄기를 누르면 누른 사람에게만 한 번 더 물어요', async () => {
  await press('on:gpu', '7')
  air(0, 1) // 카드 하나에만 방송이 보여도 물어요
  await press('off:gpu', '8')
  assert.equal(servers[0].state, 'running')
  assert.match(whispers[0], /방송 중이에요. 라이브 서버를 정말 끌까요/)
  const [{ custom_id }] = asks[0][0].components
  await press(custom_id, '8', '900')
  assert.equal(servers[0].state, 'stopped')
  assert.equal(whispers[1], '서버를 끌게요.')
  assert.match(dms.at(-1).content, /끈 사람: <@8>/)
  await press('on:gpu', '7')
  air(0) // 방송이 없으면 바로 꺼요
  await press('off:gpu', '8')
  assert.equal(servers[0].state, 'stopped')
})

test('답이 없는 라이브 서버는 방송 중에도 묻지 않고 꺼요', async () => {
  await press('on:gpu')
  air(1)
  await pass(KEEP)
  await pass(ANSWER)
  assert.equal(servers[0].state, 'stopped')
})

test('켠 시간과 방송한 시간으로 총액을 보여 줘요', async () => {
  await press('on:gpu', '7')
  await pass(3600)
  assert.match(message.content, /켠 지 1시간 0분, 총 약 \$0\.66$/)
  air(2)
  for (let i = 0; i < 60; i++) await pass(60)
  assert.match(message.content, /2시간 0분, 총 약 \$1\.40$/) // 2 x 0.6614 + 방송 2개 1시간 0.08
  air(0)
  await press('off:gpu', '7')
  assert.match(dms.at(-1).content, /껐습니다.*\n켠 지 2시간 0분, 총 약 \$1\.40$/)
})

test('현황 메시지가 없어도 답이 없는 라이브 서버는 꺼요', async () => {
  await press('on:gpu')
  const { discord } = io
  io.discord = async (method, path, body) => {
    if (path.startsWith('/webhooks/55/')) throw new Error('404')
    return discord(method, path, body)
  }
  await assert.rejects(pass(KEEP)) // 버튼은 못 고쳐도 질문은 해요
  assert.equal(posts.length, 1)
  await assert.rejects(pass(ANSWER))
  assert.equal(servers[0].state, 'stopping')
  io.discord = discord
})

test('방송을 받을 수 있을 때까지는 준비 중으로 보여요', async () => {
  message.embeds = [{ title: '⚫ 라이브 서버 (꺼짐)' }]
  await press('on:gpu', '7')
  assert.equal(label(GPU), '🟠 라이브 서버 준비 중 (켠 사람: 혜성7)')
  assert.equal(noOff(), false)
  let waits = 0 // 1분을 다 기다리지 않고 신호가 오면 바로 바꿔요
  io.wait = async () => { if (++waits === 3) message.embeds = [{ title: '🎥 라이브 서버' }] }
  await pass(60)
  assert.equal(waits, 3)
  assert.equal(label(GPU), '🟢 라이브 서버 켜짐 (켠 사람: 혜성7)')
  message.embeds = [{ title: '⚫ 라이브 서버 (꺼짐)' }]
  await pass(600)
  assert.equal(label(GPU), '🔴 라이브 서버 신호 없음 (켠 사람: 혜성7)')
})

test('메인 서버 끄기는 항상 한 번 더 묻고, 꺼지면 카드도 꺼짐으로 바꿔요', async () => {
  const [live, total] = [{ title: '🎥 라이브 서버' }, { title: '📊 오디비아 전체' }]
  message.embeds = [live, { title: '🖥️ 메인 서버', fields: [] }, total]
  await press('off:main', '8')
  assert.equal(main.state, 'running')
  assert.match(whispers[0], /홈페이지.*정말 끌까요/)
  io.wait = async () => { main.state = 'stopped' }
  await press(asks[0][0].components[0].custom_id, '8', '900')
  assert.equal(label(MAIN), '🔴 메인 서버 꺼짐 (홈페이지 멈춤)')
  assert.deepEqual([message.embeds[0], message.embeds[2]], [live, total])
  assert.equal(message.embeds[1].title, '⚫ 메인 서버 (꺼짐)')
  assert.match(message.embeds[1].description, /끈 사람: <@8>/)
  assert.match(dms.at(-1).content, /메인 서버를 껐습니다/)
  await press('sure:main', '9', '900') // 이미 꺼졌으면 아무 일도 없어요
  assert.match(whispers.at(-1), /켜져 있지 않아요/)
  await press('on:main', '7')
  io.wait = async () => {}
  main = { ...main, state: 'running', since: now }
  await pass(60)
  assert.equal(label(MAIN), '🟠 메인 서버 준비 중') // 기록기가 카드를 다시 그릴 때까지
  message.embeds[1] = { title: '🖥️ 메인 서버' }
  await pass(60)
  assert.equal(label(MAIN), '🟢 메인 서버 켜짐')
})

test('껐다 켜면 같은 서버를 쓰고, 기한과 요금은 새로 세요', async () => {
  await press('on:gpu', '7')
  air(1)
  await pass(KEEP) // 질문을 띄운 채로 꺼요
  air(0)
  await press('off:gpu', '7')
  now += 24 * 3600
  await press('on:gpu', '8')
  assert.deepEqual([runs.length, servers.length, servers[0].state], [1, 1, 'running'])
  assert.equal(label(GPU), '🟢 라이브 서버 켜짐 (켠 사람: 혜성8)')
  assert.match(message.content, /켠 지 0분, 총 \$0\.01 미만$/)
  await pass(KEEP - 60)
  assert.equal(posts.length, 1) // 어제 띄운 것뿐이에요
  await pass(60)
  assert.equal(posts.length, 2)
  await press('off:gpu', '8')
  full = ['b']
  await press('on:gpu', '8')
  assert.match(whispers.at(-1), /GPU 자리가 없어서/)
  assert.equal(servers.length, 1)
})
