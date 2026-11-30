// A folder the person renamed outside loom, under a running `loom serve`: Review draws one row for the move, opens to every link it rewrites and the box for where new notes go, Update all follows it in one act, and the column's Undo puts every byte back; while the row stands, Problems leaves its links out and says how many.
import { mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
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

test('Problems leaves out the links a pending move left going nowhere and says how many; once nothing explains them they are listed again', async ({ page, served }) => {
	await page.goto('/review/problems');
	const yours = page.getByTestId('problems-yours');
	const ours = yours.getByTestId('problem').filter({ hasText: 'moved-index.md' });
	await expect(page.getByTestId('problems-moved')).toContainText('2 links go nowhere because their files moved, so they are not counted here: one press follows them all under Moved files.');
	await expect(ours).toHaveCount(0);

	// moved back by hand: the row goes, and nothing is wrong
	renameSync(join(served.root, 'scratch'), join(served.root, 'notes'));
	await expect(page.getByTestId('problems-moved')).toHaveCount(0, { timeout: 60_000 });
	await expect(ours).toHaveCount(0);

	// gone altogether: no move explains the links, so they are problems again
	rmSync(join(served.root, 'notes'), { recursive: true });
	await expect(ours).toHaveCount(2, { timeout: 60_000 });
	await expect(page.getByTestId('problems-moved')).toHaveCount(0);
});
