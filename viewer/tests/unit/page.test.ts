import { describe, expect, it } from 'vitest';
import { render } from 'svelte/server';
import Page from '../../src/routes/+page.svelte';
import { mine } from '../../src/lib/mine.svelte';

describe('the page', () => {
	it('draws nothing until the person’s settings are read, so it draws once in their theme and at their zoom', () => {
		expect(render(Page).body).not.toContain('data-view');
	});

	it('renders the column with the four views, and Docs’ reader, waiting for the server, and says nothing of a server not answering before it has failed to', () => {
		mine.loaded = true;
		const body = render(Page).body;
		for (const view of ['docs', 'library', 'web', 'review']) expect(body).toContain(`data-view="${view}"`);
		expect(body).toMatch(/aria-current="page" data-view="docs"/);
		expect(body).toContain('role="tablist');
		expect(body).toContain('connecting');
		expect(body).not.toContain('loom serve is not answering');
	});
});
