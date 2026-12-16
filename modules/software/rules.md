## Software & Systems Engineering Overlay

- **Invariants First:** Define core system invariants, state transitions, and interface contracts before writing implementation code.
- **Minimal Dependencies:** Prefer standard libraries and simple, inspectable data formats over heavy frameworks unless justified in `DECISIONS.md`.
- **Failure & Edge-Case Rigor:** Explicitly specify behavior on network loss, malformed input, partial writes, and resource exhaustion. Every module in `outputs/` requires deterministic tests.
