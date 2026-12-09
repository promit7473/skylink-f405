"""Placement for Rev C (75x75 mm, 8-layer):
Big parts placed by floorplan according to RevC_Design_Spec.md sec 5:
  - IMUs at the board centre (U20, U21, U3, U22, U23)
  - Flight MCU (U10 STM32F405) west-centre
  - Video SoC (U40 RV1106G3 + U41 W25N02KV NAND) east-centre
  - USB2514B hub (U42) + 2x FSUSB42 muxes (U44, U45) south of RV1106
  - 4G modem (U50 EG25-G) north-east with nano-SIM (J50) and LTE u.FLs (J51, J52) at the east edge
  - GNSS (U60 MAX-M10S + J60 u.FL) at the opposite (south-west) corner
  - Power stages (U1 +5V buck, U4 +3V8_LTE buck) on the north-west edge, RV1106 rails east of U40
  - ESP32-C3 (U32) antenna overhanging the west edge
  - Bottom side: edge JST-GH connectors, battery pads, and decouplers under fine-pitch ICs

Usage:
  PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3 place.py plan
  ~/mcp-servers/KiCAD-MCP-Server/.venv/bin/python place.py live
"""
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "..", "stm32_fc_revc.kicad_pcb")
OUT = os.path.join(HERE, "placement.json")

sys.path.insert(0, HERE)
from board_cfg import X0, Y0, X1, Y1, HOLES  # noqa: E402

EDGE = 0.25
HOLE_KEEP = 3.5                                   # M3 head + clearance (square keep-out half-size)
ANTENNA = (X0, 90.6, X0 + 6.1, 105.4)            # ESP32 antenna keep-out at y=98.0, both sides

MANUAL = {
    # ---- top side: main modules & ICs ----
    "U32": (68.75, 98.0, 90),     # ESP32-C3-MINI-1, antenna overhanging the west edge
    "U10": (87.5, 96.5, 0),       # STM32F405RGT6, west-centre
    "J10": (85.4, 106.8, 0),      # SWD header south of U10
    "U2":  (93.5, 88.2, 0),       # +3V3 LDO/buck on +3V3/+5V boundary north of U10
    "Y1":  (78.15, 95.6, 180),    # 16 MHz crystal next to U10 OSC_IN/OUT
    "C30": (78.8, 93.3, 0),
    "C31": (75.5, 97.3, 90),

    # ---- IMUs & environmental sensors at board centre ----
    "U20": (99.0, 99.5, 0),       # BMI088 right at board centre (100, 100)
    "U21": (104.5, 98.8, 0),      # ICM-42688-P right at board centre
    "U3":  (100.3, 105.5, 90),    # AP2112K-3.3 sensor LDO
    "U22": (96.3, 106.5, 0),      # MS5611 barometer
    "U23": (92.0, 106.5, 0),      # IST8310 magnetometer (sensor island, away from north bucks)

    # ---- East-centre: RV1106G3 + QSPI NAND + clocks + rails ----
    "U40": (113.5, 108.5, 180),   # RV1106G3 SoC (rot=180: NAND north, SDMMC south, LTE/XIN west)
    "U41": (114.5, 97.6, 0),      # W25N02KV QSPI NAND just north of U40 FSPI pins
    "Y40": (104.4, 104.2, 180),   # 24 MHz crystal right next to U40 pins 68/69 (west side at rot=180)
    "C101": (105.5, 101.4, 90),   # RV_XIN load cap north of Y40.1
    "C102": (103.3, 107.0, 270),  # RV_XOUT load cap south of Y40.3
    "Y41": (122.8, 107.0, 90),    # 32.768 kHz RTC crystal right next to U40 pins 20/21 (east side at rot=180)
    "SW40": (122.8, 101.5, 90),   # RV1106 BOOT (maskrom) pushbutton next to U40 pin 23

    # ---- RV1106 4x synchronous bucks + 1.8V LDO (east of U40) ----
    "U6":  (131.5, 97.5, 0),      # VDD_LOGIC (0.90 V)
    "L4":  (127.0, 97.5, 180),    # pad 1 (SW) east facing U6.3, pad 2 (VDD_LOGIC) west facing U40
    "U5":  (131.5, 102.5, 0),     # VDD_CPU (0.95 V)
    "L3":  (127.0, 102.5, 180),
    "U7":  (131.5, 107.5, 0),     # VDDQ_DDR (1.35 V)
    "L5":  (127.0, 107.5, 180),
    "U8":  (131.5, 112.5, 0),     # +3V3_SOC (3.32 V)
    "L6":  (127.0, 112.5, 180),
    "U9":  (131.5, 117.0, 0),     # +1V8_SOC LDO

    # ---- USB Hub + Muxes + Webcam switch (south of U40) ----
    "U42": (101.5, 117.0, 0),     # USB2514B 4-port hub
    "Y42": (101.0, 111.2, 0),     # 24 MHz hub crystal right north of U42 pins 32/33
    "C144": (97.8, 112.05, 180),  # HUB_XIN load cap west of Y42.1
    "C145": (104.2, 110.35, 0),   # HUB_XOUT load cap east of Y42.3
    "U44": (123.5, 117.5, 0),     # FSUSB42MUX A (RV1106 port)
    "U45": (111.5, 117.5, 0),     # FSUSB42MUX B (hub upstream)
    "U43": (93.5, 116.5, 0),      # TPS2051CDBV webcam 5V switch

    # ---- North-East: Quectel EG25-G 4G modem + LTE u.FLs + polymer bulk ----
    "U50": (113.0, 78.3, 0),      # EG25-G (32 x 29 mm) in NE quadrant
    "C160": (74.5, 85.0, 270),    # 100uF polymer capacitor on +3V8_LTE rail
    "J51": (134.5, 73.55, 0),     # u.FL LTE MAIN at East edge, pad 1 facing west to U50.49
    "R163": (130.8, 73.55, 0),    # 0R series match inline between U50.49 and J51.1
    "C172": (130.1, 75.5, 270),   # shunt match pad 1 facing north
    "C173": (131.8, 75.5, 270),   # shunt match pad 1 facing north
    "J52": (134.5, 92.8, 0),      # u.FL LTE DIV at East edge, pad 1 facing west to U50.35
    "R164": (130.8, 92.8, 0),     # 0R series match inline between U50.35 and J52.1
    "C174": (130.1, 94.75, 270),  # shunt match pad 1 facing north
    "C175": (131.8, 94.75, 270),  # shunt match pad 1 facing north
    "J30": (133.31, 124.5, 90),   # USB-C at East-South edge

    # ---- South-West: u-blox MAX-M10S GNSS + u.FL (opposite corner from LTE) ----
    "U60": (75.0, 113.8, 180),    # MAX-M10S GNSS module (rot=180: RF_IN west, USART6 east)
    "C191": (67.5, 110.5, 0),     # DC block inline with U60.11 (pad 2 east, pad 1 west)
    "R170": (67.9, 113.8, 180),   # 10R RF bias feed inline with U60.14 (pad 1 east, pad 2 west)
    "C190": (67.9, 115.0, 0),     # 100nF RF bias bypass (pad 1 west, pad 2 east)
    "L60": (67.9, 116.55, 270),   # 100nH RF bias inductor feeding GNSS_ANT
    "J60": (66.0, 120.2, 180),    # u.FL GNSS at West edge, pad 1 facing east to C191/L60

    # ---- South Edge: 2x microSD card slots (top side) ----
    "J31": (89.5, 128.58, 0),     # FC microSD (SPI3) at South edge
    "J40": (116.0, 128.58, 0),    # RV1106 video microSD (SDMMC1) at South edge

    # ---- North-West Edge: Dual LMR33630B buck stages (+5V and +3V8_LTE) ----
    # Stage 1: +5V 3A buck (U1, L1)
    "D1":  (73.5, 66.5, 180),     # SMBJ28CA input TVS
    "R3":  (73.5, 70.2, 0),       # VBAT sense top
    "R4":  (73.5, 71.8, 180),     # VBAT sense bot
    "C2":  (79.0, 66.5, 270),     # 10uF 50V C1210
    "C1":  (82.5, 66.5, 270),     # 10uF 50V C1210
    "C3":  (85.1, 66.5, 270),     # 220nF
    "U1":  (89.8, 66.5, 0),       # LMR33630B (+5V)
    "C4":  (94.5, 65.0, 90),      # BOOT cap
    "C5":  (94.5, 68.2, 270),     # VCC cap
    "R1":  (94.5, 71.4, 90),      # FB top
    "R2":  (92.7, 71.4, 270),     # FB bot
    "L1":  (88.0, 72.5, 180),     # 2.2uH SRP5030T (pad 1 SW east, pad 2 +5V west)
    "C6":  (82.5, 72.5, 270),     # 22uF 16V C1206
    "C7":  (79.2, 72.5, 270),     # 22uF 16V C1206

    # Stage 2: +3V8_LTE 2.5A buck (U4, L2)
    "C80": (82.5, 79.0, 270),     # 10uF 50V C1210
    "C81": (85.1, 79.0, 270),     # 220nF
    "U4":  (89.8, 79.0, 0),       # LMR33630B (+3V8_LTE)
    "C82": (94.5, 77.5, 90),      # LTE_BOOT cap
    "C83": (94.5, 80.7, 270),     # LTE_BUCK_VCC cap
    "R80": (94.5, 83.9, 90),      # LTE_FB top
    "R81": (92.7, 83.9, 270),     # LTE_FB bot
    "L2":  (88.0, 85.0, 180),     # 2.2uH SRP5030T (pad 1 SW east, pad 2 +3V8_LTE west)
    "C84": (82.5, 85.0, 270),     # 22uF 16V C1206
    "C85": (79.2, 85.0, 270),     # 22uF 16V C1206

    # ---- Bottom side: edge connectors, nano-SIM, & battery pads ----
    "J50": (None, 86.5, "E"),     # nano-SIM push-push at East edge (bottom side under U50)
    "J3":  (78.2, None, "N"),     # GPS1 at North-West edge (bottom)
    "J4":  (100.0, None, "N"),    # TELEM1 at North edge (bottom)
    "J1":  (77.0, None, "S"),     # ESC1 at South-West edge (bottom)
    "J2":  (101.5, None, "S"),    # ESC2 at South-Centre edge (bottom)
    "J9":  (126.0, None, "S"),    # CAM trigger at South-East edge (bottom)
    "J11": (None, 112.5, "E"),    # WEBCAM USB at East edge (bottom)
    "J6":  (None, 84.0, "W"),     # RC IN at West edge north of ESP32 antenna
    "J7":  (None, 110.3, "W"),    # CAN1 at West edge south of ESP32 antenna (north of J60 RF keepout)
    "J8":  (None, 101.5, "E"),    # I2C at East edge (bottom)
    "J20": (66.5, 72.0, 0),       # VBAT solder pad (bottom, NW)
    "J21": (66.5, 76.3, 0),       # GND solder pad (bottom, NW)
}

BOT_MANUAL = {"J50", "J3", "J4", "J1", "J2", "J9", "J11", "J6", "J7", "J8", "J20", "J21"}

ANCHORS = [
    # ---- STM32 (U10) decoupling & support ----
    ("C20", "U10", "19"), ("C21", "U10", "32"), ("C22", "U10", "48"), ("C23", "U10", "64"),
    ("C26", "U10", "31"), ("C27", "U10", "47"), ("C25", "U10", "1"), ("C28", "U10", "13"),
    ("C29", "U10", "13"), ("FB10", "U10", "13"), ("C24", "U10", "19"),
    ("C32", "U10", "7"), ("R10", "U10", "60"), ("TP10", "R10", "1"),
    ("C8", "U2", "6"), ("C9", "U2", "1"), ("C10", "U2", "1"),
    ("C11", "U3", "1"), ("C12", "U3", "5"), ("C13", "U3", "5"),
    ("R12", "U10", "2"), ("R13", "U10", "2"),
    ("R14", "U10", "58"), ("R15", "U10", "59"),
    ("C14", "U10", "10"), ("R16", "U10", "9"), ("C33", "U10", "9"), ("R17", "U10", "8"),
    ("C34", "U10", "8"), ("R18", "U10", "24"), ("R19", "U10", "24"), ("R20", "U10", "25"),
    ("U11", "U10", "17"), ("C35", "U11", "5"), ("JP10", "U11", "4"),
    ("R11", "U10", "3"), ("D10", "R11", "2"),
    ("R21", "U10", "41"), ("R22", "U10", "41"), ("Q10", "U10", "41"), ("D11", "Q10", "3"),
    ("TP11", "Q10", "3"), ("TP12", "Q10", "3"),
    ("R5", "U2", "1"), ("D3", "R5", "2"),

    # ---- Sensors + CAN ----
    ("C40", "U20", "3"), ("C41", "U20", "11"),
    ("C42", "U21", "8"), ("C43", "U21", "8"), ("C44", "U21", "5"),
    ("C45", "U22", "1"),
    ("C46", "U23", "10"), ("C47", "U23", "2"), ("C48", "U23", "13"),
    ("U31", "J7", "2"), ("C50", "U31", "3"), ("C56", "U31", "5"), ("R32", "U31", "7"), ("JP30", "U31", "6"),

    # ---- USB-C + ESP32 + FC microSD ----
    ("U30", "J30", "A6"), ("R30", "J30", "A5"), ("R31", "J30", "B5"), ("D2", "J30", "A4"),
    ("C69", "J30", "S1"), ("C70", "J30", "A4"),
    ("C53", "U32", "3"), ("C54", "U32", "3"), ("R38", "U32", "8"), ("C55", "U32", "8"),
    ("R39", "U32", "23"), ("R40", "U32", "22"), ("R41", "U32", "5"),
    ("TP30", "U32", "8"), ("TP31", "U32", "23"), ("TP32", "U32", "27"), ("TP33", "U32", "26"),
    ("C51", "J31", "4"), ("C52", "J31", "4"), ("R33", "J31", "2"), ("R34", "J31", "3"),
    ("R35", "J31", "7"), ("R36", "J31", "8"), ("R37", "J31", "1"),

    # ---- RV1106 rails (U5..U9) ----
    ("C86", "U6", "4"), ("C87", "L4", "2"), ("R84", "U6", "5"), ("R85", "U6", "5"),
    ("C88", "U5", "4"), ("C89", "L3", "2"), ("R82", "U5", "5"), ("R83", "U5", "5"), ("R90", "U5", "1"), ("C94", "U5", "1"),
    ("C90", "U7", "4"), ("C91", "L5", "2"), ("R86", "U7", "5"), ("R87", "U7", "5"), ("R91", "U7", "1"), ("C95", "U7", "1"),
    ("C92", "U8", "4"), ("C93", "L6", "2"), ("R88", "U8", "5"), ("R89", "U8", "5"), ("R92", "U8", "1"), ("C96", "U8", "1"),
    ("C97", "U9", "6"), ("C98", "U9", "1"),

    # ---- RV1106 SoC (U40) decoupling (placed on bottom directly under U40 pins) & support ----
    ("C110", "U40", "10"), ("C111", "U40", "51"), ("C112", "U40", "54"), ("C113", "U40", "55"),
    ("C114", "U40", "67"), ("C115", "U40", "71"), ("C116", "U40", "82"), ("C117", "U40", "103"),
    ("C118", "U40", "116"), ("C119", "U40", "51"),
    ("C120", "U40", "115"), ("C121", "U40", "115"),
    ("C122", "U40", "49"), ("C123", "U40", "50"), ("C124", "U40", "56"), ("C125", "U40", "50"),
    ("C126", "U40", "1"), ("C127", "U40", "24"), ("C128", "U40", "31"), ("C129", "U40", "53"),
    ("C130", "U40", "70"), ("C131", "U40", "96"),
    ("C132", "U40", "13"), ("C133", "U40", "19"), ("C134", "U40", "28"), ("C135", "U40", "43"),
    ("C136", "U40", "61"), ("C137", "U40", "81"), ("C138", "U40", "88"), ("C139", "U40", "101"),
    ("C140", "U40", "108"),
    ("R100", "U41", "1"), ("C100", "U41", "8"),
    ("C103", "Y41", "1"), ("C104", "Y41", "2"),
    ("R101", "U40", "52"), ("C105", "U40", "30"),
    ("R102", "U40", "66"), ("C106", "U40", "66"), ("TP40", "U40", "66"),
    ("R103", "SW40", "1"),
    ("R104", "U40", "25"), ("R105", "U40", "25"),
    ("TP41", "U40", "79"), ("TP42", "U40", "80"),
    ("R106", "U40", "78"), ("D40", "R106", "2"),
    ("C107", "J40", "4"), ("C108", "J40", "4"),
    ("R107", "J40", "3"), ("R108", "J40", "7"), ("R109", "J40", "8"),
    ("R110", "J40", "1"), ("R111", "J40", "2"), ("R112", "J40", "9"),

    # ---- USB2514B Hub (U42) + Muxes (U44, U45) + Webcam switch (U43) ----
    ("C141", "U42", "14"), ("C142", "U42", "34"), ("R124", "U42", "35"),
    ("C146", "U42", "5"), ("C147", "U42", "10"), ("C148", "U42", "15"),
    ("C149", "U42", "23"), ("C150", "U42", "29"), ("C151", "U42", "36"), ("C152", "U42", "5"),
    ("R120", "U42", "22"), ("R121", "U42", "24"), ("R122", "U42", "25"), ("R123", "U42", "28"),
    ("R125", "U42", "26"), ("C143", "U42", "26"),
    ("R126", "U42", "27"), ("R127", "U42", "27"),
    ("R128", "U42", "13"), ("R129", "U42", "17"), ("R130", "U42", "19"), ("R131", "U42", "21"),
    ("C153", "U43", "5"), ("C154", "U43", "1"), ("C155", "U43", "1"),
    ("C156", "U44", "1"), ("C157", "U45", "1"),
    ("R132", "U44", "2"), ("JP41", "U44", "2"),
    ("R133", "U45", "2"), ("R134", "U45", "2"), ("Q41", "U45", "2"),

    # ---- EG25-G Modem (U50) + SIM (J50) + Antennas (J51, J52) ----
    ("D50", "U50", "59"),
    ("C161", "U50", "59"), ("C162", "U50", "60"), ("C163", "U50", "60"),
    ("C164", "U50", "57"), ("C165", "U50", "58"), ("C166", "U50", "58"),
    ("C167", "U50", "7"),
    ("Q50", "U50", "21"), ("R150", "Q50", "1"), ("R151", "Q50", "1"),
    ("Q51", "U50", "20"), ("R152", "Q51", "1"), ("R153", "Q51", "1"),
    ("R154", "U50", "61"), ("Q52", "U50", "61"), ("R155", "Q52", "1"), ("R156", "Q52", "3"),
    ("Q53", "U50", "6"), ("R157", "Q53", "1"), ("D51", "Q53", "3"), ("R158", "D51", "2"),
    ("U51", "J50", "1"), ("C168", "J50", "1"),
    ("C169", "J50", "7"), ("C170", "J50", "3"), ("C171", "J50", "2"),
    ("R159", "U51", "1"), ("R160", "U51", "6"), ("R161", "U51", "4"), ("R162", "U51", "1"),
    ("TP50", "U50", "12"), ("TP51", "U50", "11"), ("TP52", "U50", "115"),

    # ---- MAX-M10S GNSS (U60) + Bias Tee (J60) ----
    ("C192", "U60", "6"), ("C193", "U60", "7"),
    ("TP60", "U60", "9"), ("TP61", "U60", "18"), ("TP62", "U60", "4"),
]

# Decoupling caps & bottom-side support parts that flip onto the bottom directly underneath their parent IC pads
BOT_UNDER_IC = (
    {"C20", "C21", "C22", "C23", "C25", "C26", "C27", "C28", "C29", "R21", "R22", "Q10", "D11", "TP11", "TP12"}
    | {f"C{i}" for i in range(110, 141)}
    | {f"C{i}" for i in range(146, 153)}
    | {f"C{i}" for i in range(161, 168)}
    | {"D50", "Q50", "R150", "R151", "Q51", "R152", "R153", "R154", "Q52", "R155", "R156", "Q53", "R157", "D51", "R158", "TP50", "TP51", "TP52"}
    | {"U51", "C168", "R159", "R160", "R161", "R162", "C169", "C170", "C171"}
    | {"C156", "C157", "R132", "JP41", "R133", "R134", "Q41"}
    | {"C40", "C41", "C42", "C43", "C44", "C45", "C46", "C47", "C48", "U31", "C50", "C56", "R32", "JP30"}
)


def plan():
    import pcbnew
    mm, MM = pcbnew.ToMM, pcbnew.FromMM
    b = pcbnew.LoadBoard(BOARD)
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    for ref in BOT_MANUAL:
        if not fps[ref].IsFlipped():
            fps[ref].Flip(fps[ref].GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    occ = {"top": [], "bot": []}
    for hx, hy in HOLES:
        for s in occ:
            occ[s].append((hx - HOLE_KEEP, hy - HOLE_KEEP, hx + HOLE_KEEP, hy + HOLE_KEEP, "hole"))
    for s in occ:
        occ[s].append((*ANTENNA, "antenna"))

    ESCAPE = {"U10": 1.6, "U40": 1.5, "U42": 1.0, "U60": 0.8, "U32": 1.2, "J31": 0.8, "J40": 0.8}
    ESCAPE_EXEMPT = {"Y1", "C30", "C31", "Y40", "C101", "C102", "Y41", "C103", "C104", "Y42", "C144", "C145",
                     "R163", "C172", "C173", "R164", "C174", "C175", "C191", "R170", "C190", "L60", "TP41", "TP42"}
    escape_rects = []
    for ic, w in ESCAPE.items():
        f = fps[ic]
        x, y, rot = MANUAL[ic]
        f.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        f.SetOrientationDegrees(rot)
        pads = [p.GetBoundingBox() for p in f.Pads()]
        r = (min(mm(p.GetX()) for p in pads) - w, min(mm(p.GetY()) for p in pads) - w,
             max(mm(p.GetRight()) for p in pads) + w, max(mm(p.GetBottom()) for p in pads) + w)
        escape_rects.append((*r, "escape:" + ic))
    # Reserved lanes for hand-routed tracks so auto-placed passives never land on them:
    HARD_LANES = [
        ("top", (75.1, 64.5, 76.2, 78.2, "lane_vbat_top")),
        ("top", (77.0, 64.5, 88.5, 65.6, "lane_vbat_u1")),
        ("top", (75.1, 77.0, 88.5, 78.1, "lane_vbat_u4")),
        ("top", (92.0, 63.0, 96.4, 74.0, "lane_sw1")),
        ("top", (89.8, 73.1, 96.4, 74.0, "lane_sw1_b")),
        ("top", (79.0, 70.5, 86.2, 71.6, "lane_5v")),
        ("top", (92.0, 75.4, 96.4, 86.4, "lane_sw2")),
        ("top", (89.8, 85.5, 96.4, 86.4, "lane_sw2_b")),
        ("top", (74.5, 83.0, 86.2, 84.1, "lane_3v8")),
        ("top", (127.5, 97.5, 130.5, 114.0, "lane_rv_sw")),
        ("top", (76.8, 93.5, 81.9, 97.8, "lane_y1")),
        ("top", (103.0, 101.8, 107.6, 106.6, "lane_y40")),
        ("top", (98.0, 110.0, 104.0, 113.5, "lane_y42")),
        ("top", (127.5, 73.0, 134.0, 75.2, "lane_rf_main")),
        ("top", (123.0, 91.2, 134.0, 94.5, "lane_rf_div")),
        ("top", (65.5, 110.0, 70.5, 118.8, "lane_rf_gnss")),
        ("bot", (72.0, 68.0, 73.2, 136.5, "lane_vbat_bot")),
        ("bot", (66.0, 71.4, 73.2, 72.6, "lane_vbat_j20")),
        ("bot", (72.0, 68.0, 76.2, 69.1, "lane_vbat_via")),
        ("bot", (132.2, 70.8, 137.0, 76.3, "keepout_j51_bot")),
        ("bot", (132.2, 90.0, 137.0, 95.6, "keepout_j52_bot")),
        ("bot", (63.4, 117.4, 68.3, 123.0, "keepout_j60_bot")),
    ]

    def side(f):
        return "bot" if f.IsFlipped() else "top"

    def rect(f):
        f.BuildCourtyardCaches() if hasattr(f, "BuildCourtyardCaches") else None
        lay = pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd
        r = f.GetCourtyard(lay).BBox()
        if r.GetWidth() == 0:
            r = f.GetBoundingBox(False)
        return (mm(r.GetX()), mm(r.GetY()), mm(r.GetRight()), mm(r.GetBottom()))

    def through(f):
        return any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in f.Pads())

    exempt_now = [None]

    def overlaps(r, s, ignore=None):
        x0, y0, x1, y1 = r
        for o in occ[s]:
            if o[4] == ignore or (exempt_now[0] and str(o[4]).startswith("escape:")):
                continue
            if x0 < o[2] and x1 > o[0] and y0 < o[3] and y1 > o[1]:
                return o[4]
        if x0 < X0 + EDGE - 1e-6 or y0 < Y0 + EDGE - 1e-6 or x1 > X1 - EDGE + 1e-6 or y1 > Y1 - EDGE + 1e-6:
            return "board edge"
        return None

    def put(ref, x, y, rot):
        f = fps[ref]
        f.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        f.SetOrientationDegrees(rot)
        return rect(f)

    def commit(ref):
        f = fps[ref]
        r = rect(f)
        occ[side(f)].append((*r, ref))
        opp = "bot" if side(f) == "top" else "top"
        for p in f.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                pb = p.GetBoundingBox()
                occ[opp].append((mm(pb.GetX()) - 0.35, mm(pb.GetY()) - 0.35,
                                 mm(pb.GetRight()) + 0.35, mm(pb.GetBottom()) + 0.35, ref))

    def edge_fit(ref, x, y, edge):
        f = fps[ref]
        best = None
        for rot in (0, 90, 180, 270):
            put(ref, 100.0, 100.0, rot)
            sig = [p for p in f.Pads() if p.GetNumber() not in ("MP", "SH", "S1", "")]
            cx = sum(mm(p.GetPosition().x) for p in sig) / len(sig) - 100.0
            cy = sum(mm(p.GetPosition().y) for p in sig) / len(sig) - 100.0
            r = rect(f)
            score = {"N": cy, "S": -cy, "W": cx, "E": -cx}[edge]
            if best is None or score < best[0]:
                best = (score, rot, r)
        _, rot, r = best
        dx0, dy0, dx1, dy1 = r[0] - 100.0, r[1] - 100.0, r[2] - 100.0, r[3] - 100.0
        if edge == "N":
            y = Y0 - dy0
        elif edge == "S":
            y = Y1 - dy1
        elif edge == "W":
            x = X0 - dx0
        else:
            x = X1 - dx1
        return round(x, 3), round(y, 3), rot

    result, problems = {}, []
    flush = {"U32", "J30", "J31", "J40", "J50", "J51", "J52", "J60",
             "J1", "J2", "J3", "J4", "J6", "J7", "J8", "J9", "J11"}
    for ref, (x, y, rot) in MANUAL.items():
        if isinstance(rot, str):
            x, y, rot = edge_fit(ref, x, y, rot)
        r = put(ref, x, y, rot)
        s = side(fps[ref])
        hit = overlaps(r, s)
        if hit and not (hit == "board edge" and ref in flush) and not (ref == "U32" and hit == "antenna"):
            problems.append(f"{ref} at ({x},{y},{rot}) hits {hit} rect={tuple(round(v, 2) for v in r)}")
        commit(ref)
        result[ref] = (x, y, rot, side(fps[ref]))

    occ["top"].extend(escape_rects)
    for s_lane, lane in HARD_LANES:
        occ[s_lane].append(lane)
    for ref, aref, apad in ANCHORS:
        f = fps[ref]
        maxd = 12.0 if ref in BOT_UNDER_IC else 25.0
        exempt_now[0] = ref in ESCAPE_EXEMPT
        if ref in BOT_UNDER_IC and not f.IsFlipped():
            f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        a = fps[aref]
        pad = next((p for p in a.Pads() if p.GetNumber() == apad), list(a.Pads())[0])
        ax, ay = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
        s = side(f)
        best = None
        rots = (0, 90) if len(list(f.Pads())) <= 2 else (0, 90, 180, 270)
        for ring in range(0, int(maxd / 0.25) + 1):
            d = ring * 0.25
            n = max(1, int(2 * math.pi * d / 0.25))
            for k in range(n):
                ang = 2 * math.pi * k / n
                x, y = round((ax + d * math.cos(ang)) / 0.05) * 0.05, round((ay + d * math.sin(ang)) / 0.05) * 0.05
                for rot in rots:
                    r = put(ref, x, y, rot)
                    if not overlaps(r, s):
                        best = (x, y, rot)
                        break
                if best:
                    break
            if best:
                break
        if not best and not f.IsFlipped():
            f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            s = side(f)
            for ring in range(0, int(25.0 / 0.25) + 1):
                d = ring * 0.25
                n = max(1, int(2 * math.pi * d / 0.25))
                for kk in range(n):
                    ang = 2 * math.pi * kk / n
                    x, y = round((ax + d * math.cos(ang)) / 0.05) * 0.05, round((ay + d * math.sin(ang)) / 0.05) * 0.05
                    for rot in rots:
                        if not overlaps(put(ref, x, y, rot), s):
                            best = (x, y, rot)
                            break
                    if best:
                        break
                if best:
                    break
            if not best:
                f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        if not best:
            problems.append(f"{ref}: no free spot within {maxd} mm of {aref}.{apad}")
            continue
        put(ref, *best)
        commit(ref)
        result[ref] = (*best, side(f))
        dist = math.hypot(best[0] - ax, best[1] - ay)
        if dist > 10.0:
            problems.append(f"{ref}: placed {dist:.1f} mm from {aref}.{apad}")

    missing = [r for r in fps if r not in result and not r.startswith("H")]
    if missing:
        problems.append(f"unplaced: {missing}")
    json.dump(result, open(OUT, "w"), indent=1)
    b.Save(os.path.join(HERE, "placement_preview.kicad_pcb"))
    print(f"placed {len(result)} parts; {len(problems)} notes")
    for p in problems:
        print("  -", p)


if __name__ == "__main__":
    plan()
