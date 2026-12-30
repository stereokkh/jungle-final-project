// 디스코드 버튼으로 라이브 서버를 켜고 꺼요. AWS Lambda에서 돌아요. setup-button.sh가 설치해요.
// 켠 사람과 꺼질 시각은 서버의 태그에 적어서, 저장소가 따로 없어도 언제나 실제 상태와 같아요.
import { createHash, createPublicKey, verify } from 'node:crypto'

const { PUBLIC_KEY, CHANNEL, SUBNETS = '' } = process.env
const HOUR = 3600
export const KEEP = 3 * HOUR // GPU 서버는 이만큼 지나면 계속 켜 둘지 물어요
export const ANSWER = 20 * 60 // 이만큼 답이 없으면 꺼요
const NEVER = 4102444800 // 2100년. 일반 서버는 [끄기]를 누를 때까지 켜 둬요
const KINDS = {
  // hourly: 서울의 서버 + 디스크(8GB, 75GB) + IP 주소 요금(달러, 2026년 12월)
  small: { name: '일반 서버', template: 'audivia-live-small', price: '$0.03', hourly: 0.026 + 0.001 + 0.005 },
  gpu: { name: 'GPU 서버', template: 'audivia-live-gpu', price: '$0.66', hourly: 0.647 + 0.0094 + 0.005 },
}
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
      { Name: 'instance-state-name', Values: ['pending', 'running', 'stopping', 'stopped', 'shutting-down'] },
    ]
    const { Reservations } = await aws('DescribeInstancesCommand', { Filters })
    return Reservations.flatMap((r) => r.Instances).map((it) => ({
      id: it.InstanceId, state: it.State.Name, ip: it.PublicIpAddress, kind: it.InstanceType.startsWith('t3.') ? 'small' : 'gpu',
      since: Math.floor(it.LaunchTime.getTime() / 1000), tags: Object.fromEntries(it.Tags.map((t) => [t.Key, t.Value])),
    }))
  },
  run: (input) => aws('RunInstancesCommand', input),
  terminate: (id) => aws('TerminateInstancesCommand', { InstanceIds: [id] }),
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

const isOn = (server) => server && server.state !== 'shutting-down'
/** 이 종류의 서버. 지워지는 중인 옛 서버와 새 서버가 함께 있으면 새 서버를 봐요. */
const pick = (servers, kind) => servers.find((s) => s.kind === kind && isOn(s)) ?? servers.find((s) => s.kind === kind)

/** 켠 뒤로 든 총액. Aired 태그는 방송한 시간(분)이에요. */
function total({ kind, since, tags }) {
  const cost = ((io.now() - since) / HOUR) * KINDS[kind].hourly + ((tags.Aired || 0) / 60) * AIR
  return cost < 0.01 ? '$0.01 미만' : `약 $${cost.toFixed(2)}`
}

function spent(server) {
  const minutes = Math.floor((io.now() - server.since) / 60)
  const time = minutes < 60 ? `${minutes}분` : `${Math.floor(minutes / 60)}시간 ${minutes % 60}분`
  return `켠 지 ${time}, 총 ${total(server)}`
}

function stateOf(server, name) {
  if (isOn(server)) return `🟢 ${name} 켜짐 (켠 사람: ${server.tags.StartedName || '명령으로 켬'})`
  return server ? `🟠 ${name} 꺼지는 중 (요금 멈춤)` : `⚫ ${name} 꺼짐`
}

/** 현황 메시지 맨 위의 글과 아래의 버튼. 버튼은 서버 종류마다 한 줄: 상태 이름표(눌리지 않아요), 켜기, 끄기.
 * 라이브 서버 카드에는 어느 서버인지 나오지 않아서, 글로 맨 위에 한 번 더 적어요. */
export function panel(servers) {
  const rows = Object.entries(KINDS).map(([kind, { name, price }]) => {
    const server = pick(servers, kind)
    const state = stateOf(server, name)
    return { state: isOn(server) ? `${state} · ${spent(server)}` : state, buttons: row(
      button(`state:${kind}`, state, 2, true),
      button(`on:${kind}`, `${name} 켜기 (${price}/시간)`, 2),
      button(`off:${kind}`, '끄기', 4, !isOn(server)),
    ) }
  })
  return { content: rows.map((r) => r.state).join('\n'), components: rows.flatMap((r) => r.buttons) }
}

/** 켠 사람에게만 DM으로 보내는 자세한 내용. */
export function details(server) {
  const { name, price } = KINDS[server.kind]
  const field = (title, value, inline = true) => ({ name: title, value, inline })
  return {
    title: `🟢 ${name}를 실행했습니다`, color: 0x2e9e4f,
    fields: [
      field('서버 주소', server.ip ? `\`${server.ip}\`` : '확인하지 못했어요'),
      field('요금', `1시간에 약 ${price}, 방송 중에는 방송 1개에 약 $${AIR} 더. 데이터 전송은 $0이에요`),
      field('켠 시각', at(server.since, 't')),
      field('방송 가능', `약 ${at(server.since + 4 * 60, 't')}부터. 준비되면 다시 알려 드려요`),
      server.kind === 'gpu' ? field('계속 켜 둘지 물어볼 시각', at(server.tags.OffAt - ANSWER, 't'))
        : field('자동으로 꺼지나요?', '아니요. 계속 켜져 있어요'),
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

/** 실제 상태로 버튼을 고쳐요. 바뀐 것이 없으면 건드리지 않아요. */
async function refresh() {
  const [next, { path, old }] = [panel(await io.servers()), await status()]
  if (looks(old) !== looks(next)) await io.discord('PATCH', path, next)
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
async function already(user, kind) {
  const by = pick(await io.servers(), kind)?.tags.StartedBy
  const text = `이미 서버가 열려 있는 상태입니다. (${KINDS[kind].name}${by ? `, 켠 사람: <@${by}>` : ''})`
  return (await tell(user, text)) ? null : text
}

async function turnOn(kind, user, nick, version) {
  const { name, template } = KINDS[kind]
  const old = pick(await io.servers(), kind)
  if (isOn(old)) return already(user, kind)
  if (old) return `${name}가 꺼지는 중이에요. 몇 분 걸릴 수 있으니, "꺼짐"으로 바뀌면 다시 눌러 주세요.`
  const tags = { Project: 'audivia', Owner: 'hyeseong', Name: 'audivia-live' }
  const mine = { ...tags, StartedBy: user, StartedName: nick, OffAt: kind === 'gpu' ? io.now() + KEEP + ANSWER : NEVER }
  // DB와 메인 서버가 있는 구역부터 켜요. 자리가 없으면 다음 구역에서 켜요.
  for (const SubnetId of SUBNETS.split(',')) {
    try {
      await io.run({
        LaunchTemplate: { LaunchTemplateName: template, Version: '$Default' }, MinCount: 1, MaxCount: 1, SubnetId,
        // 두 사람이 같은 메시지에서 동시에 눌러도 한 대만 켜져요.
        ClientToken: createHash('sha256').update(`${version}:${kind}:${SubnetId}`).digest('hex'),
        TagSpecifications: [
          { ResourceType: 'instance', Tags: tagList(mine) },
          { ResourceType: 'volume', Tags: tagList(tags) },
        ],
      })
    } catch (error) {
      if (error.name === 'IdempotentParameterMismatch') return already(user, kind)
      if (!FULL.includes(error.name)) throw error
      continue
    }
    await refresh()
    let server = pick(await io.servers(), kind)
    for (let i = 0; i < 10 && !server?.ip; i++) { // 주소는 켜고 몇 초 뒤에 정해져요
      await io.wait(2)
      server = pick(await io.servers(), kind)
    }
    if (server) await tell(user, '라이브 서버를 실행했습니다.', [details(server)])
    return null
  }
  return `지금 서울에 ${name} 자리가 없어요. 방송은 메인 서버 혼자 받을 수 있어요.`
}

async function turnOff(server, why) {
  await io.terminate(server.id)
  if (server.tags.Asked) await erase(server.tags.Asked)
  await refresh()
  await tell(server.tags.StartedBy, `🔴 ${KINDS[server.kind].name}를 껐습니다. ${why}\n${spent(server)}`)
  // 다 꺼지면 바로 이름표를 바꿔요. 오래 걸리면 1분마다 보는 일이 바꿔요.
  for (let i = 0; i < 8; i++) {
    await io.wait(3)
    if (!(await io.servers()).some((s) => s.id === server.id)) return refresh()
  }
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
    if (id === 'keep') problem = await keep(user, message)
    else if (/^(off|sure):/.test(id)) {
      const [asked, kind] = id.split(':')
      const server = pick(await io.servers(), kind)
      if (!isOn(server)) problem = '서버가 이미 꺼져 있어요.'
      else if (asked === 'off' && (await onAir())) {
        const content = `⚠️ 지금 방송 중이에요. ${KINDS[kind].name}를 정말 끌까요?\n그대로 두려면 이 메시지를 닫아 주세요.`
        return await io.discord('POST', mine, { content, flags: 64, components: row(button(`sure:${kind}`, '방송 중이지만 끄기', 4)) })
      } else {
        if (asked === 'sure') await io.discord('PATCH', `${mine}/messages/@original`, { content: '서버를 끌게요.', components: [] })
        await turnOff(server, `끈 사람: ${person(user)}`)
      }
    } else problem = await turnOn(id.split(':')[1], user, nick, version)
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
  // 둘 다 켜져 있으면 한 서버에만 더해서 방송 요금을 두 번 세지 않아요.
  if (air) await io.tag(live.id, { Aired: Number(live.tags.Aired || 0) + air })
  for (const server of servers) {
    const { StartedBy, Asked, OffAt } = server.tags
    if (!OffAt || !['pending', 'running'].includes(server.state)) continue
    if (Asked && io.now() >= OffAt) await turnOff(server, '20분 동안 답이 없어서 자동으로 껐어요.')
    else if (!Asked && io.now() >= OffAt - ANSWER) {
      const until = io.now() + ANSWER
      const hours = Math.round((io.now() - server.since) / HOUR)
      const { name, price } = KINDS[server.kind]
      const asked = await io.discord('POST', messages, {
        content: `${person(StartedBy)} ⏰ ${name}가 ${hours}시간째 켜져 있어요(1시간에 약 ${price}, 지금까지 총 ${total(server)}). 계속 켜 둘까요?\n답이 없으면 ${at(until, 't')}에 자동으로 꺼요.`,
        components: row(button('keep', '계속 켜 두기', 3), button(`off:${server.kind}`, '지금 끄기', 4)),
        allowed_mentions: { users: [StartedBy] },
      })
      await io.tag(server.id, { Asked: asked.id, OffAt: until })
    }
  }
  await refresh()
  // GPU 서버는 끄는 데 몇 분 걸려요. 꺼지는 중일 때만 5초마다 다시 봐서 다 꺼지면 바로 알려요.
  for (let i = 0; i < 7 && (await io.servers()).some((s) => !isOn(s)); i++) {
    await io.wait(5)
    await refresh()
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
