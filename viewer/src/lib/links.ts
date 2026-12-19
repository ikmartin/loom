// The links of a PDF's pages (`pdf.ts`): what a link annotation leads to, the height a destination names on its page, and the file of the quilt a link to a file names.

/** Where a link leads: a place in the PDF, by name or explicit destination; a web address; or a file, as the PDF writes its path. */
export type Target = { to: 'place'; dest: string | unknown[] } | { to: 'web'; url: string } | { to: 'file'; raw: string };

/** What a link annotation as PDF.js reads it leads to; null for any other annotation, or a link loom does not follow (a form's action, an attachment). PDF.js gives `url` only for an absolute web, mail or telephone address, and the address as written in `unsafeUrl` for every link to a file (`run:`, a relative path, GoToR, Launch). */
export function targetOf(a: { subtype?: string; dest?: unknown; url?: unknown; unsafeUrl?: unknown }): Target | null {
	if (a.subtype !== 'Link') return null;
	if (typeof a.dest === 'string' || Array.isArray(a.dest)) return { to: 'place', dest: a.dest };
	if (typeof a.url === 'string' && a.url) return { to: 'web', url: a.url };
	if (typeof a.unsafeUrl === 'string' && a.unsafeUrl) return { to: 'file', raw: a.unsafeUrl };
	return null;
}

/** The height in PDF points that the explicit destination `dest` names on a page whose view box runs from `bottom` to `top`: XYZ's top, FitH's and FitBH's, FitR's upper edge, kept within the box; the box's top for Fit, FitB, FitV and a height left null. */
export function heightOf(dest: unknown[], bottom: number, top: number): number {
	const kind = (dest[1] as { name?: string } | null)?.name;
	const named = kind === 'XYZ' ? dest[3] : kind === 'FitH' || kind === 'FitBH' ? dest[2] : kind === 'FitR' ? dest[5] : null;
	return typeof named === 'number' && Number.isFinite(named) ? Math.max(bottom, Math.min(top, named)) : top;
}

/** The file of the quilt a link to `raw` names: a path from `folder` (the PDF's own folder, '' the quilt's top), else from the quilt's top, `run:` and `file:` set aside, and what follows `#` its anchor; `outside`, the address as written, where neither is a file `has` knows, or the path leaves the quilt. */
export function fileOf(raw: string, folder: string, has: (path: string) => boolean): { path: string; anchor: string | null } | { outside: string } {
	const [written, ...rest] = raw.replace(/^(run|file):/i, '').split('#');
	let path = written;
	try {
		path = decodeURIComponent(written);
	} catch {
		// a lone % is a character of the name
	}
	const anchor = rest.join('#') || null;
	if (!path || path.startsWith('/') || path.startsWith('~') || /^[a-z]:[\\/]/i.test(path)) return { outside: raw };
	for (const from of new Set([folder, ''])) {
		const at = joined(from, path);
		if (at && has(at)) return { path: at, anchor };
	}
	return { outside: raw };
}

/** `path` read from the folder `from`, its `.` and `..` resolved; null where it climbs above the quilt's top. */
function joined(from: string, path: string): string | null {
	const parts: string[] = [];
	for (const part of [...from.split('/'), ...path.split(/[\\/]/)]) {
		if (part === '..') {
			if (!parts.length) return null;
			parts.pop();
		} else if (part && part !== '.') parts.push(part);
	}
	return parts.join('/') || null;
}
