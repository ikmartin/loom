import { defineConfig } from 'vitest/config';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';

// The viewer is a single-page application served as files, by a server that serves index.html for unknown paths.
// Its content policy is written into index.html by SvelteKit, with the hash of the one inline script it emits (the bootstrap), and `loom serve` sends the same policy as a header with every file of the build. Script runs only from the viewer's own files: no inline script, event handler or `javascript:` URL, whatever a rendered page holds.
export default defineConfig({
	plugins: [
		sveltekit({
			compilerOptions: {
				runes: ({ filename }) => (filename.split(/[/\\]/).includes('node_modules') ? undefined : true)
			},
			adapter: adapter({ fallback: 'index.html', strict: false }),
			csp: {
				mode: 'hash',
				directives: {
					'default-src': ['none'],
					'script-src': ['self'],
					// Svelte's style attributes and the stylesheet MathJax adds for its SVG; a style runs no script
					'style-src': ['self', 'unsafe-inline'],
					// a quilt's images in a rendered page, served by /api/file
					'img-src': ['self'],
					// the API, and the PDF.js worker's own module
					'connect-src': ['self'],
					'worker-src': ['self'],
					'base-uri': ['none'],
					'form-action': ['none']
				}
			}
		})
	],
	test: {
		expect: { requireAssertions: true },
		projects: [
			{
				extends: './vite.config.ts',
				test: {
					name: 'unit',
					environment: 'node',
					include: ['src/**/*.{test,spec}.{js,ts}', 'tests/unit/**/*.{test,spec}.{js,ts}']
				}
			}
		]
	}
});
