import { expect, test } from '@playwright/test'

// #248 아이디로 가입 → 로그아웃 → 다시 로그인. 예시 모드라서 계정은 이 브라우저에만 저장된다.
test('회원가입: 틀린 칸을 알려 주고, 가입한 아이디로 다시 로그인한다', async ({ page }) => {
  await page.goto('/#/login')
  await page.getByRole('link', { name: '아이디로 회원가입' }).click()
  await expect(page.getByRole('heading', { level: 1, name: '회원가입' })).toBeFocused()

  await page.getByLabel('아이디', { exact: true }).fill('한글')
  await page.getByLabel('비밀번호', { exact: true }).fill('short')
  await page.getByLabel('비밀번호 확인').fill('other')
  await page.getByLabel('닉네임').fill('하나')
  await page.getByRole('button', { name: '동의하고 가입하기' }).click()
  await expect(page.getByText('입력한 내용 4곳을 확인해 주세요.').first()).toBeVisible()
  await expect(page.getByLabel('아이디', { exact: true })).toBeFocused()

  await page.getByLabel('아이디', { exact: true }).fill('Hana2027')
  await page.getByLabel('비밀번호', { exact: true }).fill('correct horse')
  await page.getByLabel('비밀번호 확인').fill('correct horse')
  for (const name of ['만 14세 이상입니다', '이용약관', '개인정보 수집과 이용']) await page.getByRole('checkbox', { name: `${name} 필수` }).check()
  await page.getByRole('button', { name: '동의하고 가입하기' }).click()
  await expect(page.locator('.toast')).toContainText('하나님, 환영합니다.')

  await page.evaluate(() => { localStorage.removeItem('audivia.session'); sessionStorage.removeItem('audivia.session') })
  await page.reload()
  await page.goto('/#/login')
  await page.getByLabel('아이디', { exact: true }).fill('hana2027')
  await page.getByLabel('비밀번호', { exact: true }).fill('wrong password')
  await page.getByRole('button', { name: '아이디로 로그인' }).click()
  await expect(page.getByRole('alert')).toContainText('아이디 또는 비밀번호가 맞지 않습니다.')
  await page.getByLabel('비밀번호', { exact: true }).fill('correct horse')
  await page.getByRole('button', { name: '아이디로 로그인' }).click()
  await expect(page.locator('.toast')).toContainText('로그인했습니다. 하나님')
})
