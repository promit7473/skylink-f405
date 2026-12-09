# TR-009: EMC pre-compliance design review (risk analysis, not certification)

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Board | Rev B, after track beautify + physical stackup + plane layer types |
| Criterion | No high-severity finding left open without a justified disposition |
| Tool | kicad-happy (aklofas, MIT, commit 6a91aaa) `analyze_schematic.py`, `analyze_pcb.py --full`, `analyze_emc.py` |
| Raw outputs | `../evidence/TR-009_analysis/<run>/{schematic,pcb,emc}.json` |

## Board changes made because of this review
1. **Physical stackup added** (was missing): JLCPCB **JLC06161H-3313**, 1.558 mm —
   L1 35 µm / 3313 0.0994 mm (Dk 4.1) / L2 15.2 µm / core 0.55 (Dk 4.6) / L3 / 2116 0.1088 (Dk 4.16) / L4 / core 0.55 / L5 / 3313 0.0994 / L6 35 µm, ENIG.
   Without it the analyzer referenced top-layer traces to the bottom layer (55 false "plane gap" errors).
2. **In1 (GND) and In4 (split power) typed as `power` plane layers** (were `signal`).
DRC/parity re-run after both: 0 errors, 0 unconnected, 0 parity.

## Findings and disposition
| Rule | Count | Finding | Disposition |
|---|---|---|---|
| GP-001 | 14 err / 13 warn | Signals with partial reference-plane coverage | **Real for L6 (B.Cu):** its reference is the split L5 power plane; 21 crossings of the +3V3/+5V split on 17 nets, clustered at the island's south edge (M2-M5, ESC_TLM, RC_RX, CAM_SYNC), north edge (SAFETY_*, USART3_TX, I2C1_SDA) and east edge (USART6, I2C1_SDA). **Mitigation: 100 nF stitching capacitors +3V3↔+5V across the split at each cluster (Rev B ECO candidate); Rev C uses GND next to every signal layer.** Partly heuristic for L3/L4 (see stackup note) |
| SU-001 | 5 | "Adjacent signal layers" | Was a layer-type artefact; resolved by item 2. Stackup note: L3/L4 are 0.109 mm apart (broadside-coupled) — acceptable for the ≤ 20 MHz signals routed there; Rev C should use S-G-S-G-P-S or 8 layers |
| DP-001 / DP-003 | 1 + 1 | USB D+/D− skew 100 ps, layer changes | **Not applicable:** STM32F405 USB is Full-Speed (12 Mb/s, 4-20 ns edges); the 25 ps budget is for High-Speed (480 Mb/s). **Must be met in Rev C** (RV1106/modem/hub are High-Speed) |
| DC-001 | 1 | BMI088 nearest decoupling 5.2 mm | Real, minor: move/add 100 nF within 2 mm of U20 VDD/VDDIO in the ECO |
| DC-002 | 1 | USBLC6 (U30) has no local capacitor | Real, minor: add 100 nF on its VBUS pin in the ECO |
| DC-003 | 1 | C4 3.3 mm to its via | Buck bootstrap cap; layout follows TI EVM, accepted |
| CK-001 / DP-004 | 5 / 4 | Clocks and USB on outer layers | Accepted: crystal must sit at the MCU; USB FS on microstrip over solid GND (L2) is standard |
| SW-001 / EE-* / IO-* / ES-* / TH-002 / RP-001 | 33 | Info/warnings (buck harmonics, connector filtering, stitching at layer changes) | Logged; TH-002 misidentifies U10 (MCU) as a switching regulator (analyzer error). Measure buck harmonics in TR-010 with near-field probe |

## ECO applied 2026-10-16 (re-run: `../evidence/TR-009_after_ECO/`)
| Change | Detail |
|---|---|
| 9 stitching capacitors C60-C68, 100 nF 0402, +3V3 island ↔ +5V ring | One per crossing cluster, placed by `RevB/tools/eco_stitch.py` (legal-site search: pads straddle the split, one via into each plane region, netclass clearances, keep-outs, courtyards). 8 on L6, 1 on L1. Two redundant sites dropped (VBAT DC feed; a COMP_5V/I2C site 0.5 mm from C62) |
| C69 100 nF on +3V3_SENS at U20 (BMI088) | Bottom side under the IMU edge, 1.6 mm from VDD (pin 3) and 2.4 mm from VDDIO (pin 11) (was 5.2 mm); GND via kept outside the footprint's MEMS keep-out |
| C70 100 nF on USB_VBUS at U30 (USBLC6) | Bottom side, 1.9 mm from the VBUS pin |
| Result | DRC 0 errors / 0 unconnected / 0 parity; ERC 0. Split crossings: **median 2.8 mm to the nearest stitching cap, 11/21 within 3 mm**, worst 10.7 mm (north cluster SAFETY_*/USART3_TX — no closer legal site; slow GPIO/UART edges). EMC re-run: **DC-001 and DC-002 closed**; GP-001 count unchanged because the tool's plane-coverage heuristic cannot see AC stitching and, for L3/L4 nets, measures against the nearest *signal* layer — recorded as tool limitation |

## Verdict
**PASS after ECO (residual low risk)** — split crossings now have local AC return paths; decoupling items closed. Residual: north cluster
8-11 mm from its cap. Confirm on hardware with a near-field probe scan (TR-010) and, for Rev C, use GND next to every signal layer.
