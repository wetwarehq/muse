# Downstream export contracts (WET-197)

Muse emits a stateless, versioned storyboard handoff; it does not generate prompts, run renders, or dispatch crew work. The [ExportBundle schema](../schemas/muse.export.schema.json) defines the JSON shape. Consumers MUST reject unsupported versions or targets and MUST NOT treat a board, a passing gate result by itself, or a partial bundle as authorization to execute.

| `target` | Consumer | Meaning of each item |
| --- | --- | --- |
| `t2i` | WET-179 text-to-image prompt permutations | One visual beat; `label` is a prompt seed, not a final prompt. |
| `t2v` | WET-182 text-to-video execution harness | One ordered shot; `label` is a shot description, with optional incoming rigid camera motion. |
| `crew` | WET-128 agentic film crew | One ordered storyboard beat; `label` is a briefing input, not an assignment or execution command. |

## Envelope and eligibility

- `export_version` is the integer `1`; `target` selects the downstream contract above.
- `board_id`, `board_revision`, and `tier` identify the exact source Board snapshot; `source_card_id` and `source_card_column` identify its source Card.
- `gate_certificate` contains `h0_resolved: true` and `scale_in_range: true`. It attests to the gate computed from that same snapshot, not to a previous revision; it is not an authentication credential.
- `items` contains one item per entry of the source Card's `node_ids`, in that order. Each copies `node_id`, `label`, and `log_scale` from the referenced Node and includes `motor_8`.

The exporter MUST validate the Board, look up the Card on that snapshot, and recompute the gate. It MUST NOT emit any bundle if the Card is missing, is not `ready` or `rendered`, has no items, or either gate flag is false. A previous clearance or rendered artifact does not override a failed gate. JSON Schema validates the envelope but cannot establish provenance or recompute source invariants; those checks are the exporter's responsibility. Export neither changes the Board revision nor moves the Card to another column.

## Rigid motion and scale

Every Tier 0 item MUST have `motor_8: null`. Only Tier 1 `t2v` may carry an eight-number motor in the [IR basis order](../SPEC.md#cl301-even-subalgebra-basis-motor3d), satisfying the unit bulk norm and Study condition. An item's motor is the source `chrono` edge motor from the preceding item's node to that item's node, if present. The first item and items without such a motor use `null`; reject multiple matching non-null motors rather than guessing. Other targets MUST use `null`, even on Tier 1. Zoom/scale MUST stay in the item's `log_scale`, never inside the motor.

## Witnesses

- [Tier 0 T2I bundle](../examples/export-tier0-t2i.json), projected from the [flashback storyboard](../examples/tier0-storyboard.json).
- [Tier 1 T2V bundle](../examples/export-tier1-t2v.json), projected from the [camera chain](../examples/tier1-camera-chain.json).
