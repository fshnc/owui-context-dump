# Graph Report - owui_context_dump  (2026-12-26)

## Corpus Check
- 10 files · ~17,426 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 2)

## Summary
- 193 nodes · 359 edges · 12 communities (10 shown, 2 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 11 edges (avg confidence: 0.79)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `5eb490b7`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- owui_context_dump_filter.py
- owui_context_dump_action.py
- ._run
- export_functions.py
- completion
- test_owui_context_dump.py
- README.md
- run_filter
- Changelog
- install_fake_open_webui
- make_emitter
- test_action_sticky_project_lookup

## God Nodes (most connected - your core abstractions)
1. `completion()` - 12 edges
2. `run_filter()` - 12 edges
3. `run_action()` - 11 edges
4. `build_incremental_records()` - 9 edges
5. `Action` - 8 edges
6. `_is_checkpoint_message()` - 8 edges
7. `make_body()` - 8 edges
8. `checkpoint_message()` - 8 edges
9. `content_to_text()` - 7 edges
10. `sanitize_message()` - 7 edges

## Surprising Connections (you probably didn't know these)
- `_item_errors()` --calls--> `normalize_ws()`  [EXTRACTED]
  owui_context_dump_action.py → owui_context_dump_action.py  _Bridges community 1 → community 2_
- `_get_content_from_completion()` --calls--> `json`  [EXTRACTED]
  owui_context_dump_action.py →   _Bridges community 2 → community 3_
- `_serialized_length()` --calls--> `json`  [EXTRACTED]
  owui_context_dump_filter.py →   _Bridges community 0 → community 3_
- `test_action_sticky_project_lookup()` --calls--> `completion()`  [EXTRACTED]
  test_owui_context_dump.py → test_owui_context_dump.py  _Bridges community 4 → community 11_
- `test_summary_model_valve_beats_active_model()` --calls--> `completion()`  [EXTRACTED]
  test_owui_context_dump.py → test_owui_context_dump.py  _Bridges community 4 → community 10_

## Import Cycles
- None detected.

## Communities (12 total, 2 thin omitted)

### Community 0 - "owui_context_dump_filter.py"
Cohesion: 0.10
Nodes (18): build_compacted(), content_to_text(), extract_dump_payload(), Filter, Valves, find_latest_checkpoint_index(), _has_body(), has_dump_markers() (+10 more)

### Community 1 - "owui_context_dump_action.py"
Cohesion: 0.10
Nodes (24): _attr(), _budget(), build_checkpoint_block(), build_incremental_records(), build_payload(), build_plain_records(), content_to_text(), extract_dump_payload() (+16 more)

### Community 2 - "._run"
Cohesion: 0.16
Nodes (9): Action, Valves, append_checkpoint_block(), _collect_status_values(), _get_content_from_completion(), HandoffError, _item_errors(), prune_invalid_items() (+1 more)

### Community 3 - "export_functions.py"
Cohesion: 0.11
Nodes (14): build(), main(), jobs, test, name, on, pull_request, push (+6 more)

### Community 4 - "completion"
Cohesion: 0.22
Nodes (17): completion(), make_body(), notifications(), run_action(), test_action_incremental_slicing(), responder(), test_active_chat_model_wins_over_clicked_message_model(), responder() (+9 more)

### Community 5 - "test_owui_context_dump.py"
Cohesion: 0.13
Nodes (3): load_module(), raw_checkpoint_block(), test_checkpoint_requires_plain_assistant_top_level()

### Community 6 - "README.md"
Cohesion: 0.18
Nodes (10): 2-minute install, Development, Future ideas, How it works, License, Optional preset, Real-world benchmark, Recommended pairing (+2 more)

### Community 7 - "run_filter"
Cohesion: 0.31
Nodes (10): checkpoint_message(), run_filter(), test_deepseek_empty_tool_orphan_regression_fixture(), test_filter_empty_assistant_with_valid_tool_pair_preserved(), test_filter_empty_tool_content_preserved(), test_filter_leading_orphaned_tool_dropped_ack_inserted(), test_filter_multi_dump_uses_latest(), test_filter_noop_without_dump() (+2 more)

### Community 8 - "Changelog"
Cohesion: 0.33
Nodes (5): 0.1.0 - 2026, 0.1.1 - 2026, 0.2.0 - 2026, 0.2.1 - 2026, Changelog

### Community 10 - "make_emitter"
Cohesion: 0.40
Nodes (3): make_emitter(), test_filter_exception_visible_and_sanitized(), test_summary_model_valve_beats_active_model()

## Knowledge Gaps
- **2 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Action` connect `._run` to `owui_context_dump_action.py`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **Should `owui_context_dump_filter.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09672830725462304 - nodes in this community are weakly interconnected._
- **Should `owui_context_dump_action.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1006006006006006 - nodes in this community are weakly interconnected._
- **Should `export_functions.py` be split into smaller, more focused modules?**
  _Cohesion score 0.10952380952380952 - nodes in this community are weakly interconnected._
- **Should `test_owui_context_dump.py` be split into smaller, more focused modules?**
  _Cohesion score 0.13333333333333333 - nodes in this community are weakly interconnected._