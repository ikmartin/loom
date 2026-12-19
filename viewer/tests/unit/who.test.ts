import { describe, expect, it } from 'vitest';
import { who } from '../../src/lib/words/docs';
import { review } from '../../src/lib/words/review';

describe('who wrote a record', () => {
	it('names an agent’s client beside “agent” where loom knew it, and nothing where it did not', () => {
		expect(who('agent', '', '', 'Codex')).toBe('agent (Codex)');
		expect(who('agent', '', 'Referee', 'Claude Code')).toBe('agent (Claude Code) calling itself “Referee”');
		expect(who('agent')).toBe('agent');
		expect(who('person', '', '', 'Codex')).toBe('you');
		expect(review.kind('suggestion', 'placed', 'agent', { client: 'Codex' })).toBe('Suggestion · agent (Codex)');
		expect(review.replied('agent', '', 'Codex')).toBe('An agent (Codex) replied:');
	});
});
