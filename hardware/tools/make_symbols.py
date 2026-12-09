"""Writes FC_RevC.kicad_sym: custom symbols with pinouts taken from the datasheets.

RV1106G3      Rockchip RV1106 datasheet Rev 1.8, Table 2-1 (QFN-128 + E-PAD)
EG25-G        Quectel EG25-G Hardware Design V1.4, pin assignment / Table 4 (LGA-144; pads 73-84 do not exist)

ICM-42688-P   TDK DS-000347 rev 1.2, Table 9 / Figure 4
ESP32-C3-MINI-1  Espressif ESP32-C3-MINI-1 datasheet v2.2, Table 3-1
"""
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "FC_RevC.kicad_sym")


def q(s):
    return '"' + s.replace('"', '\\"') + '"'


def pin(num, name, etype, x, y, ang, hidden=False):
    h = " hide" if hidden else ""
    return (f'\t\t\t(pin {etype} line{h} (at {x:g} {y:g} {ang}) (length 2.54)\n'
            f'\t\t\t\t(name {q(name)} (effects (font (size 1.27 1.27))))\n'
            f'\t\t\t\t(number {q(num)} (effects (font (size 1.27 1.27))))\n\t\t\t)')


def symbol(name, ref, value, fp, ds, desc, w, h, left, right, top=(), bottom=(), extra_props=()):
    """left/right/top/bottom: lists of (num, name, etype) or None for a gap. Body is w x h (mm), centred."""
    pins = []
    hw, hh = w / 2, h / 2
    for i, p in enumerate(left):
        if p:
            pins.append(pin(p[0], p[1], p[2], -hw - 2.54, hh - 2.54 * (i + 1), 0, len(p) > 3))
    for i, p in enumerate(right):
        if p:
            pins.append(pin(p[0], p[1], p[2], hw + 2.54, hh - 2.54 * (i + 1), 180, len(p) > 3))
    for i, p in enumerate(top):
        if p:
            pins.append(pin(p[0], p[1], p[2], -hw + 2.54 * (i + 1), hh + 2.54, 270, len(p) > 3))
    for i, p in enumerate(bottom):
        if p:
            pins.append(pin(p[0], p[1], p[2], -hw + 2.54 * (i + 1), -hh - 2.54, 90, len(p) > 3))
    props = [("Reference", ref, hh + 1.27, False), ("Value", value, -hh - 1.27, False),
             ("Footprint", fp, -hh - 3.81, True), ("Datasheet", ds, -hh - 6.35, True),
             ("Description", desc, -hh - 8.89, True)] + list(extra_props)
    ptxt = "\n".join(
        f'\t\t(property {q(k)} {q(v)} (at 0 {y:g} 0) (effects (font (size 1.27 1.27)){" (hide yes)" if hid else ""}))'
        for k, v, y, hid in props)
    return (f'\t(symbol {q(name)}\n\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)\n{ptxt}\n'
            f'\t\t(symbol {q(name + "_0_1")}\n\t\t\t(rectangle (start {-hw:g} {hh:g}) (end {hw:g} {-hh:g}) '
            f'(stroke (width 0.254) (type default)) (fill (type background)))\n\t\t)\n'
            f'\t\t(symbol {q(name + "_1_1")}\n' + "\n".join(pins) + '\n\t\t)\n\t\t(embedded_fonts no)\n\t)')


icm = symbol(
    "ICM-42688-P", "U", "ICM-42688-P",
    "Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y",
    "https://invensense.tdk.com/download-pdf/icm-42688-p-datasheet/",
    "TDK 6-axis IMU, SPI/I2C/I3C, LGA-14 2.5x3mm",
    20.32, 20.32,
    left=[("12", "AP_CS", "input"), ("13", "AP_SCLK", "input"), ("14", "AP_SDI", "bidirectional"),
          ("1", "AP_SDO", "output"), None, ("4", "INT1", "output"), ("9", "INT2/FSYNC", "input")],
    right=[("2", "RESV", "no_connect"), ("3", "RESV", "no_connect"), ("10", "RESV", "no_connect"),
           ("11", "RESV", "no_connect"), None, ("7", "RESV_GND", "passive")],
    top=[None, None, ("8", "VDD", "power_in"), None, ("5", "VDDIO", "power_in")],
    bottom=[None, None, None, ("6", "GND", "power_in")],
)

gnd_pins = ["1", "2", "11", "14"] + [str(n) for n in range(36, 54)]
nc_pins = ["4", "7", "9", "10", "15", "17", "24", "25", "28", "29", "32", "33", "34", "35"]
esp_left = [("8", "EN", "input"), None, ("31", "TXD0/IO21", "bidirectional"), ("30", "RXD0/IO20", "bidirectional"),
            None, ("27", "IO19/USB_D+", "bidirectional"), ("26", "IO18/USB_D-", "bidirectional"), None,
            ("23", "IO9/BOOT", "bidirectional"), ("22", "IO8", "bidirectional"), ("5", "IO2", "bidirectional")]
esp_right = [("12", "IO0", "bidirectional"), ("13", "IO1", "bidirectional"), ("6", "IO3", "bidirectional"),
             ("18", "IO4", "bidirectional"), ("19", "IO5", "bidirectional"), ("20", "IO6", "bidirectional"),
             ("21", "IO7", "bidirectional"), ("16", "IO10", "bidirectional")]
esp = symbol(
    "ESP32-C3-MINI-1", "U", "ESP32-C3-MINI-1",
    "FC_RevC:ESP32-C3-MINI-1",
    "https://www.espressif.com/sites/default/files/documentation/esp32-c3-mini-1_datasheet_en.pdf",
    "Espressif ESP32-C3 WiFi/BLE module, 4MB flash, PCB antenna",
    20.32, 30.48,
    left=esp_left, right=esp_right,
    top=[None, None, None, ("3", "3V3", "power_in")],
    bottom=[None, None, None, ("1", "GND", "power_in")],
)
# stack the other GND pads and the NC pads (hidden, same location as visible GND / off-body)
extra = []
for n in gnd_pins[1:]:
    extra.append(pin(n, "GND", "passive", -10.16 + 2.54 * 4, -15.24 - 2.54, 90, hidden=True))
for i, n in enumerate(nc_pins):
    extra.append(pin(n, "NC", "no_connect", 10.16 - 2.54, -15.24 + 2.54 * (i + 1), 180, hidden=True))
esp = esp.replace('\n\t\t)\n\t\t(embedded_fonts no)', "\n" + "\n".join(extra) + '\n\t\t)\n\t\t(embedded_fonts no)')

# BMI088: stock KiCad symbol, but SDO1/SDO2 are tri-state (high-Z while their CSB is high,
# Bosch DS001 sec 6.1), so tying both to MISO is correct; mark them tri_state for ERC.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kisexp as k  # noqa: E402
bmi = k.flatten("Sensor_Motion", "BMI088")
for sub in k.find(bmi, "symbol"):
    for pn in k.find(sub, "pin"):
        if k.first(pn, "name")[1] in ("SDO1", "SDO2"):
            pn[1] = k.Sym("tri_state")
bmi_txt = "\t" + k.dump(bmi, 1)


# ------------------------------------------------------------------ RV1106G3 (QFN-128, 0.35 mm, E-PAD = VSS)
PW, IO, NC_ = "power_in", "bidirectional", "no_connect"
rv_pins = {
    1: ("MIPI_AVDD1V8", PW), 2: ("GPIO3_C4", IO), 3: ("GPIO3_C5", IO), 4: ("GPIO3_C6", IO), 5: ("GPIO3_C7/UART5_TX_M2", IO),
    6: ("GPIO3_D1", IO), 7: ("GPIO3_D0/UART5_RX_M2", IO), 8: ("GPIO3_D2", IO), 9: ("GPIO3_D3", IO), 10: ("DVDD_1", PW),
    11: ("SDMMC0_DET/GPIO3_A1", IO), 12: ("SDMMC0_D1/GPIO3_A2", IO), 13: ("GPIO4_VCC", PW), 14: ("SDMMC0_D0/GPIO3_A3", IO),
    15: ("SDMMC0_CLK/GPIO3_A4", IO), 16: ("SDMMC0_CMD/GPIO3_A5", IO), 17: ("SDMMC0_D3/GPIO3_A6", IO), 18: ("SDMMC0_D2/GPIO3_A7", IO),
    19: ("RTC_AVDD3V3", PW), 20: ("RTC_XOUT", "output"), 21: ("RTC_XIN", "input"), 22: ("SARADC_IN1", "input"),
    23: ("SARADC_IN0", "input"), 24: ("SARADC_USB_AVDD1V8", PW), 25: ("USB_VBUSDET", "input"), 26: ("USB_DM", IO),
    27: ("USB_DP", IO), 28: ("USB_AVDD3V3", PW), 29: ("CODEC_LINEOUT", "output"), 30: ("CODEC_VCM", "passive"),
    31: ("CODEC_AVDD1V8", PW), 32: ("CODEC_MICBIAS", "output"), 33: ("CODEC_MIC0N", "input"), 34: ("CODEC_MIC0P", "input"),
    35: ("CODEC_MIC1N", "input"), 36: ("CODEC_MIC1P", "input"), 37: ("CODEC_AVSS", PW), 38: ("GPIO4_A7", IO),
    39: ("FSPI_D3/GPIO4_A6", IO), 40: ("GPIO4_A5", IO), 41: ("FSPI_D0/GPIO4_A4", IO), 42: ("FSPI_D1/GPIO4_A3", IO),
    43: ("GPIO3_VCC", PW), 44: ("FSPI_D2/GPIO4_A2", IO), 45: ("GPIO4_A1", IO), 46: ("GPIO4_A0", IO),
    47: ("FSPI_CS0/GPIO4_B0", IO), 48: ("FSPI_CLK/GPIO4_B1", IO), 49: ("DDR_VDDQ_1", PW), 50: ("DDR_VDDQ_2", PW),
    51: ("DVDD_2", PW), 52: ("DRAM_ZQ", "passive"), 53: ("DDR_PLL_AVDD1V8", PW), 54: ("DVDD_3", PW), 55: ("DVDD_4", PW),
    56: ("DDR_VDDQ_3", PW), 57: ("TVSS", PW), 58: ("UART0_RX_M0/GPIO0_A0", IO), 59: ("UART0_TX_M0/GPIO0_A1", IO),
    60: ("GPIO0_A2", IO), 61: ("PMU_VCC3V3", PW), 62: ("PMIC_PWR_CTRL_M1/GPIO0_A3", IO), 63: ("GPIO0_A4", IO),
    64: ("I2C1_SCL_M0/GPIO0_A5", IO), 65: ("I2C1_SDA_M0/GPIO0_A6", IO), 66: ("nPOR", "input"), 67: ("PMU_DVDD0V9", PW),
    68: ("OSC_XIN", "input"), 69: ("OSC_XOUT", "output"), 70: ("OSC_AVDD1V8/PLL_AVDD1V8", PW), 71: ("OSC_PLL_DVDD", PW),
    72: ("UART3_TX_M0/GPIO1_A0", IO), 73: ("UART3_RX_M0/GPIO1_A1", IO), 74: ("CPU_AVS/GPIO1_A2", IO),
    75: ("UART1_TX_M0/GPIO1_A3", IO), 76: ("UART1_RX_M0/GPIO1_A4", IO), 77: ("UART4_RX_M0/GPIO1_B0", IO),
    78: ("UART4_TX_M0/GPIO1_B1", IO), 79: ("UART2_TX_M1/GPIO1_B2", IO), 80: ("UART2_RX_M1/GPIO1_B3", IO),
    81: ("GPIO1_VCC3V3", PW), 82: ("DVDD_5", PW), 83: ("GPIO1_C6", IO), 84: ("GPIO1_C7", IO), 85: ("GPIO1_D3", IO),
    86: ("GPIO1_D2", IO), 87: ("GPIO1_D1", IO), 88: ("GPIO6_VCC", PW), 89: ("GPIO1_D0", IO), 90: ("GPIO1_C5", IO),
    91: ("GPIO1_C4", IO), 92: ("GPIO1_C3", IO), 93: ("GPIO1_C2", IO), 94: ("GPIO1_C1", IO), 95: ("GPIO1_C0", IO),
    96: ("OTP/ETH/TSADC_AVDD1V8", PW), 97: ("ETH_PHY_RXN", "input"), 98: ("ETH_PHY_RXP", "input"),
    99: ("ETH_PHY_TXN", "output"), 100: ("ETH_PHY_TXP", "output"), 101: ("ETH_AVDD3V3", PW), 102: ("ETH_EXTR", "passive"),
    103: ("DVDD_6", PW), 104: ("UART0_TX_M1/GPIO2_B1", IO), 105: ("UART0_RX_M1/GPIO2_B0", IO), 106: ("GPIO2_A7", IO),
    107: ("GPIO2_A6", IO), 108: ("GPIO5_VCC", PW), 109: ("SDMMC1_D1/GPIO2_A0", IO), 110: ("SDMMC1_D0/GPIO2_A1", IO),
    111: ("SDMMC1_CLK/GPIO2_A2", IO), 112: ("SDMMC1_CMD/GPIO2_A3", IO), 113: ("SDMMC1_D3/GPIO2_A4", IO),
    114: ("SDMMC1_D2/GPIO2_A5", IO), 115: ("CPU_DVDD", PW), 116: ("DVDD_7", PW),
    117: ("MIPI_D3N/GPIO3_B0", IO), 118: ("MIPI_D3P/GPIO3_B1", IO), 119: ("MIPI_CK1N/GPIO3_B2", IO),
    120: ("MIPI_CK1P/GPIO3_B3", IO), 121: ("MIPI_D2N/GPIO3_B4", IO), 122: ("MIPI_D2P/GPIO3_B5", IO),
    123: ("MIPI_D1N/GPIO3_B6", IO), 124: ("MIPI_D1P/GPIO3_B7", IO), 125: ("MIPI_CK0N/GPIO3_C0", IO),
    126: ("MIPI_CK0P/GPIO3_C1", IO), 127: ("MIPI_D0N/GPIO3_C2", IO), 128: ("MIPI_D0P/GPIO3_C3", IO), 129: ("VSS(E-PAD)", PW),
}
rv_pw = [n for n, (_, t) in sorted(rv_pins.items()) if t == PW]
rv_io = [n for n, (_, t) in sorted(rv_pins.items()) if t != PW]
half = (len(rv_io) + 1) // 2
rv = symbol("RV1106G3", "U", "RV1106G3", "FC_RevC:Rockchip_QFN-128_12.3x12.3mm_P0.35mm_EP",
            "https://www.rock-chips.com", "Rockchip RV1106G3 vision SoC, Cortex-A7, 1 TOPS NPU, H.264/H.265, 256MB DDR3L in package",
            40.64, 2.54 * (max(len(rv_pw), half) + 2),
            left=[(str(n),) + rv_pins[n] for n in rv_pw],
            right=[(str(n),) + rv_pins[n] for n in rv_io[:half]],
            top=[], bottom=[])
extra = []
y0 = 2.54 * (max(len(rv_pw), half) + 2) / 2
for i, n in enumerate(rv_io[half:]):
    nm, t = rv_pins[n]
    extra.append(pin(str(n), nm, t, -20.32 - 2.54 - 30.48, y0 - 2.54 * (i + 1), 0))
rv = rv.replace('\n\t\t)\n\t\t(embedded_fonts no)', "\n" + "\n".join(extra) + '\n\t\t)\n\t\t(embedded_fonts no)')

# ------------------------------------------------------------------ EG25-G (LGA-144; pads 73-84 not present)
eg_named = {1: "WAKEUP_IN", 2: "AP_READY", 4: "W_DISABLE#", 5: "NET_MODE", 6: "NET_STATUS", 7: "VDD_EXT", 10: "USIM_GND",
            11: "DBG_RXD", 12: "DBG_TXD", 13: "USIM_PRESENCE", 14: "USIM_VDD", 15: "USIM_DATA", 16: "USIM_CLK", 17: "USIM_RST",
            20: "RESET_N", 21: "PWRKEY", 35: "ANT_DIV", 47: "ANT_GNSS", 49: "ANT_MAIN", 57: "VBAT_RF", 58: "VBAT_RF",
            59: "VBAT_BB", 60: "VBAT_BB", 61: "STATUS", 62: "RI", 63: "DCD", 64: "CTS", 65: "RTS", 66: "DTR", 67: "TXD",
            68: "RXD", 69: "USB_DP", 70: "USB_DM", 71: "USB_VBUS", 115: "USB_BOOT"}
eg_gnd = [8, 9, 19, 22, 36, 46, 48, 50, 51, 52, 53, 54, 56, 72] + list(range(85, 113))
eg_types = {"VBAT_RF": PW, "VBAT_BB": PW, "VDD_EXT": "power_out", "USIM_VDD": "power_out", "USIM_GND": PW,
            "USB_VBUS": PW, "ANT_MAIN": "passive", "ANT_DIV": "passive", "ANT_GNSS": "passive", "PWRKEY": "input",
            "RESET_N": "input", "STATUS": "open_collector", "NET_STATUS": "output", "NET_MODE": "output",
            "USIM_PRESENCE": "input", "USB_BOOT": "input", "WAKEUP_IN": "input", "AP_READY": "input", "W_DISABLE#": "input",
            "DBG_RXD": "input", "DBG_TXD": "output", "RXD": "input", "TXD": "output", "RTS": "input", "DTR": "input",
            "CTS": "output", "DCD": "output", "RI": "output", "USIM_CLK": "output", "USIM_RST": "output"}
eg_left = [(str(n), eg_named[n], eg_types.get(eg_named[n], IO)) for n in (59, 60, 57, 58, 71, 7)] + [None] + \
          [(str(n), eg_named[n], eg_types.get(eg_named[n], IO)) for n in (21, 20, 61, 6, 5, 115, 1, 2, 4)]
eg_right = [(str(n), eg_named[n], eg_types.get(eg_named[n], IO)) for n in (49, 35, 47)] + [None] + \
           [(str(n), eg_named[n], eg_types.get(eg_named[n], IO)) for n in (69, 70)] + [None] + \
           [(str(n), eg_named[n], eg_types.get(eg_named[n], IO)) for n in (14, 15, 16, 17, 13, 10)] + [None] + \
           [(str(n), eg_named[n], eg_types.get(eg_named[n], IO)) for n in (12, 11, 67, 68, 64, 65, 66, 63, 62)]
eg = symbol("EG25-G", "U", "EG25-G", "FC_RevC:Quectel_EG25-G_LGA-144",
            "https://www.quectel.com/product/lte-eg25-g", "Quectel EG25-G LTE Cat-4 module, global bands, USB 2.0, LGA-144",
            30.48, 2.54 * (len(eg_right) + 2), left=eg_left, right=eg_right,
            bottom=[None, None, None, None, None, ("8", "GND", PW)])
hh = 2.54 * (len(eg_right) + 2) / 2
extra = [pin(str(n), "GND", "passive", -15.24 + 2.54 * 6, -hh - 2.54, 90, hidden=True) for n in eg_gnd[1:]]
nc_eg = [n for n in range(1, 145) if not (73 <= n <= 84) and n not in eg_named and n not in eg_gnd]
for i, n in enumerate(nc_eg):
    extra.append(pin(str(n), f"NC{n}", NC_, 15.24 + 2.54, hh - 2.54 * (len(eg_right) + 1), 180, hidden=True))
eg = eg.replace('\n\t\t)\n\t\t(embedded_fonts no)', "\n" + "\n".join(extra) + '\n\t\t)\n\t\t(embedded_fonts no)')

lib = ('(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "fc_revc_make_symbols")\n\t(generator_version "9.0")\n'
       + icm + "\n" + esp + "\n" + bmi_txt + "\n" + rv + "\n" + eg + "\n)\n")
open(OUT, "w", encoding="utf-8").write(lib)
print("wrote", os.path.abspath(OUT))
