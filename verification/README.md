# Verification & test plan — STM32F405 FC (Rev B, carried into Rev C)

Every test gets a **record** in `records/` (template in `templates/`), its **inputs/scripts** in `sim/` and raw
**outputs/logs** in `evidence/`. Nothing counts as done without a record. This is the evidence trail for the research write-up.

KiCad covers schematic/layout rules (ERC, DRC, parity). It does **not** simulate electromagnetics, power integrity,
heat or vibration — those use the open-source tools below, then are confirmed on the bench and in flight.

## Toolchain (all open source)
| Domain | Tool | Use here |
|---|---|---|
| Rules | KiCad 9 `kicad-cli` ERC/DRC + schematic parity | gate for every board change |
| Circuit / regulator stability, filters, PDN impedance | **ngspice** (KiCad's simulator) | buck/LDO transients, decoupling impedance, RC filters, divider accuracy |
| Signal integrity (USB pair, crystal, SPI) | **openEMS** (FDTD) + Antmicro **gerber2ems** / kicad-si-wrapper | S-parameters, impedance, delay/skew from the real Gerbers |
| DC power integrity (IR drop) | **padne** (KiCad DC PDN FEM) | voltage drop on VBAT/+5V/+3V3 paths and planes |
| Thermal | 2-D finite-difference model (Python, `sim/thermal_2d.py`); Elmer FEM as a later cross-check | buck + diode + LDO hot-spots, IMU temperature gradient |
| Vibration / resonance | **CalculiX** via FreeCAD FEM (modal analysis) | board + standoff mode shapes vs. motor/prop harmonics |
| EMC pre-compliance (design review) | **kicad-happy** `emc` skill (risk analysis, not certification) | return paths, edge radiation, switching loops, ESD |
| Measurement data | Python (numpy/scipy), ArduPilot logs (batch sampler FFT), **ArduPilot SITL** | analysis, plots, HIL/SITL flight logic |

## Test matrix
| ID | Test | Method / tool | Pass criterion | Status |
|---|---|---|---|---|
| TR-001 | Design rules: ERC, DRC, schematic parity | kicad-cli | 0 errors, 0 unconnected, 0 parity | **PASS 2026-10-16** |
| TR-002 | Board first bending mode vs. motor harmonics (screening) | analytical plate model (`sim/plate_modal_estimate.py`) | f1 not within ±20 % of a dominant excitation | **RISK → superseded by TR-004** |
| TR-003 | Buck 5 V: load step 0.2→2.5 A, input 7–25 V | ngspice (TI model) → bench scope | ΔV < 3 %, no oscillation, ripple < 30 mVpp | **PASS (sim: ripple ≤ 6.6 mV)**; load step = bench |
| TR-004 | Board + standoffs modal analysis (first 6 modes) | CalculiX (FreeCAD FEM) | confirms/refines TR-002; mode shapes at IMUs | **PASS (watch 4× blade-pass)** 2026-10-16 |
| TR-005 | USB D+/D− impedance and skew | openEMS + gerber2ems | 90 Ω ±15 %, skew < 25 ps | **PASS (FS)**: Zdiff ≈ 90-100 Ω (analytic + openEMS) |
| TR-006 | 16 MHz crystal loop & load capacitance | ST AN2867 equations → bench (frequency counter) | ±20 ppm, reliable start-up −20…+70 °C | **PASS after C30/C31 → 12 pF** 2026-10-16 |
| TR-007 | DC IR drop VBAT→buck, 5 V→ESC/servo rails, 3V3 to MCU | padne | < 2 % drop at max load | **PASS**: worst 0.48 % |
| TR-008 | Thermal: buck + LDOs at 3 A / 25 V in still air | 2-D finite difference → thermal camera | junctions < 100 °C; IMU area ΔT < 5 °C | **PASS typ./flight, RISK worst bench** 2026-10-16 |
| TR-009 | EMC design review | kicad-happy emc | no high-severity findings open | **PASS after ECO** (9 stitching + 2 decoupling caps) 2026-10-16 |
| TR-010 | Power-up / current / rails on bare board | bench supply, DMM | rails within ±3 %, idle < 250 mA @ 12 V | planned (boards) |
| TR-011 | IMU noise floor, both IMUs, bench and props-on | ArduPilot logs, FFT | gyro noise within datasheet, no IMU-unique peaks | planned (boards) |
| TR-012 | In-flight vibration spectrum vs. TR-002/004 | ArduPilot batch sampler FFT | peaks match predicted modes; harmonic notch effective | planned (flight) |
| TR-013 | ESP32 WiFi MAVLink range/latency (DroneBridge) | bench + field | link ≥ 100 m, RTT < 50 ms | planned |
| TR-014 | Failsafes (RC loss, telemetry loss, low battery) | ArduPilot SITL → bench → flight | correct action every time | planned |

## Where each test runs
- **On this PC (no hardware):** TR-001 to TR-009, TR-014 (SITL). Need: ngspice, openEMS + gerber2ems, padne, Elmer, FreeCAD/CalculiX, gmsh, ParaView.
- **Bench (boards from JLCPCB):** TR-010, TR-011, TR-006, TR-003/008 confirmation. Equipment: bench PSU with current limit,
  DMM, USB oscilloscope (≥ 50 MHz), thermocouple or thermal camera; optional tinySA / RTL-SDR + near-field loop for EMC sniffing.
- **Flight (F450):** TR-012, TR-013, TR-014. Logs are the evidence; keep every `.bin`.
- **Certified EMC** (FCC/CE) is only possible in an accredited lab; our EMC work is pre-compliance and is reported as such.

## Research novelty (what to claim, what to prove)
1. **Heterogeneous dual IMU on an isolated sensor rail** — Bosch BMI088 + TDK ICM-42688-P (different vendors, MEMS
   designs and failure modes) on a dedicated LDO. Prove with TR-011/012: noise and vibration rejection vs. a single-IMU baseline.
2. **Vibration-aware layout** — predicted board modes (TR-002/004) compared with in-flight spectra (TR-012); a closed loop
   from simulation to flight data is rarely published for open flight controllers.
3. **Rev C: one board, internet-connected, no companion computer** — FC + 4G modem + hardware H.264 encoder + GNSS, controlled
   from a laptop over the internet. Prove with end-to-end latency and link-loss failsafe measurements.
4. **Reproducible, AI-assisted open toolchain** — design-as-code schematic, scripted placement/routing/fab, and this
   automated evidence trail; anyone can regenerate the board and every result from the repository.
A literature review must confirm each claim is new before writing it as novel.
