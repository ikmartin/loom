import { describe, expect, it } from 'vitest';
import { render } from 'svelte/server';
import Page from '../../src/routes/+page.svelte';

describe('the page', () => {
	it('renders an empty main', () => {
		expect(render(Page).body).toContain('<main></main>');
	});
});
