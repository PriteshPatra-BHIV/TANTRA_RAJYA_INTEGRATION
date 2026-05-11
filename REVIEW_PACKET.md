# REVIEW_PACKET.md

---

## 1. Entry Point

```
analyzer/analyze_blockage.py → analyze_and_recommend(input_data)
```

Call with the INPUT CONTRACT dict. Returns the TANTRA OUTPUT CONTRACT dict.
On invalid input: returns `{ "status": "FAIL", "reason": "INVALID_INPUT_CONTRACT", "trace_id": "" }`.

---

## 2. Core Flow

```
analyzer/analyze_blockage.py       ← orchestrator: validates input, calls all phases in order
analyzer/root_cause_tracer.py      ← Phase 2: anchored to unsatisfied_dependencies, BFS for deepening
analyzer/action_generator.py       ← Phase 4: single UNBLOCK_DEPENDENCY signal for bottleneck root cause
analyzer/output_structurer.py      ← Phase 5: assembles TANTRA output with severity + timestamp
```

Full pipeline inside `analyze_and_recommend`:

```
input_data (must include trace_id + execution_id)
  │
  ├─ _validate()             → FAIL CLOSED if trace_id or execution_id missing/wrong type
  ├─ Phase 1   detect_blocked_tasks()      → blocked_task_ids
  ├─ Phase 2   trace_root_causes()         → root_causes (internal map)
  ├─ Phase 3   detect_bottleneck()         → bottleneck
  ├─ Phase 4   generate_actions()          → single resolution signal
  └─ Phase 5   structure_output()          → TANTRA output
```

---

## 3. Input → Output Contract

### Input (REQUIRED: trace_id + execution_id)
```json
{
  "trace_id": "upstream-trace-001",
  "execution_id": "exec-001",
  "tasks": [
    { "task_id": "T1", "depends_on": [] },
    { "task_id": "T2", "depends_on": ["T1"] },
    { "task_id": "T3", "depends_on": ["T2"] }
  ],
  "constraint_results": [
    { "task_id": "T1", "is_valid": false, "unsatisfied_dependencies": [] },
    { "task_id": "T2", "is_valid": false, "unsatisfied_dependencies": ["T1"] },
    { "task_id": "T3", "is_valid": true,  "unsatisfied_dependencies": [] }
  ],
  "propagation_results": [
    { "task_id": "T1", "affected_tasks": ["T2", "T3"], "impact_score": 10 },
    { "task_id": "T2", "affected_tasks": ["T3"],       "impact_score": 4  }
  ]
}
```

### Output (TANTRA contract — no transformation needed)
```json
{
  "trace_id": "upstream-trace-001",
  "execution_id": "exec-001",
  "root_cause": "T1",
  "resolution_signal": "UNBLOCK_DEPENDENCY:T1",
  "impact_score": 10,
  "severity": "HIGH",
  "timestamp": "2025-01-01T12:00:00Z"
}
```

### Failure Response (fail-closed)
```json
{
  "status": "FAIL",
  "reason": "INVALID_INPUT_CONTRACT",
  "trace_id": ""
}
```

---

## 4. Severity Mapping (deterministic, zero interpretation)

| Condition              | Severity |
|------------------------|----------|
| impact_score < 3       | LOW      |
| 3 ≤ impact_score < 10  | MEDIUM   |
| impact_score ≥ 10      | HIGH     |

---

## 5. What Was Built

| File | Phase | Responsibility |
|------|-------|----------------|
| `blocked_task_detector.py` | 1  | Scan constraint_results, return sorted blocked task IDs |
| `root_cause_tracer.py`     | 2  | Anchor to unsatisfied_dependencies[0]; BFS only for deepening |
| `bottleneck_detector.py`   | 3  | Max impact_score among blocked tasks, tie-break by task_id |
| `action_generator.py`      | 4  | Single `UNBLOCK_DEPENDENCY:<task_id>` signal for bottleneck root cause |
| `output_structurer.py`     | 5  | Assemble TANTRA output: trace_id passthrough, impact_score, severity, timestamp |
| `analyze_blockage.py`      | —  | Entry point: fail-closed validation, wires all phases end-to-end |

### Removed (non-essential internal fields)
- `propagation_trace` — removed from output
- `blocked_tasks` — removed from output
- `summary` — removed from output
- `aggregator.py` — no longer part of output pipeline
- `impact_mapper.py` — no longer part of output pipeline
- Internal `trace_id` generation — removed; trace_id accepted from input only

---

## 6. Failure Mode Enforcement

| Condition | Response |
|-----------|----------|
| `trace_id` missing | `FAIL / INVALID_INPUT_CONTRACT` |
| `execution_id` missing | `FAIL / INVALID_INPUT_CONTRACT` |
| `trace_id` wrong type | `FAIL / INVALID_INPUT_CONTRACT` |
| `execution_id` wrong type | `FAIL / INVALID_INPUT_CONTRACT` |
| Non-dict input | `FAIL / INVALID_INPUT_CONTRACT` |

---

## 7. Edge Case Behaviour

| Case | Behaviour |
|------|-----------| 
| No blocked tasks | `root_cause: null`, `resolution_signal: null`, `impact_score: 0`, `severity: LOW` |
| All tasks blocked | Highest score wins bottleneck, single signal emitted |
| Deep chain (T5→T4→T3→T2→T1) | All trace root cause back to T1; `UNBLOCK_DEPENDENCY:T1` |
| Multiple root causes | Top-level `root_cause` = bottleneck's root cause only |
| Circular dependency (T1↔T2) | `visited` set breaks loop; output deterministic |
| Self dependency (T1→T1) | `visited` set breaks loop; `root_cause = T1` |
| Missing dependency (T2→GHOST) | GHOST returned as root cause |
| Disconnected components | Bottleneck's root cause wins top-level |
| Task missing from propagation | `impact_score` defaults to 0 |

---

## 8. Determinism Proof

Every fixture run 10 times. All 10 outputs serialized with `json.dumps(sort_keys=True)` (timestamp excluded).
Every run produces a byte-for-byte identical string.

```
test_determinism_normal_mixed            10/10 identical
test_determinism_no_blocked_tasks        10/10 identical
test_determinism_all_tasks_blocked       10/10 identical
test_determinism_deep_chain              10/10 identical
test_determinism_circular_dependency     10/10 identical
test_determinism_self_dependency         10/10 identical
test_determinism_missing_dependency      10/10 identical
test_determinism_disconnected_components 10/10 identical
test_determinism_multiple_root_causes    10/10 identical
test_input_not_mutated                   input unchanged after call
```

Determinism guaranteed by:
- `sorted()` on all list outputs
- `max(..., key=lambda)` with lexicographic tie-break
- `trace_id` passed through from input — no generation, no randomness
- Severity derived purely from `impact_score` — no interpretation
- No global state

---

**Total: 109/109 tests passing across all phases (85 phase tests + 24 TANTRA convergence).**

---

## 9. TANTRA Convergence — Full Chain Execution

### Chain

```
SETU/Input
  → KESHAV  (analyzer/analyze_blockage.py)
  → RAJYA   (tantra/rajya.py)
  → Sarathi (tantra/sarathi.py)
  → Core    (tantra/core.py)
  → Bucket  (tantra/bucket.py)
```

Observability (read-only, never mutates output):
```
InsightFlow (tantra/insightflow.py) — emits structured events at KESHAV layer
```

### Layer Contracts

| Layer | File | Responsibility |
|-------|------|----------------|
| KESHAV | `analyzer/analyze_blockage.py` | Produces TANTRA output contract |
| RAJYA | `tantra/rajya.py` | Consumes KESHAV output directly — zero transformation |
| Sarathi | `tantra/sarathi.py` | Reads `resolution_signal`, emits enforcement record |
| Core | `tantra/core.py` | Executes action from Sarathi |
| Bucket | `tantra/bucket.py` | Stores verifiable truth — write only on success; thread-safe |
| InsightFlow | `tantra/insightflow.py` | Read-only observability — emits structured events; thread-safe |
| Pipeline | `tantra/pipeline.py` | Wires all layers; fail-closed at every step |

### Zero Transformation Proof

RAJYA returns the exact same object reference as KESHAV output:
```python
assert result["rajya_output"] is result["keshav_output"]
```
No adapter, no schema mapping, no field renaming.

### Trace Continuity Proof

`trace_id` is asserted identical at every layer:
```
Input == KESHAV == RAJYA == Sarathi == Core == Bucket == InsightFlow
```
Test: `test_trace_id_identical_across_all_layers` — PASS

### Deterministic Replay Proof (10 runs)

```
test_deterministic_replay_10_runs          10/10 identical
test_deterministic_replay_bucket_identical 10/10 identical Bucket truth
```

Same input → byte-for-byte identical output (timestamp excluded) across all 10 runs.

### Parallel Execution Proof (5 concurrent flows)

```
test_rajya_five_parallel_traces   5/5 concurrent flows — all OK, all distinct trace_ids
```

### Failure Cases

| Case | Trigger | Behavior |
|------|---------|----------|
| Missing `trace_id` | `{"execution_id": "x"}` | FAIL, no Bucket write |
| Invalid schema | `"not-a-dict"` | FAIL, no Bucket write |
| Corrupted propagation | `trace_id` omitted from payload | FAIL, no Bucket write |

All 3 failures:
- Visible in InsightFlow as `FAILURE` events
- No partial execution (Sarathi, Core = None)
- No write to Bucket

### Bucket Verification

Successful runs:
- Written to Bucket keyed by `trace_id`
- Retrievable via `bucket.read(trace_id)`
- Contains full `keshav_output` + `core_output`
- Truth is reconstructable: `root_cause`, `resolution_signal`, `impact_score`, `severity` all present
- Thread-safe: all mutations protected by `threading.Lock()`

### Pipeline Fail-Closed Branch Coverage

| Test | Layer | Trigger | Result |
|------|-------|---------|--------|
| `test_pipeline_rajya_trace_mismatch_is_fail_closed` | RAJYA | `ValueError` on trace_id mismatch | FAIL, no Bucket write |
| `test_pipeline_sarathi_failure_is_fail_closed` | Sarathi | `ValueError` raised | FAIL, no Bucket write |
| `test_pipeline_core_failure_is_fail_closed` | Core | `ValueError` raised | FAIL, no Bucket write |

### TANTRA Convergence Test Results

```
Phase 1 — RAJYA Integration
  test_rajya_consumes_keshav_output_without_failure   PASS
  test_rajya_five_parallel_traces                     PASS (5 concurrent)

Phase 2 — InsightFlow Observability
  test_insightflow_emits_structured_event             PASS
  test_insightflow_does_not_mutate_keshav_output      PASS
  test_insightflow_shows_failure_event                PASS

Phase 3 — Full TANTRA Chain
  test_full_tantra_chain_all_layers_active            PASS
  test_full_chain_keshav_output_contract              PASS
  test_full_chain_sarathi_consumes_resolution_signal  PASS
  test_full_chain_core_executes_action                PASS

Phase 4 — Trace Continuity
  test_trace_id_identical_across_all_layers           PASS
  test_trace_id_in_insightflow_event                  PASS

Phase 5 — Deterministic Replay
  test_deterministic_replay_10_runs                   PASS (10/10)
  test_deterministic_replay_bucket_identical          PASS (10/10)

Phase 6 — Failure + Truth Verification
  test_failure_missing_trace_id_fail_closed           PASS
  test_failure_invalid_schema_fail_closed             PASS
  test_failure_corrupted_propagation_no_bucket_write  PASS
  test_failures_visible_in_insightflow                PASS
  test_no_partial_execution_on_failure                PASS
  test_successful_run_stored_in_bucket                PASS
  test_bucket_truth_reconstructable                   PASS
  test_failed_runs_not_in_bucket                      PASS

Pipeline Branch Coverage
  test_pipeline_rajya_trace_mismatch_is_fail_closed   PASS
  test_pipeline_sarathi_failure_is_fail_closed        PASS
  test_pipeline_core_failure_is_fail_closed           PASS

Total: 24/24 TANTRA convergence tests passing
```

---

## 10. Layer Contract Tests

Covers all fail-closed branches across individual layers:

```
RAJYA
  test_rajya_rejects_keshav_fail_status               PASS  (L18)
  test_rajya_rejects_missing_trace_id                 PASS  (L22)
  test_rajya_rejects_trace_id_mismatch                PASS  (L24)

Sarathi
  test_sarathi_rejects_missing_trace_id               PASS  (L18)

Core
  test_core_rejects_missing_trace_id                  PASS  (L18)

Bucket
  test_bucket_rejects_missing_trace_id                PASS  (L23)

root_cause_tracer
  test_root_cause_tracer_missing_dep_not_in_known_tasks   PASS  (L47)
  test_root_cause_tracer_bfs_hits_unknown_dep             PASS  (L74)
  test_root_cause_tracer_unsatisfied_dep_is_valid_in_known_tasks  PASS  (L47)

Total: 9/9 layer contract tests passing
```

---

## 11. API Layer

```
api.py — Flask wrapper for the full TANTRA pipeline
```

| Method | Path | Description |
|--------|------|-------------|
| POST | `/analyze` | Run full TANTRA pipeline, returns KESHAV output contract |
| GET  | `/health`  | Liveness check — returns `{"status": "OK", "service": "KESHAV"}` |

Additional HTTP responses:
- `415` — Content-Type is not `application/json`
- `400` — Malformed JSON body (`INVALID_JSON`)
- `400` — Pipeline FAIL (returns `keshav_output` FAIL contract)
- `200` — Pipeline OK (returns `keshav_output` TANTRA contract)
