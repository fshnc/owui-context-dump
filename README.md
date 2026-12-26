<img src="./banner.svg" alt="owui-context-dump banner" width="100%" />

**Compact long Open WebUI chats in place, without rewriting your stored history.** Click the sparkle icon under an assistant message to save a checkpoint; the next request sends that checkpoint and newer turns instead of the entire conversation.

## Real-world benchmark

Live Open WebUI v0.14.3 + DeepSeek session (one permanent chat per project):

| Metric | Before | After |
|---|---|---|
| Messages sent | 352 | 5 |
| Chars | ~2,948,624 | 9,349 (**99.7% reduction**) |
| Throughput | 30.1 t/s | 148.9 t/s (**~5x faster**) |

Full UI chat history stays untouched—only the model request is compacted.
## Why

Long chats accumulate irrelevant history ("context rot") and repeatedly pay uncached prefill costs. Context Dump gives you a manual, visible checkpoint instead of silently deleting messages.

## How it works

```text
Action → checkpoint appended to the clicked assistant message
Checkpoint → validated summary + durable project state
Filter inlet → replaces older request history on later turns
Sliced payload → checkpoint + system messages + newer turns
```

## 2-minute install

1. Open **Settings → Functions → Import** and import `owui_context_dump_action.json`.
2. Import `owui_context_dump_filter.json` the same way.
3. **On each function's `⋯` menu, enable Global**, or attach the Filter to your chosen model(s).
4. Work normally, then click the **sparkle icon** (`✨`) beneath an assistant message to run Context Dump[cite: 8]. Keep the tab open until the confirmation toast appears, then continue chatting.

The **Action adds a checkpoint** to the selected assistant message. The **Filter never edits stored history**; it only changes subsequent model requests.

The Filter prints a status line. The first turn after a checkpoint reads `Context dumped: 352->5 msgs (~2,948,624->9,349 chars)`; later turns that reuse the same checkpoint read `✓ Saved 347 msgs (~2.9M chars skipped)` so a reused checkpoint does not look like a fresh dump on every message. Summaries use the `summary_model` Valve if set, otherwise the chat's currently selected model (not the clicked message's historical model).

Requires Open WebUI with Function Actions and Filters. Tested with v0.14.3.

## Optional preset

For a project-notes and graph-oriented workflow, paste this into the Action's `continuation_instructions` Valve:

```text
Continuation instructions:
1. Read <root>\AGENTS.md, then <root>\SESSION_STATE.md, then only the routed CONTEXT.md.
2. Follow existing graphify/ICM routing; do not create or rewrite those artifacts unnecessarily.
3. Reconcile proposed changes with Desktop Commander if available, then read files back.
4. Re-check current files/tests and continue from the next queue item, or ask if null.
```

The shipped default is generic and contains no project-specific filenames or tools.

## Recommended pairing

For long-running coding projects, Context Dump works best alongside:

- **[icm-architect](https://github.com/RinDig/icm-architect)** — keeps project context and routing structured across sessions.
- **[graphify](https://github.com/Graphify-Labs/graphify)** — provides fast codebase/context graph lookup so checkpoints stay lightweight.

## Safety & honest limitations

- Summaries use strict JSON and verbatim quote validation; secret redaction reduces accidental credential forwarding. It is not a complete secrets scanner.
- **LLM checkpoints are lossy compression.** Review important decisions, file paths and unfinished work; quote grounding cannot guarantee perfect retention.
- Tested with Open WebUI v0.14.3 and DeepSeek. Other providers are welcome; compatibility is not guaranteed.
- Persistence is client-side: keep the tab open until the success notification fires.
- Checkpoint markers only count on standalone, non-fenced lines in plain assistant messages. Empty tool replies are preserved and tool calls are paired before returning a request.

## Development

Python 3.12+; runtime dependencies are Pydantic and lazy Open WebUI imports. No external services.

```sh
python -m pip install pydantic
python export_functions.py
python export_functions.py --check
python test_owui_context_dump.py
```

Latest local run: **26/26 passed**.

## Future ideas

- Dry-run preview of message/character savings.
- Optional context-pressure nudge.
- Portable cross-chat checkpoint export.

## License

MIT © 2026 [fshnc](LICENSE).
