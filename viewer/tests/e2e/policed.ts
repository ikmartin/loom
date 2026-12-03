import { expect, test as base } from '@playwright/test';

// Playwright's `test` for every end-to-end test: one fails where the browser's console, in the page or its workers, says the viewer's content policy refused something, so the policy is held to what the viewer needs.

export const test = base.extend<{ policed: void }>({
	policed: [
		async ({ page }, use) => {
			const refused: string[] = [];
			page.on('console', (message) => {
				if (/Content Security Policy/i.test(message.text())) refused.push(message.text());
			});
			await use();
			expect(refused, 'what the content policy refused').toEqual([]);
		},
		{ auto: true }
	]
});

export { expect };
