# STM32F405 Connected Flight Controller — Rev C Design Spec (draft for approval)

Goal: fly autonomous / AI experiments from a **laptop over the internet** with **no separate companion computer**.
One board flies (STM32F405 + ArduPilot), encodes a USB webcam to 1080p30 H.264 (Rockchip RV1106G3), and is online over
4G LTE (Quectel EG25-G + nano-SIM) and local WiFi (ESP32-C3). Rev B's verified flight core and its verification flow
(docs/verification) carry over. Decisions (2026-10-16): **single ~75 mm board · 4G LTE Cat-4 · 1080p30 H.264.**

```
 Laptop (AI, GCS) ══ internet / VPN (Tailscale/ZeroTier) ══╗          local WiFi (bench) ══╗
                                                           ║                                ║
 ┌─────────────────────────────── Rev C board ─────────────╫────────────────────────────────╫──┐
 │  EG25-G 4G Cat-4 ── nano-SIM, 2× u.FL (main, div)       ║                       ESP32-C3 ─╜  │
 │      │USB2-HS                                           ║                          │UART4    │
 │  USB2514B hub ◄── RV1106G3 (Linux: MAVLink router, H.264/H.265 encoder, modem, VPN, SRT/RTSP)│
 │   │   │   │  └ webcam port (5 V switched, current-limited)                        │          │
 │   │   │   └ STM32F405 USB (MAVLink SERIAL0, DFU) ─────────── flight core ─────────┘          │
 │   │   └ RV1106 device port (service mode only)          BMI088 + ICM-42688-P, MS5611, IST8310│
 │   └ EG25-G USB                                          MAX-M10S GNSS (u.FL) on USART6        │
 │  USB-C (laptop) ── 2× USB mux ── selects hub upstream: RV1106 (flight) / laptop (service)     │
 └──────────────────────────────────────────────────────────────────────────────────────────────┘
```

## 1. Key parts (verified against datasheets 2026-10-16)
| Function | Part | Facts that drive the design |
|---|---|---|
| Flight MCU | STM32F405RGT6 (as Rev B) | ArduPilot; pin map per Rev B with the UART changes below |
| Video / Linux SoC | **Rockchip RV1106G3** | QFN-128 **12.3 × 12.3 mm, 0.35 mm pitch**; **256 MB DDR3L inside the package** (no external DDR routing); H.264/H.265 encoder up to 8 MP@15 fps (1080p30 OK), up to 60 Mbit/s, ultra-low-delay mode; 1 TOPS NPU; **one USB 2.0 host/device port**; 10/100 Ethernet MAC + PHY; 24 MHz crystal; rails 0.9 V CPU (0.85-1.05 V, DVFS), 0.9 V logic + PMU, 1.35 V DDR, 1.8 V analog, 3.3 V USB/ETH/RTC (datasheet Rev 1.8) |
| Boot / rootfs | Winbond W25N02KV 256 MB SPI-NAND (as Luckfox Pico Max) | FSPI boot |
| 4G modem | **Quectel EG25-G** (LGA, 29 × 32 × 2.4 mm, 144 pads) | VBAT 3.3-4.3 V (3.8 V), up to **1.8 A bursts**; 100 µF low-ESR + 100 nF/33 pF/10 pF per VBAT pin, 4.5 V TVS; VBAT_RF trace ≥ 2 mm, VBAT_BB ≥ 1 mm; USB 2.0 HS; 1.8/3.0 V (U)SIM; ANT_MAIN / ANT_DIV / ANT_GNSS (Hardware Design V1.4) |
| SIM | **nano-SIM push-push holder** at the board edge, ESD array, ≤ 1 µF on USIM_VDD | user request: insert any 4G SIM like a microSD |
| GNSS | **u-blox MAX-M10S** + u.FL (active antenna) on USART6 + external GPS1/mast compass kept as GPS2 | ArduPilot GPS blending |
| USB hub | Microchip **USB2514B** (4-port, 24 MHz) | ports: webcam · EG25-G · STM32 · RV1106-device (service) |
| USB muxes | 2× TI TS3USB221A (USB 2.0 HS 2:1) | flight mode: RV1106 hosts the hub; service mode (laptop on USB-C): laptop hosts the hub and RV1106 appears on port 4 |
| WiFi | ESP32-C3-MINI-1 (as Rev B) | UART4 to STM32 (MAVLink), EN/IO9 + UART to RV1106 so Linux can re-flash it OTA |
| IMUs, baro, mag, SD, CAN | as Rev B | proven; IMUs at the board centre |

## 2. USB architecture (one USB-C reaches everything)
- **Flight mode** (no laptop): RV1106 = USB host → hub → webcam, EG25-G, STM32 (MAVLink over USB CDC = ArduPilot SERIAL0).
- **Service mode** (laptop VBUS detected on USB-C, or forced by jumper): mux 1 connects the hub upstream to USB-C; mux 2 moves the
  RV1106 port onto hub port 4 as a device → the laptop sees STM32 (DFU/MAVLink), modem, webcam and RV1106 (maskrom flashing, adb,
  USB-ethernet) through one cable. ESP32 is flashed by the RV1106 over UART (esptool), and still has its test pads.
- All USB nets 90 Ω differential, length-matched < 25 ps (High-Speed) — the Rev B TR-005/TR-009 lessons.

## 3. UART map changes vs Rev B
| UART | Rev B | Rev C |
|---|---|---|
| USB (SERIAL0) | laptop | **RV1106 via hub** (MAVLink, high bandwidth) and laptop in service mode |
| USART6 | COMPANION connector | **onboard MAX-M10S GNSS** (COMPANION connector removed: the RV1106 is the companion) |
| USART1 | GPS1 connector | GPS1 connector (mast GPS + compass) |
| UART4 / USART2 / USART3 / UART5-RX | ESP32 / RC / TELEM1 / ESC telemetry | unchanged |

## 4. Power tree (2-6S in)
| Rail | Source | Load | Notes |
|---|---|---|---|
| +5V 3 A | LMR33630 buck (Rev B design, verified TR-003) | FC, connectors, webcam (0.5-1 A), hub | power stage at the board edge, away from IMUs (TR-008) |
| +3V8 2.5 A | second LMR33630 set to 3.8 V | EG25-G only | 100 µF polymer + MLCC array, 4.5 V TVS, wide star-routed pours |
| +3V3 1 A | TLV75733 (Rev B) | STM32, ESP32, sensors, SD | |
| +3V3_SENS | AP2112K (Rev B) | IMUs only | |
| RV1106 0.9 V CPU / 0.9 V logic+PMU / 1.35 V DDR / 1.8 V / 3.3 V | 3 small synchronous bucks + 1.8 V LDO from +5V (values per RV1106 hardware guide / Luckfox reference) | RV1106G3 + NAND | CPU rail with AVS (PWM) per Rockchip guide |
Budget: average ≈ 3.5 W (modem ~0.8 W, RV1106 ~1 W, webcam ~0.7 W, FC + sensors ~0.5 W, ESP32 ~0.3 W, GNSS 0.1 W), peak ≈ 10 W.

## 5. Board
- **~75 × 75 mm, 8 layers** (JLC 8-layer standard): S / GND / S / GND / PWR / S / GND / S — every signal layer next to a solid GND
  (fixes the Rev B split-plane EMC finding by design), 50 Ω RF to the u.FL connectors, 90 Ω USB pairs.
- 4 × M3 at the corners (68 × 68 mm pattern) for the F450 top plate.
- Zones: IMUs at the board centre; flight MCU west-centre; RV1106 + NAND east-centre; EG25-G north-east with SIM and LTE u.FL at
  the edge; GNSS at the opposite (south-west) corner; power stages on the north edge; ESP32 antenna overhanging the west edge.
- Fine pitch: RV1106 0.35 mm QFN → 0.09/0.09 mm escape rules, via-in-pad (JLC POFV, free on ≥ 6 layers) for exposed pads.

## 6. Connectors
Kept from Rev B: ESC1/ESC2 (8 motors + telemetry), GPS1, TELEM1, RC IN, CAN1, I2C, CAM trigger, battery pads, USB-C, microSD (FC logs).
New: nano-SIM, 2 × u.FL LTE, 1 × u.FL GNSS, webcam USB (JST-GH 4-pin, Pixhawk-style, 5 V switched), RV1106 debug UART pads,
optional RV1106 microSD (onboard video recording). Removed: COMPANION.

## 7. Firmware / software
- STM32: ArduPilot custom hwdef (Rev B map + USART6 = GPS2/onboard, SERIAL0 over USB to RV1106).
- RV1106 (Luckfox SDK / Buildroot): mavlink-router (USB ↔ UDP), GStreamer + Rockchip MPP H.264 1080p30 from the UVC webcam →
  SRT/RTSP/WebRTC, ModemManager/QMI for the EG25-G, Tailscale/ZeroTier VPN, MAVLink2 signing; link-loss → ArduPilot GCS failsafe (RTL/land).
- ESP32-C3: DroneBridge (MAVLink WiFi bridge).

## 8. Verification plan additions (carry over TR-001…TR-014)
4G uplink throughput/latency vs. signal, end-to-end video latency (glass-to-glass), modem burst current vs. +3V8 droop (ngspice + scope),
RF desense of GNSS by LTE (C/N0 with modem idle vs. transmitting), RV1106 thermal at full encode, USB HS eye/skew (openEMS).

## 9. Risks
RV1106 0.35 mm QFN assembly (JLC capable, X-ray recommended); modem + GNSS coexistence (placement, shielding, filtering);
thermal density on 75 mm; regulatory: airborne LTE use restrictions vary by country/carrier.
