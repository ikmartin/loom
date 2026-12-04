import { describe, expect, it } from 'vitest';
import { clampZoom, MAX_ZOOM, MIN_ZOOM, percent, stepZoom } from '../../src/lib/zoom';

describe('the zoom', () => {
	it('steps to the next whole ten percent at least five away, in or out, from wherever fitting the width left it', () => {
		expect(stepZoom(1, 1)).toBe(1.1);
		expect(stepZoom(1, -1)).toBe(0.9);
		expect(stepZoom(0.87, 1)).toBe(1);
		expect(stepZoom(0.87, -1)).toBe(0.8);
		expect(stepZoom(1.89, 1)).toBe(2);
		expect(stepZoom(1.89, -1)).toBe(1.8);
		expect(stepZoom(1.81, -1)).toBe(1.7);
		expect(percent(stepZoom(1.234, 1))).toBe('130%');
	});

	it('stays within its bounds', () => {
		expect(stepZoom(MIN_ZOOM, -1)).toBe(MIN_ZOOM);
		expect(stepZoom(MAX_ZOOM, 1)).toBe(MAX_ZOOM);
		expect(clampZoom(0.01)).toBe(MIN_ZOOM);
		expect(clampZoom(1.234)).toBe(1.23);
	});
});
