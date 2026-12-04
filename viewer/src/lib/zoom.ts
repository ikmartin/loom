// The reader's zoom: pixels to a PDF point, within bounds, stepped by a tenth up or down and named as a percentage.

export const MIN_ZOOM = 0.25;
export const MAX_ZOOM = 5;

/** A zoom within the bounds, to the percent. */
export function clampZoom(z: number): number {
	return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(z * 100) / 100));
}

/** The zoom one step in (`1`) or out (`-1`) from `z`: the next whole ten percent at least five percent away, so a step from a fitted zoom such as 189% is always seen. */
export function stepZoom(z: number, by: 1 | -1): number {
	const tens = (z + by * 0.05) * 10;
	return clampZoom((by > 0 ? Math.ceil(tens - 1e-6) : Math.floor(tens + 1e-6)) / 10);
}

/** A zoom as the bar shows it. */
export function percent(z: number): string {
	return `${Math.round(z * 100)}%`;
}
