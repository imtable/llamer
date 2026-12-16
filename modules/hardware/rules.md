## Module: hardware

- Every electrical value (voltage limits, sleep/RX/TX current, thermal resistance, pin functions, SPI/I2C timing) must come from the manufacturer's datasheet, saved in `sources/`.
- Calculate power budget (mW, Wh), battery life, link budget (dBm, receiver sensitivity, Fresnel clearance) and pin conflicts before recommending a part to buy.
- List failure modes: missing decoupling, brownout, 3.3 V / 5 V logic mismatch, overheating.
