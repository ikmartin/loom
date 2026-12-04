import { expect, test as base } from '@playwright/test';

// Playwright's `test` for every end-to-end test: one fails where the page throws, or where the browser's console, in the page or its workers, says the viewer's content policy refused something, so the policy is held to what the viewer needs.

export const test = base.extend<{ policed: void }>({
	policed: [
		async ({ page }, use) => {
			const refused: string[] = [];
			const thrown: string[] = [];
			page.on('console', (message) => {
				if (/Content Security Policy/i.test(message.text())) refused.push(message.text());
			});
			page.on('pageerror', (error) => thrown.push(String(error)));
			await use();
			expect(refused, 'what the content policy refused').toEqual([]);
			expect(thrown, 'what the page threw').toEqual([]);
		},
		{ auto: true }
	]
});

export { expect };
