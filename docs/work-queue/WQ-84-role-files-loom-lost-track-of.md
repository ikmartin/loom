# WQ-84 · Role files loom lost track of

**Repo:** loom

## Trigger

The person says that a role kept a line loom wrote after they changed who starts with loom's orientation, or lost a line of their own.

## Why deferred

Nobody has said so: a review found these by looking for trouble, and under "Every agent" Settings names each role whose file still opts out, so a leftover `omitClaudeMd: true` is seen there. Loom knows the lines it wrote in `.claude/agents/` by the file's path and the line's text, kept in `.loom/roles.json`.

- **A renamed role file** has no record under its new name, so loom's line there counts as the person's and stays when the choice changes.
- **A copied one** carries loom's line with no record of it, likewise.
- **One file under two names**, by a link inside the quilt, is listed twice, and a switch by one name is recorded under that name alone.
- **A line of the person's identical to one loom wrote**, typed after they deleted loom's, is taken for loom's and taken back with it.

## Rough design

Keep in the record the role's `name` beside its path, and look a file without a record up by its name; name a linked file by its resolved path. A mark in the file would follow a rename and a copy, but Claude Code ignores `omitClaudeMd: true` with a comment after it wherever the description holds an unquoted `: `, and a comment on a line of its own makes every switch two lines.

## Blast radius

`loom/src/loom/roles.py` alone.
