// What Review's card of a proposed work holds between its openings: its details as arXiv or doi.org gave them when it was first opened (`/api/library/lookup`, under the person's switches), the BibTeX the person corrected, and which form is open, Same as or Decline. Add sends what the card shows; a card never opened sends nothing, and loom serve looks the work up itself.

import { send, type Item, type ProposedRow } from './api';

/** How the look-up stands: running, `found`, or why it gave nothing (`off`, `missing`, `unanswered`, or `serve` where loom serve did not answer). */
export type Looked = { state: string; row?: ProposedRow };

class Proposing {
	looked = $state<Record<string, Looked>>({});
	drafts = $state<Record<string, string>>({});
	/** The form open on each card: `same`, `decline`, or none. */
	form = $state<Record<string, string>>({});

	/** Look the work up, once unless `again`; a work with no arXiv number or DOI is shown as the agents gave it. */
	async look(item: Item, again = false): Promise<void> {
		if (!item.lookup || (this.looked[item.id] && !again)) return;
		this.looked[item.id] = { state: 'looking' };
		const got = await send('/api/library/lookup', { kind: item.lookup[0], values: [item.lookup[1]] });
		const said = (got.ok ? (got.body.rows as (ProposedRow & { state: string })[])[0] : null) ?? { state: 'serve' };
		this.looked[item.id] = said.state === 'found' ? { state: 'found', row: said as ProposedRow } : { state: said.state };
	}

	/** The row the card shows: arXiv's or doi.org's, else the agents'. */
	shown = (item: Item): ProposedRow | undefined => this.looked[item.id]?.row ?? item.row;
	/** The BibTeX in the card's field: as the person left it, else as shown. */
	draft = (item: Item) => this.drafts[item.id] ?? this.shown(item)?.entry ?? '';

	/** What Add sends: the entry the person corrected, else the one looked up, else nothing. */
	sent(item: Item): object {
		const shown = this.shown(item);
		if (this.drafts[item.id] !== undefined && this.drafts[item.id] !== shown?.entry) return { entry: this.drafts[item.id], from: 'you' };
		return this.looked[item.id]?.row ? { entry: shown!.entry, from: shown!.from } : {};
	}
}

export const proposing = new Proposing();
