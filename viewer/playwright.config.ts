// The end-to-end suite: the built app (`npm run build` first), served by `vite preview`, and by the real `loom serve` for the tests of its headers (`tests/e2e/served.py`, run in loom's own environment by uv).
import { spawnSync } from 'node:child_process';
import { defineConfig } from '@playwright/test';

// On a Mac /usr/bin/git is Apple's xcrun, which writes its cache of some 100 MB again for each new HOME a test makes, so the folder of the git it stands for, which holds no other tool, goes first on the PATH, for the workers and their servers too.
const told = (...words: [string, ...string[]]) => spawnSync(words[0], words.slice(1), { encoding: 'utf-8' }).stdout?.trim();
const git = process.platform === 'darwin' && told('which', 'git') === '/usr/bin/git' && told('git', '--exec-path');
if (git) process.env.PATH = `${git}:${process.env.PATH}`;

/** Ten ports apart for each `VIEWER_SLOT=N`, so suites run at once in two checkouts never meet; 0 where none is given. */
const slot = 10 * (Number(process.env.VIEWER_SLOT) || 0);
const port = 4273 + slot;
/** The port `served.py` listens on. */
export const SERVED = 8941 + slot;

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
			env: { TEST_RESEARCH_PARENT: `http://127.0.0.1:${port}` },
			reuseExistingServer: false,
			// so it removes its scratch folder
			gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 }
		}
	],
	use: { baseURL: `http://127.0.0.1:${port}` }
});
