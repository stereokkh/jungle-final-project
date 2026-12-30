import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // admin.html은 관리자 현황 화면, review.html은 자막 검수 화면이에요. 비밀번호를 보내는 화면이라 로그인을 켤 때만 만들어요.
  build: { rolldownOptions: { input: process.env.LOGIN_ENABLED === 'true' ? ['index.html', 'admin.html', 'review.html'] : ['index.html'] } },
})
