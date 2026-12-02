// The end-to-end suite: the built app (`npm run build` first), served by `vite preview`.
import { defineConfig } from '@playwright/test';

const port = 4273;

export default defineConfig({
	testDir: 'tests/e2e',
	testMatch: '**/*.e2e.{ts,js}',
	webServer: {
		command: `npx vite preview --host 127.0.0.1 --port ${port} --strictPort`,
		url: `http://127.0.0.1:${port}/`,
		reuseExistingServer: false
	},
	use: { baseURL: `http://127.0.0.1:${port}` }
});
