// A run an HTML file of the quilt asks for, read from its message: what the viewer then shows and files is this alone, all text, whatever the page does after.

/** The HTML file that asks, its words, and each value by its name. */
export type Run = { file: string; says: string; values: [string, string][] };
/** What is wrong with a message that asks for one, in the bar's words. */
export type Wrong = 'file' | 'words' | 'values' | 'unseen';

/** The bounds `loom.records` files within (`LONGEST`, `MOST`), which refuses what is past them. */
export const WORDS = 300;
export const NAME = 30;
export const VALUE = 80;
export const MOST = 12;
/** What no text holds: a control, a line break, a bidirectional or other mark that shows as nothing, a space of another width. */
const UNSEEN = /\p{C}|(?! )\p{Z}|\p{Default_Ignorable_Code_Point}|⠀/u;

/** The run the page at `file` asks for by `said`, or what is wrong with it. */
export function asked(file: string, said: { says?: unknown; values?: unknown }): Run | Wrong {
	const { says, values = {} } = said;
	if (file.length > WORDS || UNSEEN.test(file)) return 'file';
	if (typeof says !== 'string' || !says.trim() || says.length > WORDS) return 'words';
	if (typeof values !== 'object' || values === null || Object.getPrototypeOf(values) !== Object.prototype) return 'values';
	const named = Object.entries(values).map(([k, v]): [string, string] => [k, ['string', 'number', 'boolean'].includes(typeof v) ? String(v) : '\n']);
	if (named.length > MOST || named.some(([k, v]) => !k.trim() || k.length > NAME || v === '\n' || v.length > VALUE)) return 'values';
	return [says, ...named.flat()].some((x) => UNSEEN.test(x)) ? 'unseen' : { file, says, values: named };
}
