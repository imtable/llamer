## Hardware & Physical Systems Overlay

- **Datasheet Supremacy:** Every electrical rating (voltage limits, quiescent/TX/RX currents, thermal resistance, pin functions, SPI/I2C timings) must trace back to an official manufacturer datasheet saved in `sources/`.
- **Physics & Budget Verification:** Validate power budgets (mW/Wh), battery runtime, link budgets (dBm, Fresnel clearance, receiver sensitivity), and pin multiplexing conflicts mathematically before recommending hardware purchases.
- **Explicit Failure Modes:** Identify decoupling requirements, brownout risks, logic-level mismatches (3.3V vs 5V), and thermal bottlenecks.
