import { ApiError, logInWithEmail, signUp, USE_SAMPLE, type SignUpInput } from '../../data/api'
import type { Session } from '../../data/session'

// 이메일로 가입하고 로그인한다(#248). 서버가 있으면 서버에 묻고, 예시 모드에서는 이 브라우저에만 계정을 적어 둔다.
// 예시 모드의 계정은 시험용이다. 비밀번호는 그대로 두지 않고 SHA-256 값만 적는다.
const SAMPLE_KEY = 'audivia.sample-emails'
type SampleAccount = { email: string; nickname: string; password: string }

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

export async function createEmailAccount(input: SignUpInput): Promise<Session> {
  const email = input.email.trim().toLowerCase()
  if (!USE_SAMPLE) return sessionOf(await signUp({ ...input, email }))
  const accounts = readSample()
  if (accounts.some((account) => account.email === email)) throw new ApiError(409)
  localStorage.setItem(SAMPLE_KEY, JSON.stringify([...accounts, { email, nickname: input.nickname, password: await hashOf(input.password) }]))
  return { account: `email:${email}`, name: input.nickname }
}

export async function enterWithEmail(given: string, password: string): Promise<Session> {
  const email = given.trim().toLowerCase()
  if (!USE_SAMPLE) return sessionOf(await logInWithEmail(email, password))
  const found = readSample().find((account) => account.email === email)
  if (!found || found.password !== (await hashOf(password))) throw new ApiError(401)
  return { account: `email:${email}`, name: found.nickname }
}
