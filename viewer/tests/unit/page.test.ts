import { describe, expect, it } from 'vitest';
import { render } from 'svelte/server';
import Page from '../../src/routes/+page.svelte';

describe('the page', () => {
	it('renders the column with the four views, Docs’ reader and the foot, waiting for the server', () => {
		const body = render(Page).body;
		for (const view of ['docs', 'library', 'web', 'review']) expect(body).toContain(`data-view="${view}"`);
		expect(body).toMatch(/aria-current="page" data-view="docs"/);
		expect(body).toContain('class="reader pages');
		expect(body).toContain('connecting');
		expect(body).toContain('<footer');
	});
});
