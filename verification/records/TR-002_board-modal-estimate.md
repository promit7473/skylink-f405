# TR-002: First bending mode of the board vs. motor/prop excitation (screening estimate)

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Board | Rev B, 55 × 55 × 1.6 mm 6-layer FR-4, 4 × M3 on a 48 mm square |
| Criterion | First mode f1 not within ±20 % of a dominant excitation (rotor, blade-pass, 2× blade-pass) |
| Method | Kirchhoff plate point-supported at the 4 holes, component mass smeared; λ² = 7.12 (Leissa 1969, NASA SP-160). Script `../sim/plate_modal_estimate.py` |
| Assumptions | E = 22 GPa, ν = 0.15, ρ = 1850 kg/m³, parts 4-12 g; F450 with 920-1000 KV motors, 2-blade props, 3S/4S |
| Raw output | `../evidence/TR-002_output.txt` |
| Result | f1 ≈ **520-660 Hz** (576 Hz nominal). Excitation: blade-pass 150-320 Hz; **2× blade-pass 300-634 Hz**, reaching f1 at 80 % throttle on 4S (634 Hz) and KV1000/3S (517 Hz) |
| Verdict | **RISK** — possible board resonance at high throttle |
| Mitigation | (1) Soft-mount the board (silicone grommets) so the mount mode sits well below the rotor frequency, or stiff-mount and confirm f1 with FEA; (2) ArduPilot throttle-based harmonic notch (INS_HNTCH_*) on the blade-pass family; (3) keep ESP32/SD mass near the holes |
| Update 2026-10-16 | **Superseded by TR-004 FEA: f1 = 1.25-1.32 kHz** (standoff contact restrains rotation; the point-support estimate was conservative). Remaining watch item: 4× blade-pass at high throttle on 4S |
| Follow-up | TR-004 CalculiX modal FEA with real component masses and standoff stiffness; TR-012 in-flight FFT to validate. Compare all three (estimate, FEA, flight) in the paper |
