import { describe, expect, it } from 'vitest';
import { docs } from '../../src/lib/words/docs';
import { settings } from '../../src/lib/words/settings';

describe('what a widget’s bar says it was kept from', () => {
	const said = docs.widget.blocked;
	it('names the switch for https sites alone, which are all it lets a widget reach', () => {
		expect(said(['https://a.example'], false)).toBe(`Kept from reaching https://a.example. “${settings.widgets}”, in Settings › Web connections, would let it. It can also list that site for this quilt alone.`);
		expect(said(['http://a.example', 'wss://b.example'], false)).not.toContain(settings.widgets);
		expect(said(['http://a.example', 'https://b.example'], false)).toContain(`“${settings.widgets}”, in Settings › Web connections, would let it reach https://b.example. It can also list that site for this quilt alone.`);
		expect(said(['http://a.example'], true)).toBe('Kept from reaching http://a.example. A widget reaches this quilt’s files and, where you let it, https sites, and nothing else.');
	});
});
