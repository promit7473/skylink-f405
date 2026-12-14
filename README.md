<h1 align="center">SkyLink F405</h1>
<h3 align="center">An 8-layer connected flight controller: fly, stream and stay online from one board</h3>

<p align="center">
  <img alt="KiCad" src="https://img.shields.io/badge/KiCad-9-314CB0?logo=kicad&logoColor=white">
  <img alt="Layers" src="https://img.shields.io/badge/PCB-8%20layers%20%C2%B7%20impedance%20controlled-2f6fb0">
  <img alt="ArduPilot" src="https://img.shields.io/badge/ArduPilot-STM32F405-1f6feb">
  <img alt="LTE" src="https://img.shields.io/badge/4G-LTE%20Cat--4-C45A0E">
  <img alt="Status" src="https://img.shields.io/badge/status-fabrication--ready-3a9a5b">
</p>

<p align="center"><img src="media/skylink_iso.jpg" width="760" alt="SkyLink F405 Rev C, 3D render of the assembled board"></p>

---

## Why this board

Running AI on a drone usually means a flight controller **plus** a companion computer, a video encoder and a modem, each with its own power, cables and failure modes. SkyLink puts all of it on one 75 × 75 mm board, so a laptop anywhere on the internet can run perception and send commands to the drone directly:

* **flies**: STM32F405 running ArduPilot, dual IMUs, barometer, magnetometer, GNSS;
* **sees and streams**: a Rockchip RV1106 (Linux, 1 TOPS NPU) encodes a USB camera to 1080p30 H.264 with a low-delay mode;
* **stays online**: Quectel EG25-G 4G LTE Cat-4 with a push-push nano-SIM, plus ESP32-C3 WiFi on the bench;
* **one cable for service**: a single USB-C reaches every chip on the board through a USB hub and two muxes.

It is the hardware side of [SkyLock](https://github.com/promit7473/skylock), where the drone's video crossed a radio and a laptop to reach a GPU server: SkyLink removes those hops.

```
 Laptop (AI, ground station) ══ internet / VPN ══╗
                                                 ║
 ┌──────────────────────────── SkyLink F405 ─────╫──────────────────────────────────┐
 │  EG25-G 4G LTE ── nano-SIM, 2× u.FL           ║                     ESP32-C3 WiFi │
 │      │ USB 2.0 HS                             ║                          │ UART   │
 │  USB2514B hub ◄── RV1106G3 Linux: MAVLink router, H.264/H.265 encoder, modem, VPN │
 │   │   │   └ USB camera port (5 V switched, current-limited)                       │
 │   │   └ STM32F405 (ArduPilot, MAVLink over USB) ── BMI088 + ICM-42688-P, MS5611,   │
 │   │                                               IST8310, MAX-M10S GNSS (u.FL)  │
 │   └ EG25-G                                                                       │
 │  USB-C (laptop) ── 2× USB 2.0 HS mux: flight mode (RV1106 hosts) / service mode    │
 └──────────────────────────────────────────────────────────────────────────────────┘
```

<table>
<tr>
<td width="50%"><img src="media/skylink_top.jpg" alt="Top side render"><p align="center"><sub>Top: STM32F405, RV1106, EG25-G under its shield, GNSS, USB hub, two microSD slots</sub></p></td>
<td width="50%"><img src="media/skylink_bottom.jpg" alt="Bottom side render"><p align="center"><sub>Bottom: nano-SIM, JST-GH connectors (Pixhawk pinouts), ESC, CAN, telemetry, RC</sub></p></td>
</tr>
</table>

## Board

| | |
|---|---|
| Size | 75 × 75 mm, 4 × M3 on a 68 × 68 mm pattern |
| Stack-up | 8 layers, JLC08161H-2116, FR-4 TG155: sig / GND / sig / GND / split power / sig / GND / sig |
| Power plane | split into +5 V, +3V3, +3V3_SOC and +3V8_LTE (the modem draws 1.8 A bursts) |
| Controlled impedance | 50 Ω single-ended RF to the u.FL connectors; ~90 Ω differential USB 2.0 high-speed pairs |
| Finest features | 0.09 mm track/space only at the RV1106 escape (0.35 mm-pitch QFN-128); epoxy-filled via-in-pad where needed |
| Assembly | both sides, JLCPCB; BOM and pick-and-place in [`fabrication/`](fabrication) |

## Design as code

The schematic is **generated, not drawn**. Every part, value, footprint and pin connection lives in [`hardware/tools/design.py`](hardware/tools/design.py), with the datasheet source of each sub-circuit noted inline. `gen_schematic.py` turns it into the ten KiCad sheets, and `make_symbols.py` writes the custom symbols with pinouts taken from the datasheets. Placement (`place.py`, `placement.json`), fan-out and differential-pair routing (`fanout.py`, `pairroute.py`) and a maze router for the last connections (`maze.py`) are scripted too.

This makes every change reviewable as a diff, and it is how the rules below are re-checked after every edit.

## Verification

KiCad checks rules; it does not check physics. Each risk got a test with a record, a script and a pass criterion ([`verification/`](verification)), using open-source tools:

| ID | Test | Tool | Result |
|---|---|---|---|
| TR-001 | ERC, DRC, schematic parity | kicad-cli | **pass** |
| TR-003 | 5 V buck: ripple and set point, 7–25 V input | ngspice | **pass** (ripple ≤ 6.6 mV in simulation); load-step response is a pending bench test |
| TR-004 | board + standoff modal analysis, first 6 modes | CalculiX (FreeCAD FEM) | **pass**, watch 4× blade-pass frequency |
| TR-005 | USB D+/D− impedance and skew | openEMS + analytic | **pass**, Z<sub>diff</sub> ≈ 90–100 Ω |
| TR-006 | 16 MHz crystal loop and load capacitance | ST AN2867 equations (Python) | **pass** after load caps changed to 12 pF |
| TR-007 | DC IR drop on VBAT, 5 V and 3V3 paths | padne | **pass**, worst drop 0.48 % |
| TR-008 | thermal: buck + LDOs at 3 A / 25 V in still air | 2-D finite-difference model (Python) | **pass** typical and in flight; worst-case bench is a known risk |
| TR-009 | EMC design review | kicad-happy `emc` | **pass** after adding 9 stitching capacitors and 2 decoupling caps |

TR-002 to TR-009 were run on the Rev B flight core, which Rev C carries over unchanged. On the final Rev C layout:

* **KiCad DRC: 0 violations, 0 unconnected pads, 0 footprint errors**, with schematic parity ([`fabrication/DRC_final.rpt`](fabrication/DRC_final.rpt));
* **USB 2.0 high-speed: worst pair skew 17.9 ps against a 25 ps limit** ([`fabrication/USB_skew.txt`](fabrication/USB_skew.txt)).

<p align="center"><img src="verification/evidence/thermal_typical.png" width="520" alt="TR-008 thermal simulation of the power section, typical load"><br>
<sub>TR-008: thermal simulation of the power section at typical load.</sub></p>

## Repository layout

```
skylink-f405/
├── hardware/          KiCad project: 10 schematic sheets, 8-layer PCB, custom symbols and footprints, design rules
│   └── tools/         design.py (the netlist) and the schematic, placement and routing scripts
├── fabrication/       Gerbers, BOM, pick-and-place, final DRC, USB skew report, ordering settings
├── verification/      test plan, one record per test, simulation scripts, evidence
├── docs/DESIGN_SPEC.md   requirements, part choices and their datasheet facts
└── media/             renders
```

Open `hardware/stm32_fc_revc.kicad_pro` in KiCad 9. Vendor STEP models are not redistributed here; the 3D view uses the simplified models in `hardware/3d/`.

## Status and next steps

**Fabrication-ready, not yet ordered.** Next: order the 8-layer board with two-sided assembly, bring it up rail by rail, flash ArduPilot and the RV1106 Linux image, then fly it with the SkyLock perception stack over LTE.

## Author

**Meraj Hossain Promit**, University of Dhaka · [promit7473.github.io](https://promit7473.github.io)
