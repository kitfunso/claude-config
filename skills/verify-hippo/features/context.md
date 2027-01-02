# Context

Context prints the memory block an agent gets at session start or on each prompt: the strongest project memories within a budget, or only pinned ones, plus memories matching the user's prompt when a hook payload carries one.

## Sub-features

- `context-plain` prints `## Project Memory (<n> entries, <t> tokens)` with one bullet per memory and a `Memory state:` line.
- `context-pinned` limits the block to pinned memories (`--pinned-only`), with `--include-recent <n>` adding the last writes.
- `context-hook` reads a UserPromptSubmit payload on stdin and returns Claude Code hook JSON with a `## Prompt-Relevant Memory` section.
- `context-json` prints the bundle as JSON (`--format json`).
- `context-mcp` returns the bundle through the MCP tool `hippo_context`.

## How to get to it (user POV)

- Run `hippo context [--budget <n>] [--auto] [--pinned-only] [--format markdown|json|additional-context]`.
- Claude Code's UserPromptSubmit hook runs `hippo context --pinned-only --include-recent 5 --format additional-context` (`src/hooks/shared.ts`) with the prompt payload on stdin.
- Agent instruction blocks tell agents to run `hippo context --auto --budget 1500` (`src/hooks/hook-blocks.ts`).
- An agent calls the MCP tool `hippo_context` with `{"budget": ...}`.

## Driving it with hippo-iso.sh

Preconditions:

- An initialised run dir holding the error memory and the pinned memory from remember.md.

- **Plain block.** Run `iso context --budget 800`. Exit 0. stdout starts `## Project Memory (2 entries, <t> tokens)`, then bullets like `- **[verified] <marker>: the FRED cache ...** [error, path:...] (100%)`, then `Memory state: 2 memories, ...`.
- **Pinned only.** Run `iso context --pinned-only --format json`. stdout is one JSON line starting `{"query":"*"`, and `memories` holds only the pinned memory.
- **Hook payload.** Run `echo '{"prompt":"why does the FRED cache drop weekly series?","hook_event_name":"UserPromptSubmit"}' | iso context --pinned-only --include-recent 5 --format additional-context`. stdout is `{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"## Project Memory (1 entries, ...` and the `additionalContext` also holds `## Prompt-Relevant Memory (1 entries, ...` with the FRED memory.
- **Auto.** Run `iso context --auto --budget 500`. The run dir is not a git repo, so the block matches the plain one.
- **MCP entry.** Run `mcp 'hippo_context {"budget":300}'`. The reply text starts `Found <n> memories:`.

## Gotchas

- The hook output has no trailing newline. The helper adds one in the transcript; the real hook output does not have it.
- After `sleep`, `Memory state:` counts the global copies too (4 memories for 2 stored).
- `context --auto` reads git state from the cwd. To test it, `git init` inside `<run-dir>/cwd`, never in a real repo.
- `--format copilot` reads the store of the payload's `cwd`. Point that `cwd` at the run dir, never at a real project.
