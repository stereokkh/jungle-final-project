// 디스코드 버튼으로 GPU 라이브 서버를 메인 서버를 켜고 꺼요. AWS Lambda에서 돌아요. setup-button.sh가 설치해요.
// 켠 사람과 꺼질 시각은 서버의 태그에 적어서, 저장소가 따로 없어도 언제나 실제 상태와 같아요.
import { createHash, createPublicKey, verify } from 'node:crypto'

const { PUBLIC_KEY, CHANNEL, SUBNETS = '' } = process.env
const HOUR = 3600
export const KEEP = 3 * HOUR // 라이브 서버는 이만큼 지나면 계속 켜 둘지 물어요
export const ANSWER = 20 * 60 // 이만큼 답이 없으면 꺼요
const HOURLY = 0.647 + 0.0125 + 0.005 // 서울의 GPU 서버(g4dn.xlarge) + 디스크(100GB) + IP 주소 요금(달러, 2026년 12월)
const PRICE = '$0.66'
const READY = 10 * 60 // 준비는 3분쯤 걸려요. 이만큼 지나도 신호가 없으면 문제로 봐요
// 방송 1개가 1시간 나갈 때 더 드는 돈: S3 요청 $0.03 + 조각을 7일 보관 $0.01(4Mbps)
// shortcut: 데이터 전송은 $0으로 봐요(S3 전용 통로와 CloudFront 정액 요금제). 요금제를 바꾸면 GB당 요금을 더해야 해요.
const AIR = 0.04
const FULL = ['InsufficientInstanceCapacity', 'Unsupported']

const button = (custom_id, label, style, disabled = false) => ({ type: 2, custom_id, label, style, disabled })
const row = (...components) => [{ type: 1, components }]
const seconds = () => Math.floor(Date.now() / 1000)
const at = (time, style = 'f') => `<t:${time}:${style}>` // 디스코드가 보는 사람의 시각으로 바꿔요
const person = (id) => (id ? `<@${id}>` : '명령으로 켠 사람')

async function secret(name) {
  const { SSMClient, GetParameterCommand } = await import('@aws-sdk/client-ssm')
  const input = { Name: `/audivia/${name}`, WithDecryption: true }
  return (await new SSMClient({}).send(new GetParameterCommand(input))).Parameter.Value
}

let ec2, token
async function aws(command, input) {
  const sdk = await import('@aws-sdk/client-ec2')
  ec2 ??= new sdk.EC2Client({})
  return ec2.send(new sdk[command](input))
}

// 바깥과 이야기하는 것만 모았어요. 시험에서는 이것만 바꿔요.
export const io = {
  now: seconds,
  wait: (time) => new Promise((done) => setTimeout(done, time * 1000)),
  async servers() {
    const Filters = [
      { Name: 'tag:Name', Values: ['audivia-live'] },
      { Name: 'instance-type', Values: ['g4dn.xlarge'] },
      { Name: 'instance-state-name', Values: ['pending', 'running', 'stopping', 'stopped'] },
    ]
    const { Reservations } = await aws('DescribeInstancesCommand', { Filters })
    return Reservations.flatMap((r) => r.Instances).map((it) => ({
      id: it.InstanceId, state: it.State.Name, ip: it.PublicIpAddress,
      since: Math.floor(it.LaunchTime.getTime() / 1000), tags: Object.fromEntries(it.Tags.map((t) => [t.Key, t.Value])),
    }))
  },
  async main() {
    const Filters = [
      { Name: 'tag:Name', Values: ['audivia-server'] },
      { Name: 'instance-state-name', Values: ['pending', 'running', 'stopping', 'stopped'] },
    ]
    const it = (await aws('DescribeInstancesCommand', { Filters })).Reservations[0]?.Instances[0]
    return { id: it?.InstanceId, state: it?.State.Name, since: Math.floor((it?.LaunchTime.getTime() ?? 0) / 1000) }
  },
  start: (id) => aws('StartInstancesCommand', { InstanceIds: [id] }),
  stop: (id) => aws('StopInstancesCommand', { InstanceIds: [id] }), // 지우지 않고 멈춰요. 디스크에 있는 것이 남아요
  run: (input) => aws('RunInstancesCommand', input),
  tag: (id, tags) => aws('CreateTagsCommand', { Resources: [id], Tags: tagList(tags) }),
  // 디스코드는 3초 안에 답을 받아야 해서, 오래 걸리는 일은 이 Lambda를 한 번 더 불러서 해요.
  async later(event) {
    const { LambdaClient, InvokeCommand } = await import('@aws-sdk/client-lambda')
    const FunctionName = process.env.AWS_LAMBDA_FUNCTION_NAME
    await new LambdaClient({}).send(new InvokeCommand({ FunctionName, InvocationType: 'Event', Payload: JSON.stringify(event) }))
  },
  // 현황 메시지를 보내는 웹후크: /webhooks/<번호>/<비밀값>
  hook: async () => new URL(await secret('discord-status')).pathname.replace(/^\/api/, ''),
  async discord(method, path, body) {
    token ??= await secret('discord-bot')
    const reply = await fetch(`https://discord.com/api/v10${path}`, {
      method, body: body && JSON.stringify(body), signal: AbortSignal.timeout(10_000),
      headers: { Authorization: `Bot ${token}`, 'Content-Type': 'application/json', 'User-Agent': 'DiscordBot (https://audivia.cloud, 1.0)' },
    })
    // 주소에 비밀값이 들어갈 수 있어서 번호만 남겨요.
    if (!reply.ok) throw new Error(`디스코드가 ${reply.status}로 답했어요: ${method}`)
    return reply.status === 204 ? null : reply.json()
  },
}

const tagList = (tags) => Object.entries(tags).map(([Key, Value]) => ({ Key, Value: String(Value) }))
const messages = `/channels/${CHANNEL}/messages`

const isOn = (server) => ['pending', 'running'].includes(server?.state)
/** 라이브 서버. 한 대를 껐다 켜면서 계속 써요. */
const pick = (servers) => servers.find(isOn) ?? servers[0]

/** 켠 뒤로 든 총액. Aired 태그는 방송한 시간(분)이에요. */
function total({ since, tags }) {
  const cost = ((io.now() - since) / HOUR) * HOURLY + ((tags.Aired || 0) / 60) * AIR
  return cost < 0.01 ? '$0.01 미만' : `약 $${cost.toFixed(2)}`
}

function spent(server) {
  const minutes = Math.floor((io.now() - server.since) / 60)
  const time = minutes < 60 ? `${minutes}분` : `${Math.floor(minutes / 60)}시간 ${minutes % 60}분`
  return `켠 지 ${time}, 총 ${total(server)}`
}

const MAIN = {
  running: '🟢 메인 서버 켜짐', pending: '🟠 메인 서버 켜지는 중', stopping: '🟠 메인 서버 꺼지는 중', stopped: '🔴 메인 서버 꺼짐 (홈페이지 멈춤)',
}
// 서울의 t4g.medium $0.0416 + 디스크(50GB) $0.0062 + IP 주소 $0.005 (2026년 12월). DB 요금은 따로예요
const MAIN_PRICE = '$0.05'
const MAIN_OFF = '⚫ 메인 서버 (꺼짐)'
const isDown = (main) => ['stopping', 'stopped'].includes(main.state)

/** 현황 메시지 맨 위의 글과 아래의 버튼. 버튼은 서버마다 한 줄이고 상태 이름표(눌리지 않아요)가 맨 앞이에요.
 * signal: 서버마다 상태를 보내고 있는지. 카드와 글이 서로 다른 말을 하지 않게 카드를 보고 정해요. */
export function panel(servers, main, signal) {
  const waiting = (server, name) => (io.now() - server.since < READY ? `🟠 ${name} 준비 중` : `🔴 ${name} 신호 없음`)
  let mainState = MAIN[main.state] ?? '🔴 메인 서버를 찾지 못했어요'
  if (main.state === 'running' && !signal.main) mainState = waiting(main, '메인 서버')
  const gpu = pick(servers)
  let gpuState = gpu?.state === 'stopping' ? '🟠 라이브 서버 꺼지는 중 (요금 멈춤)' : '⚫ 라이브 서버 꺼짐'
  if (isOn(gpu)) {
    const now = signal.live ? '🟢 라이브 서버 켜짐' : waiting(gpu, '라이브 서버')
    gpuState = `${now} (켠 사람: ${gpu.tags.StartedName || '명령으로 켬'})`
  }
  return {
    content: `${mainState}${main.state === 'running' ? ` · 1시간에 약 ${MAIN_PRICE}` : ''}\n${gpuState}${isOn(gpu) ? ` · ${spent(gpu)}` : ''}`,
    components: [
      ...row(button('state:main', mainState, 2, true), button('on:main', `메인 서버 켜기 (${MAIN_PRICE}/시간)`, 2),
        button('off:main', '끄기', 4, main.state !== 'running')),
      ...row(button('state:gpu', gpuState, 2, true), button('on:gpu', `라이브 서버 켜기 (${PRICE}/시간)`, 2),
        button('off:gpu', '끄기', 4, !isOn(gpu))),
    ],
  }
}

/** 켠 사람에게만 DM으로 보내는 자세한 내용. */
export function details(server) {
  const field = (title, value, inline = true) => ({ name: title, value, inline })
  return {
    title: '🟢 라이브 서버를 실행했습니다', color: 0x2e9e4f,
    fields: [
      field('서버 주소', server.ip ? `\`${server.ip}\`` : '확인하지 못했어요'),
      field('요금', `1시간에 약 ${PRICE}, 방송 중에는 방송 1개에 약 $${AIR} 더. 데이터 전송은 $0이에요`),
      field('켠 시각', at(server.since, 't')),
      field('방송 가능', `약 ${at(server.since + 4 * 60, 't')}부터. 준비되면 다시 알려 드려요`),
      field('계속 켜 둘지 물어볼 시각', at(server.tags.OffAt - ANSWER, 't')),
      field('끄기', `<#${CHANNEL}>에서 [끄기]`),
    ],
  }
}

/** 상태 기록기가 띄운 현황 메시지. 장애 알림도 같은 웹후크로 오니 이름으로 가려내요. */
async function status() {
  const hook = await io.hook()
  const found = (await io.discord('GET', `${messages}?limit=100`))
    .find((m) => m.webhook_id === hook.split('/')[2] && m.author.username === '오디비아 현황')
  if (!found) throw new Error('현황 메시지를 찾지 못했어요')
  const path = `${hook}/messages/${found.id}` // 버튼은 웹후크로 읽어야 보여요
  return { path, old: await io.discord('GET', path) }
}

/** 지금 받는 방송의 수. 현황 카드에서 읽어서 1분쯤 늦을 수 있어요. 메인 서버도 같은 방송을 받아서 큰 수를 골라요.
 * 읽지 못해도 서버를 끄는 일은 해야 해서 0으로 봐요. */
async function onAir() {
  try {
    const fields = ((await status()).old.embeds ?? []).flatMap((e) => e.fields ?? [])
    return Math.max(0, ...fields.filter((f) => f.name === '받는 방송').map((f) => parseInt(f.value) || 0))
  } catch (error) {
    console.error('방송 수', error.message)
    return 0
  }
}

const looks = ({ content, components }) =>
  JSON.stringify([content, components.map((r) => r.components.map((b) => [b.label, !!b.disabled]))])

/** 실제 상태로 버튼을 고쳐요. 바뀐 것이 없으면 건드리지 않아요. 켜지거나 꺼지는 중이면 true예요. */
async function refresh(by) {
  const { path, old } = await status()
  const [cards, main] = [old.embeds ?? [], await io.main()]
  const has = (title) => cards.some((card) => card.title === title)
  // 카드는 메인 서버가 그려서, 메인 서버가 꺼져 있으면 라이브 서버의 신호를 알 수 없어요.
  const next = panel(await io.servers(), main, { live: isDown(main) || has('🎥 라이브 서버'), main: !has(MAIN_OFF) })
  if (isDown(main) && !has(MAIN_OFF)) { // 그대로 두면 꺼진 뒤에도 "문제가 없습니다"로 남아요. 다시 켜지면 기록기가 새로 그려요.
    const description = `**꺼져 있습니다.** 홈페이지도 멈췄습니다.${by ? `\n끈 사람: ${person(by)}` : ''}`
    next.embeds = cards.map((card) => (card.title?.endsWith('메인 서버') ? { title: MAIN_OFF, color: 0x8a8f98, description } : card))
  }
  if (next.embeds || looks(old) !== looks(next)) await io.discord('PATCH', path, next)
  return next.content.includes('🟠')
}

/** DM을 보내고, 보냈는지 답해요. DM을 막아 둔 사람도 있어서, 보내지 못해도 하던 일은 계속해요. */
async function tell(user, text, embeds = []) {
  if (!user) return false
  try {
    const { id } = await io.discord('POST', '/users/@me/channels', { recipient_id: user })
    await io.discord('POST', `/channels/${id}/messages`, { content: `<@${user}> ${text}`, embeds, allowed_mentions: { users: [user] } })
    return true
  } catch (error) {
    console.error('DM', error.message)
    return false
  }
}

/** 끝난 질문은 지워요. 누가 답했는지는 켠 사람의 DM에 남아요. */
const erase = (id) => io.discord('DELETE', `${messages}/${id}`).catch((error) => console.error(error.message))

/** 이미 켜져 있다고 누른 사람에게 DM으로 알려요. DM을 막아 뒀으면 채널에서 그 사람에게만 보여요. */
async function already(user) {
  const by = pick(await io.servers())?.tags.StartedBy
  const text = `이미 서버가 열려 있는 상태입니다. (라이브 서버${by ? `, 켠 사람: <@${by}>` : ''})`
  return (await tell(user, text)) ? null : text
}

/** 처음 한 번만 라이브 서버를 만들어요. DB와 메인 서버가 있는 구역부터 보고, 자리가 없으면 다음 구역에 만들어요. */
async function create(mine, version) {
  const tags = { Project: 'audivia', Owner: 'hyeseong', Name: 'audivia-live' }
  for (const SubnetId of SUBNETS.split(',')) {
    try {
      await io.run({
        LaunchTemplate: { LaunchTemplateName: 'audivia-live-gpu', Version: '$Default' }, MinCount: 1, MaxCount: 1, SubnetId,
        // 두 사람이 같은 메시지에서 동시에 눌러도 한 대만 만들어요.
        ClientToken: createHash('sha256').update(`${version}:${SubnetId}`).digest('hex'),
        TagSpecifications: [
          { ResourceType: 'instance', Tags: tagList({ ...tags, ...mine }) },
          { ResourceType: 'volume', Tags: tagList(tags) },
        ],
      })
      return
    } catch (error) {
      if (!FULL.includes(error.name)) throw error
    }
  }
  throw Object.assign(new Error(), { name: FULL[0] })
}

async function turnOn(user, nick, version) {
  const old = pick(await io.servers())
  if (isOn(old)) return already(user)
  if (old?.state === 'stopping') return '라이브 서버가 꺼지는 중이에요. 몇 분 걸릴 수 있으니, "꺼짐"으로 바뀌면 다시 눌러 주세요.'
  const mine = { StartedBy: user, StartedName: nick, OffAt: io.now() + KEEP + ANSWER }
  try {
    if (old) {
      await io.tag(old.id, { ...mine, Asked: '', Aired: 0 }) // 켜기 전에 바꿔야 옛 시각을 보고 바로 꺼지지 않아요
      await io.start(old.id)
    } else await create(mine, version)
  } catch (error) {
    if (error.name === 'IdempotentParameterMismatch') return already(user)
    if (!FULL.includes(error.name)) throw error
    return '지금 서울에 GPU 자리가 없어서 켜지 못했어요. 잠시 뒤에 다시 눌러 주세요. 방송은 메인 서버 혼자 받을 수 있어요.'
  }
  await refresh()
  let server = pick(await io.servers())
  for (let i = 0; i < 10 && !server?.ip; i++) { // 주소는 켜고 몇 초 뒤에 정해져요
    await io.wait(2)
    server = pick(await io.servers())
  }
  if (server) await tell(user, '라이브 서버를 실행했습니다.', [details(server)])
  return null
}

async function startMain(user) {
  const { id, state } = await io.main()
  if (state === 'stopped') {
    await io.start(id)
    await refresh()
    await tell(user, '메인 서버를 켰습니다. 홈페이지는 몇 분 뒤에 열려요.')
    return null
  }
  if (state === 'stopping') return '메인 서버가 꺼지는 중이에요. "꺼짐"으로 바뀌면 다시 눌러 주세요.'
  const text = state ? '이미 서버가 열려 있는 상태입니다. (메인 서버)' : '메인 서버를 찾지 못했어요.'
  return (await tell(user, text)) ? null : text
}

async function stopMain(user) {
  await io.stop((await io.main()).id)
  await tell(user, '🔴 메인 서버를 껐습니다. 홈페이지가 멈췄어요. 다시 열려면 [메인 서버 켜기]를 눌러 주세요.')
  // 꺼지는 동안 기록기가 카드를 한 번 더 그릴 수 있어서 다 꺼질 때까지 봐요
  for (let i = 0; i < 12 && (await refresh(user)); i++) await io.wait(3)
}

async function turnOff(server, why) {
  await io.stop(server.id)
  if (server.tags.Asked) await erase(server.tags.Asked)
  await refresh()
  await tell(server.tags.StartedBy, `🔴 라이브 서버를 껐습니다. ${why}\n${spent(server)}`)
  // 다 꺼지면 바로 이름표를 바꿔요. 오래 걸리면 1분마다 보는 일이 바꿔요.
  for (let i = 0; i < 8 && (await refresh()); i++) await io.wait(3)
}

async function keep(user, message) {
  const server = (await io.servers()).find((s) => isOn(s) && s.tags.Asked === message)
  if (!server) return '이미 끝난 질문이에요.'
  const OffAt = io.now() + KEEP + ANSWER
  await io.tag(server.id, { OffAt, Asked: '' })
  await erase(message)
  await tell(server.tags.StartedBy, `✅ ${person(user)} 님이 계속 켜 두기로 했어요. 다음 확인: ${at(OffAt - ANSWER, 't')}`)
  return null
}

async function press({ id, user, nick, message, version, app, reply }) {
  const mine = `/webhooks/${app}/${reply}` // 누른 사람에게만 보이는 답
  let problem
  try {
    if (id === 'on:main') problem = await startMain(user)
    else if (id === 'off:main' || id === 'sure:main') {
      if ((await io.main()).state !== 'running') problem = '메인 서버가 켜져 있지 않아요.'
      else if (id === 'off:main') {
        const content = `⚠️ 메인 서버를 끄면 홈페이지(로그인, 검색, 영상 목록)가 멈추고, 몇 분 뒤 모두에게 장애 알림이 가요.${(await onAir()) ? ' 지금 하는 방송도 끊길 수 있어요.' : ''} 정말 끌까요?\n그대로 두려면 이 메시지를 닫아 주세요.`
        return await io.discord('POST', mine, { content, flags: 64, components: row(button('sure:main', '홈페이지를 멈추고 끄기', 4)) })
      } else {
        await io.discord('PATCH', `${mine}/messages/@original`, { content: '메인 서버를 끌게요.', components: [] })
        await stopMain(user)
      }
    } else if (id === 'keep') problem = await keep(user, message)
    else if (id === 'on:gpu') problem = await turnOn(user, nick, version)
    else if (id === 'off:gpu' || id === 'sure:gpu') {
      const server = pick(await io.servers())
      if (!isOn(server)) problem = '서버가 이미 꺼져 있어요.'
      else if (id === 'off:gpu' && (await onAir())) {
        const content = `⚠️ 지금 방송 중이에요. 라이브 서버를 정말 끌까요?\n그대로 두려면 이 메시지를 닫아 주세요.`
        return await io.discord('POST', mine, { content, flags: 64, components: row(button('sure:gpu', '방송 중이지만 끄기', 4)) })
      } else {
        if (id === 'sure:gpu') await io.discord('PATCH', `${mine}/messages/@original`, { content: '서버를 끌게요.', components: [] })
        await turnOff(server, `끈 사람: ${person(user)}`)
      }
    }
  } catch (error) {
    console.error(id, error.name, error.message)
    problem = `하지 못했어요. AWS 기록을 확인해 주세요. (${error.name})`
  }
  // 64: 누른 사람에게만 보여요.
  if (problem) await io.discord('POST', mine, { content: problem, flags: 64 })
}

/** 1분마다: 물어볼 때가 됐으면 묻고, 답이 없으면 끄고, 버튼을 실제 상태로 맞춰요. */
async function tick() {
  const servers = await io.servers()
  const live = servers.find(isOn)
  const air = live ? await onAir() : 0
  if (air) await io.tag(live.id, { Aired: Number(live.tags.Aired || 0) + air })
  for (const server of servers) {
    const { StartedBy, Asked, OffAt } = server.tags
    if (!OffAt || !['pending', 'running'].includes(server.state)) continue
    if (Asked && io.now() >= OffAt) await turnOff(server, '20분 동안 답이 없어서 자동으로 껐어요.')
    else if (!Asked && io.now() >= OffAt - ANSWER) {
      const until = io.now() + ANSWER
      const hours = Math.round((io.now() - server.since) / HOUR)
      const asked = await io.discord('POST', messages, {
        content: `${person(StartedBy)} ⏰ 라이브 서버가 ${hours}시간째 켜져 있어요(1시간에 약 ${PRICE}, 지금까지 총 ${total(server)}). 계속 켜 둘까요?\n답이 없으면 ${at(until, 't')}에 자동으로 꺼요.`,
        components: row(button('keep', '계속 켜 두기', 3), button('off:gpu', '지금 끄기', 4)),
        allowed_mentions: { users: [StartedBy] },
      })
      await io.tag(server.id, { Asked: asked.id, OffAt: until })
    }
  }
  let busy = await refresh()
  // 라이브 서버는 켜고 끄는 데 몇 분 걸려요. 그동안만 5초마다 다시 봐서 끝나면 바로 바꿔요.
  for (let i = 0; i < 7 && busy; i++) {
    await io.wait(5)
    busy = await refresh()
  }
}

/** 디스코드가 보낸 것이 맞는지 서명으로 확인해요. 주소는 누구나 부를 수 있어서 꼭 필요해요. */
export function signed(headers, body, key = PUBLIC_KEY) {
  const [signature, time] = [headers['x-signature-ed25519'], headers['x-signature-timestamp']]
  if (!/^[0-9a-f]{128}$/i.test(signature ?? '') || !time) return false
  const x = Buffer.from(key, 'hex').toString('base64url')
  const publicKey = createPublicKey({ key: { kty: 'OKP', crv: 'Ed25519', x }, format: 'jwk' })
  return verify(null, Buffer.from(time + body), publicKey, Buffer.from(signature, 'hex'))
}

const answer = (body) => ({ statusCode: 200, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export async function handler(event) {
  // 인터넷에서 온 요청에는 requestContext가 꼭 붙어요. 아래의 다른 일은 AWS 안에서만 시킬 수 있어요.
  if (event.requestContext) {
    const body = event.isBase64Encoded ? Buffer.from(event.body, 'base64').toString() : event.body ?? ''
    if (!signed(event.headers, body)) return { statusCode: 401, body: 'invalid request signature' }
    const it = JSON.parse(body)
    if (it.type === 1) return answer({ type: 1 })
    if (it.type !== 3 || it.channel_id !== CHANNEL) return { statusCode: 400, body: '' }
    const { user, nick } = it.member
    await io.later({
      press: {
        // 이름은 태그에 적어서, 태그에 쓸 수 없는 그림 글자는 빼요.
        nick: (nick ?? user.global_name ?? user.username).replace(/[^\p{L}\p{N} ._-]/gu, '').trim().slice(0, 40),
        id: it.data.custom_id, user: user.id, message: it.message.id,
        version: `${it.message.id}:${it.message.edited_timestamp}`, app: it.application_id, reply: it.token,
      },
    })
    return answer({ type: 6 }) // 받았다고만 답하고, 메시지는 일이 끝나면 고쳐요
  }
  if (event.press) return press(event.press)
  if (event.setup === 'key') return (await io.discord('GET', '/applications/@me')).verify_key
  if (event.setup === 'webhook') {
    // 봇이 만든 웹후크로 보낸 메시지에만 버튼을 붙일 수 있어요. 지금 것을 봇이 만들었으면 그대로 써요.
    const now = await io.hook().then((path) => io.discord('GET', path)).catch(() => null)
    const { id } = await io.discord('GET', '/applications/@me')
    if (now?.application_id === id && now.channel_id === CHANNEL) return null
    return (await io.discord('POST', `/channels/${CHANNEL}/webhooks`, { name: '오디비아' })).url
  }
  if (event.setup) return void (await io.discord('PATCH', '/applications/@me', { interactions_endpoint_url: event.setup }))
  return tick()
}
