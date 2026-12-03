// The end-to-end suite: the built app (`npm run build` first), served by `vite preview`, and by the real `loom serve` for the tests of its headers (`tests/e2e/served.py`, run in loom's own environment by uv).
import { defineConfig } from '@playwright/test';

const port = 4273;
/** The port `served.py` listens on. */
export const SERVED = 8941;

export default defineConfig({
	testDir: 'tests/e2e',
	testMatch: '**/*.e2e.{ts,js}',
	webServer: [
		{
			command: `npx vite preview --host 127.0.0.1 --port ${port} --strictPort`,
			url: `http://127.0.0.1:${port}/`,
			reuseExistingServer: false
		},
		{
			command: `uv run --locked --project ../loom python tests/e2e/served.py ${SERVED}`,
			url: `http://127.0.0.1:${SERVED}/`,
			reuseExistingServer: false,
			// so it removes its scratch folder
			gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 }
		}
	],
	use: { baseURL: `http://127.0.0.1:${port}` }
});
