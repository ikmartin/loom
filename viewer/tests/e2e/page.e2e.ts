import { expect, test } from '@playwright/test';

test('the built app mounts its page', async ({ page }) => {
	const errors: Error[] = [];
	page.on('pageerror', (error) => errors.push(error));
	await page.goto('/');
	await expect(page.locator('main')).toBeAttached();
	expect(errors).toEqual([]);
});
