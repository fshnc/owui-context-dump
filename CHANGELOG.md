# Changelog

## 0.2.1 - 2026

- Partial validation recovery: after the repair retry, drop only the individual items that fail quote/source_id validation (and clear an invalid `next_queue_item`) instead of aborting the whole summary. A `Dropped N unverified item(s) after quote validation.` warning is rendered in the checkpoint. Abort only on unparseable JSON or zero surviving items.
- Compact omitted-message count: the `Warnings:` block now shows `Omitted N older message(s) for length.` instead of a comma-separated list of message UUIDs.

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
