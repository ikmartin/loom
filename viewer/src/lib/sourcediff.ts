// A suggestion's old and new LaTeX as git shows a diff: whole lines kept, removed and added, and within each run of changed lines the tokens that changed (a command, a word, a symbol), so a change inside a formula reads as plainly as one in prose.

import { diff } from './tex';

/** A piece of a line, and whether it is what changed on it. */
export type Part = [changed: boolean, text: string];
/** A line kept (' '), removed ('-') or added ('+'), in parts; or a run of `skipped` kept lines left out ('…'). */
export type Row = { sign: ' ' | '-' | '+'; parts: Part[] } | { sign: '…'; skipped: number };

/** Kept lines shown either side of a change; a longer run between two changes is cut to these. */
export const CONTEXT = 3;
/** A token no source holds, standing for a line's end while a run of lines is diffed token by token. */
const BREAK = '';
/** A token of LaTeX: a control word, a control symbol, a run of letters or digits, a run of space, or one other character. */
const TOKEN = /\\[A-Za-z]+|\\[^A-Za-z]|[\p{L}\p{N}]+|\s+|./gsu;

/** The lines of `a` and `b` as kept (0), removed (-1) and added (1), by their longest common run; a line's trailing space is not compared. */
function lines(a: string[], b: string[]): [number, string][] {
	const same = (x: string, y: string) => x.trimEnd() === y.trimEnd();
	const L = Array.from({ length: a.length + 1 }, () => new Uint32Array(b.length + 1));
	for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) L[i][j] = same(a[i], b[j]) ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
	const out: [number, string][] = [];
	for (let i = 0, j = 0; i < a.length || j < b.length; ) {
		if (i < a.length && j < b.length && same(a[i], b[j])) out.push([0, b[(i++, j++)]]);
		else if (i < a.length && (j === b.length || L[i + 1][j] >= L[i][j + 1])) out.push([-1, a[i++]]);
		else out.push([1, b[j++]]);
	}
	return out;
}

/** Parts in a row, a run of space between two changed parts taken into them, and neighbours alike joined. */
function joined(parts: Part[]): Part[] {
	const out: Part[] = [];
	parts.forEach(([changed, text], k) => {
		const between = !changed && !text.trim() && parts[k - 1]?.[0] && parts[k + 1]?.[0];
		const c = changed || !!between;
		const last = out[out.length - 1];
		if (last && last[0] === c) last[1] += text;
		else out.push([c, text]);
	});
	return out;
}

/** A run of removed lines `was` and added lines `now` as rows, each line's changed tokens marked; a side with no lines is wholly changed. */
function hunk(was: string[], now: string[]): Row[] {
	if (!was.length || !now.length) return [...was.map((l): Row => ({ sign: '-', parts: [[true, l]] })), ...now.map((l): Row => ({ sign: '+', parts: [[true, l]] }))];
	const tokens = (ls: string[]) => ls.flatMap((l, k) => [...(k ? [BREAK] : []), ...(l.match(TOKEN) ?? [])]);
	const ops = diff(tokens(was), tokens(now));
	const side = (keep: number, sign: '-' | '+'): Row[] => {
		const rows: Part[][] = [[]];
		for (const [op, t] of ops) {
			if (op !== 0 && op !== keep) continue;
			if (t === BREAK) rows.push([]);
			else rows[rows.length - 1].push([op !== 0, t]);
		}
		return rows.map((parts) => ({ sign, parts: joined(parts) }));
	};
	return [...side(-1, '-'), ...side(1, '+')];
}

/** How `was` became `now`, as git shows it: each run of changed lines as its removed lines then its added ones, and of the kept lines only `context` either side of a change, each longer run between left out as one row. */
export function sourceDiff(was: string, now: string, context = CONTEXT): Row[] {
	const ops = lines(was.split('\n'), now.split('\n'));
	const out: Row[] = [];
	for (let k = 0; k < ops.length; ) {
		if (ops[k][0] !== 0) {
			const [removed, added]: [string[], string[]] = [[], []];
			for (; k < ops.length && ops[k][0] !== 0; k++) (ops[k][0] < 0 ? removed : added).push(ops[k][1]);
			out.push(...hunk(removed, added));
			continue;
		}
		const start = k;
		while (k < ops.length && ops[k][0] === 0) k++;
		const kept = ops.slice(start, k).map((o) => o[1]);
		const [head, tail] = [start === 0 ? 0 : context, k === ops.length ? 0 : context];
		const shown = (l: string): Row => ({ sign: ' ', parts: [[false, l]] });
		if (kept.length <= head + tail + 1) out.push(...kept.map(shown));
		else out.push(...kept.slice(0, head).map(shown), { sign: '…', skipped: kept.length - head - tail }, ...kept.slice(kept.length - tail).map(shown));
	}
	return out;
}
