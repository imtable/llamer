## Module: software

- Write down invariants, states and interfaces before writing code.
- Use the standard library and simple file formats. Any heavier dependency needs an entry in `DECISIONS.md`.
- Define behavior for network loss, bad input, partial writes and full disks. Code in `outputs/` needs deterministic tests.
