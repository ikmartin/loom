import { describe, expect, it } from 'vitest';
import { attributes, DEFAULTS, over } from '../../src/lib/mine.svelte';

describe('the person’s settings', () => {
	it('lay a change over what is kept, key by key, leaving the rest and the kept settings as they were', () => {
		const changed = over(DEFAULTS, { appearance: { theme: 'dark' }, reader: { zoom: 1.5 } });
		expect(changed.appearance).toEqual({ ...DEFAULTS.appearance, theme: 'dark' });
		expect(changed.reader).toEqual({ ...DEFAULTS.reader, zoom: 1.5 });
		expect(changed.files).toEqual(DEFAULTS.files);
		expect(DEFAULTS.appearance.theme).toBe('auto');
		expect(over({}, { files: { hide_aux: false } })).toEqual({ files: { hide_aux: false } });
	});

	it('set the theme on <html> only where it is not Auto, and dark pages only where the dark theme shows', () => {
		expect(attributes(DEFAULTS.appearance, false)).toEqual({ 'data-theme': null, 'data-face': 'serif', 'data-size': 'medium', 'data-width': 'medium', 'data-pages': null, 'data-dark': null });
		const dark = { ...DEFAULTS.appearance, theme: 'dark' as const, dark_pages: true };
		expect(attributes(dark, true)['data-pages']).toBe('dark');
		expect(attributes({ ...dark, theme: 'light' }, false)['data-pages']).toBeNull();
		expect(attributes({ ...dark, theme: 'auto' }, true)).toMatchObject({ 'data-theme': null, 'data-pages': 'dark' });
	});
});
