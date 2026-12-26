# Changelog

## 0.2.2 - 2026

- Filter status wording: the first turn after a checkpoint still reports `Context dumped: A->B msgs (~X->Y chars)`. Later turns that reuse the same checkpoint now report `✓ Saved N msgs (~Nk chars skipped)` (chars formatted as `k` / `M`), so a reused checkpoint no longer reads like a fresh dump every turn.

## 0.2.1 - 2026

- Partial validation recovery: after the repair retry, drop only the individual items that fail quote/source_id validation (and clear an invalid `next_queue_item`) instead of aborting the whole summary. A `Dropped N unverified item(s) after quote validation.` warning is rendered in the checkpoint. Abort only on unparseable JSON or zero surviving items.
- Compact omitted-message count: the `Warnings:` block now shows `Omitted N older message(s) for length.` instead of a comma-separated list of message UUIDs.
- Summary model now follows the active chat model: clicking the action on an older reply no longer routes to that reply's historical model. Priority is `summary_model` Valve, then the chat's current model selection, then `body["model"]`.

## 0.2.0 - 2026

- Preserve prior checkpoints in full and instruct full-state rollups.
- Add schema tags, compact evidence-free rendering and generic continuation defaults.
- Preserve strict marker detection and tool-pairing repairs; improve tool-aware character counts.
- Add fail-visible filter errors, regression tests, export checks, CI and public documentation.

## 0.1.1 - 2026

- Preserve empty tool messages and repair unmatched tool calls/replies.
- Recognize checkpoints only in plain assistant messages with standalone, non-fenced markers.

## 0.1.0 - 2026

- Initial Action/Filter checkpoint pair with incremental slicing, sticky project lookup and quote validation.
