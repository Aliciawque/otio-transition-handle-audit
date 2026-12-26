# OTIO Transition Handle Audit

A clip can fit its source range and still have too few spare frames for a
cross dissolve. This offline checker reports the declared spare tail of the
outgoing clip and the preroll of the incoming clip separately.

    python3 otio_transition_handle_audit.py examples/asymmetric.otio
    python3 -B -m unittest discover -s tests -v

The example deliberately fails: both clip trims fit, but the outgoing clip
needs 3 frames after its trim and has only 2. The incoming clip needs 2
frames before its trim and has 5. The CLI reports durations as exact rational
seconds, not rounded output frames. OTIO offsets can have different rates;
each number is interpreted at its own declared rate with no frame rounding.

The input is local UTF-8 OTIO JSON (or `-` for stdin). Python 3.10+,
standard library only. It reads only serialized Item and media-reference
ranges, never media or URLs. An absent available range is unknown, not a
success. If the clip has no explicit source range, the full available range
is treated as its trim, leaving no spare handles. If the trim itself is
outside the available range, the report marks that separately from a short
handle. Exit 0 is all known and adequate, 1 is short, unknown or out-of-range,
and 2 is invalid or unsupported input.

Scope: flat untrimmed tracks, direct Clip–Transition–Clip neighbors,
Clip.1 and Clip.2 with ExternalReference or MissingReference, no effects
or speed changes. Disabled transitions are ignored. Explicit source
range and available range use half-open endpoints. Nonadjacent or overlapping
effects are not validated. The report does not verify files, retime clips,
simulate an editor's still-frame substitution, validate all OTIO or claim a
successful rendered transition.

[OpenTimelineIO transition semantics](https://opentimelineio.readthedocs.io/en/latest/tutorials/otio-timeline-structure.html#transitions).
