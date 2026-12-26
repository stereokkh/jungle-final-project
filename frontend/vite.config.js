import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // admin.html은 관리자 비용 화면, review.html은 자막 검수 화면이에요. 시청자 화면과 따로 열려요.
  build: { rolldownOptions: { input: ['index.html', 'admin.html', 'review.html'] } },
})
