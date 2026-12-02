import { describe, expect, it } from 'vitest';
import { render } from 'svelte/server';
import Page from '../../src/routes/+page.svelte';

describe('the page', () => {
	it('renders the view of the pages and the footer, waiting for the server', () => {
		const body = render(Page).body;
		expect(body).toContain('class="pages');
		expect(body).toContain('connecting');
		expect(body).toContain('<footer');
	});
});
