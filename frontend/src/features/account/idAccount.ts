import { ApiError, logIn, signUp, USE_SAMPLE, type SignUpInput } from '../../data/api'
import type { Session } from '../../data/session'

// 아이디로 가입하고 로그인한다(#248). 서버가 있으면 서버에 묻고, 예시 모드에서는 이 브라우저에만 계정을 적어 둔다.
// 예시 모드의 계정은 시험용이다. 비밀번호는 그대로 두지 않고 SHA-256 값만 적는다.
const SAMPLE_KEY = 'audivia.sample-accounts'
type SampleAccount = { account: string; name: string; password: string }
// 휴대전화가 첫 글자를 대문자로 바꿔도 같은 아이디로 본다
const idOf = (given: string) => given.trim().toLowerCase()

function readSample(): SampleAccount[] {
  try {
    return JSON.parse(localStorage.getItem(SAMPLE_KEY) ?? '[]')
  } catch {
    return []
  }
}

async function hashOf(password: string) {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(password))
  return [...new Uint8Array(bytes)].map((byte) => byte.toString(16).padStart(2, '0')).join('')
}

const sessionOf = ({ token, expires_at, user }: Awaited<ReturnType<typeof signUp>>): Session => ({ account: user.account, name: user.name, token, expiresAt: expires_at })

export async function createAccount(input: SignUpInput): Promise<Session> {
  const account = idOf(input.account)
  if (!USE_SAMPLE) return sessionOf(await signUp({ ...input, account }))
  const accounts = readSample()
  if (accounts.some((saved) => saved.account === account)) throw new ApiError(409)
  localStorage.setItem(SAMPLE_KEY, JSON.stringify([...accounts, { account, name: input.name, password: await hashOf(input.password) }]))
  return { account: `id:${account}`, name: input.name }
}

// 가입하지 않고 쓰는 체험 계정(docs/interfaces/search.md). demo1부터 demo5까지이고 비밀번호가 없다.
export const TRIALS = [1, 2, 3, 4, 5]
export const enterTrial = async (number: number): Promise<Session> =>
  USE_SAMPLE ? { account: `demo${number}`, name: `체험 ${number}` } : sessionOf(await logIn(`demo${number}`))

export async function enter(given: string, password: string): Promise<Session> {
  const account = idOf(given)
  if (!USE_SAMPLE) return sessionOf(await logIn(account, password))
  const found = readSample().find((saved) => saved.account === account)
  if (!found || found.password !== (await hashOf(password))) throw new ApiError(401)
  return { account: `id:${account}`, name: found.name }
}
