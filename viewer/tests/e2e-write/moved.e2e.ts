// A folder the person renamed outside loom, under a running `loom serve`: Review draws one row for the move, opens to every link it rewrites and the box for where new notes go, Update all follows it in one act, and the column's Undo puts every byte back.
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from '../served';

const INDEX = '# Index\n\n[a](quilt:notes/a.md) and [b](quilt:notes/companions/b.md#b).\n';

test.use({
	prepareQuilt: async ({}, use) => {
		await use(({ root }) => {
			mkdirSync(join(root, 'notes/companions'), { recursive: true });
			writeFileSync(join(root, 'notes/a.md'), '# A\n\nKept in `notes/` for now.\n');
			writeFileSync(join(root, 'notes/companions/b.md'), '# B\n');
			writeFileSync(join(root, 'moved-index.md'), INDEX);
			renameSync(join(root, 'notes'), join(root, 'scratch'));
		});
	}
});

test('a renamed folder is one row; Update all follows it in every link, and Undo puts every byte back', async ({ page, served }) => {
	const config = readFileSync(join(served.root, 'config.toml'));
	await page.goto('/review');
	const row = page.locator('[data-testid="review-row"][data-kind="moved"]');
	await expect(row).toHaveCount(1);
	await expect(row).toHaveAttribute('data-old', 'notes');
	await expect(row).toContainText('notes/ is now scratch/');
	await expect(row).toContainText('2 links in 1 file still name it');

	await row.locator('.rr-h').click();
	await expect(row.getByTestId('moved-files')).toContainText('moved-index.md · 2 links');
	await expect(row).toContainText('One line names the old place in words');
	await expect(row.getByTestId('moved-notes')).toBeChecked();

	await row.getByTestId('moved-apply').click();
	await expect(page.getByTestId('column-message')).toContainText('Updated 2 links in 1 file and where new notes go.');
	await expect.poll(() => readFileSync(join(served.root, 'moved-index.md'), 'utf8')).toBe('# Index\n\n[a](quilt:scratch/a.md) and [b](quilt:scratch/companions/b.md#b).\n');
	expect(readFileSync(join(served.root, 'config.toml'), 'utf8')).toContain('dir = "scratch"');
	await expect(row).toHaveCount(0);

	await page.getByTestId('column-message-undo').click();
	await expect.poll(() => readFileSync(join(served.root, 'moved-index.md'), 'utf8')).toBe(INDEX);
	expect(readFileSync(join(served.root, 'config.toml'))).toEqual(config);
	await expect(row).toHaveCount(1);
});
