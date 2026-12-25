# Stateless HTTP and CLI transport (WET-190)

This is a wire contract, not an implementation. Each operation consumes one complete [IR Board snapshot](../schemas/muse.ir.schema.json) from the caller, with no session, hidden cursor, server-side Board store, or front end. A caller that owns persistent state MUST supply its current snapshot and atomically compare the revision before installing a returned snapshot. A stateless adapter can detect disagreement with the supplied snapshot, not competing commits against a store it cannot see.

## Discovery

An HTTP implementation serves UTF-8 `text/plain` at `GET /llms.txt`, beginning with a Markdown H1 naming the service, a blockquote describing it, and a `## Contracts` list of Markdown links to this transport contract and its three schemas. Link targets MUST resolve from the discovery URL. Example, with paths illustrative and the operation paths below relative to the service root:

```text
# muse
> Stateless storyboard verification, transition, and export.

## Contracts
- [Transport v1](/specs/transport-contract.md): Operations and errors
- [Board IR](/schemas/muse.ir.schema.json): Snapshot payload
- [JSONL records](/schemas/muse.jsonl.schema.json): Wire records
- [ExportBundle](/schemas/muse.export.schema.json): Downstream handoff
```

## JSONL v1

Use UTF-8, one compact JSON object per line followed by LF, no byte order mark, blank lines, comments, or duplicate keys. Strings containing newlines escape them. The media type is `application/x-ndjson` for requests and successful HTTP responses. The [JSONL schema](../schemas/muse.jsonl.schema.json) validates a single decoded object, not the stream; resolve the sibling schema references locally by their canonical IDs.

| `type` | Payload and semantics |
| --- | --- |
| `board.snapshot` | `board` contains the complete Board; identity and revision live inside it. |
| `card.transition` | Successful transition receipt: `board_id`, resulting `board_revision`, input `based_on_revision`, `card_id`, `from_column`, `to_column`, and `kill_reason` (non-blank only for `killed`, otherwise null). |
| `gate.evaluated` | `board_id`, `board_revision`, and recomputed IR `gate`, which can include false flags. Not an execution clearance. |
| `export.emitted` | `bundle` holds the complete [ExportBundle](export-contracts.md) with its own source board, revision, and gate certificate. |

Each operation takes exactly one `board.snapshot` record as body (HTTP) or stdin up to EOF (CLI). Parameters are supplied separately; query values and path IDs use ordinary UTF-8 percent encoding, CLI values use argument boundaries. Revisions on the wire are non-negative JSON integers; query and flag revisions are unsigned decimal integers. Response record order is normative:

| Operation | HTTP | CLI arguments | Output records on success (HTTP 200 / exit 0) |
| --- | --- | --- | --- |
| Evaluate | `POST /v1/gate` | `gate` | `gate.evaluated` |
| Transition | `POST /v1/cards/{card_id}/transition?to_column=…&based_on_revision=…` (add `kill_reason=…` only for `killed`) | `transition --card-id ID --to-column COLUMN --based-on-revision REV` (add `--kill-reason TEXT` only for `killed`) | `card.transition`, then `board.snapshot` of the new revision |
| Export | `POST /v1/cards/{card_id}/export?target=…` | `export --card-id ID --target TARGET` | `export.emitted` |

CLI commands read stdin and write only the defined JSONL records to stdout, so consumers can filter by `type` and pass a returned snapshot to another invocation. Do not mix diagnostics with stdout. No operation may emit any success records before validation and boundary checks complete.

## Revision and gate failures

After validating input shape, check `based_on_revision` against the input Board revision before card lookup or mutation. A success MUST follow [the IR state machine](../SPEC.md#kanban-state-machine--revision-lock) as defined by `ALLOWED_TRANSITIONS` in [the reference protocol](../common/protocol.py), increment the revision exactly once, and use matching board IDs and revisions in both output records. Evaluate and export do not change revisions. A promotion to `ready` or `rendered`, and every export, must recompute the gate and fail closed if either flag is false; export also requires an eligible source column.

| Failure | HTTP status | CLI exit | Error code |
| --- | --- | --- | --- |
| Transition input revision differs from snapshot revision | 409 | 3 | `StaleRevisionError` |
| Promotion blocked by gate, or export outside its executable boundary | 422 | 4 | `NonExecutableBoundaryError` |
| Invalid syntax, shape, arguments, Board invariants, unknown transition card, or illegal transition | 400 | 2 | `InvalidRequestError` |

Errors MUST return no success records and MUST leave the input Board unchanged. The error document is an object with string `error` (the table's code) and `message`; stale revision errors also include integer `based_on_revision` and `board_revision`. HTTP sends it as `application/json`; CLI writes it as one LF-terminated JSON object to stderr, with empty stdout. A stale caller must refresh its snapshot and reconsider the plan, not merely substitute a new revision number.
