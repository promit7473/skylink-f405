"""Rev C netlist: every part, value, footprint and pin connection.

Run: python3 design.py [n_sheets]   (n_sheets limits how many sheets are written, for step-by-step review)
Sources for each sub-circuit are noted inline; see ../../docs/DESIGN_SPEC.md.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_schematic import Part, Sheet, write_project

R0402, R0603 = "Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_0603_1608Metric"
C0402, C0603, C0805, C1206, C1210 = ("Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0603_1608Metric",
                                     "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_1206_3216Metric",
                                     "Capacitor_SMD:C_1210_3225Metric")
LED0603 = "LED_SMD:LED_0603_1608Metric"
FB0402 = "Inductor_SMD:L_0402_1005Metric"
IND_SRP = "Inductor_SMD:L_Bourns_SRP5030T"
IND_1U = "Inductor_SMD:L_0805_2012Metric"
CP7343 = "Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D"
TP1MM = "TestPoint:TestPoint_Pad_D1.0mm"
SJ2 = "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm"
SJ3 = "Jumper:SolderJumper-3_P1.3mm_Open_RoundedPad1.0x1.5mm"


def R(ref, val, a, b, fp=R0402):
    return Part(ref, "Device:R", val, fp, {"1": a, "2": b}, rot=90)


def C(ref, val, a, b, fp=C0402):
    return Part(ref, "Device:C", val, fp, {"1": a, "2": b}, rot=90)


def GH(ref, value, nets, vertical=False):
    n = len(nets)
    pins = {str(i + 1): net for i, net in enumerate(nets) if net}
    nc = [str(i + 1) for i, net in enumerate(nets) if not net]
    pins["MP"] = "GND"
    return Part(ref, f"Connector_Generic_MountingPin:Conn_01x{n:02d}_MountingPin", value,
                (f"Connector_JST:JST_GH_BM{n:02d}B-GHS-TBT_1x{n:02d}-1MP_P1.25mm_Vertical" if vertical else
                 f"Connector_JST:JST_GH_SM{n:02d}B-GHS-TB_1x{n:02d}-1MP_P1.25mm_Horizontal"), pins, nc)


def TP(ref, net, fp=TP1MM):
    return Part(ref, "Connector:TestPoint", net, fp, {"1": net})


def FLAG(ref, net):
    return Part(ref, "power:PWR_FLAG", "PWR_FLAG", "", {"1": net})


# ---------------------------------------------------------------- 1. POWER
power = Sheet("Power", "power.kicad_sch", "Power: VBAT input, 5V buck, 3V3 LDOs", [
    ("Battery input + protection", [
        Part("J20", "Connector_Generic:Conn_01x01", "VBAT pad", "TestPoint:TestPoint_Pad_3.0x3.0mm", {"1": "VBAT"}),
        Part("J21", "Connector_Generic:Conn_01x01", "GND pad", "TestPoint:TestPoint_Pad_3.0x3.0mm", {"1": "GND"}),
        Part("D1", "Device:D_TVS", "SMBJ28CA", "Diode_SMD:D_SMB", {"1": "VBAT", "2": "GND"}),
        C("C1", "10uF 50V X7R", "VBAT", "GND", C1210),
        C("C2", "10uF 50V X7R", "VBAT", "GND", C1210),
        FLAG("#FLG01", "VBAT"), FLAG("#FLG02", "GND"),
    ]),
    ("5V 3A buck: LMR33630B 1.4MHz (TI Table 9-2)", [
        Part("U1", "Regulator_Switching:LMR33630BDDA", "LMR33630BDDA", None,
             {"VIN": "VBAT", "EN": "VBAT", "GND": "GND", "FB": "BUCK_FB", "VCC": "BUCK_VCC",
              "BOOT": "BUCK_BOOT", "SW": "BUCK_SW"}, nc=["PG"]),
        C("C3", "220nF 50V", "VBAT", "GND", C0603),
        C("C4", "100nF", "BUCK_BOOT", "BUCK_SW"),
        C("C5", "1uF", "BUCK_VCC", "GND"),
        Part("L1", "Device:L", "2.2uH 6A (SRP5030T-2R2M)", IND_SRP, {"1": "BUCK_SW", "2": "+5V"}, rot=90),
        C("C6", "22uF 16V X5R", "+5V", "GND", C1206),
        C("C7", "22uF 16V X5R", "+5V", "GND", C1206),
        R("R1", "100k 1%", "+5V", "BUCK_FB"),
        R("R2", "24.9k 1%", "BUCK_FB", "GND"),
        FLAG("#FLG03", "+5V"),
    ]),
    ("USB power path", [
        Part("D2", "Diode:SS14", "SS14", None, {"A": "USBC_VBUS", "K": "+5V"}),
    ]),
    ("3V3 digital: TLV75733P 1A (TI SBVS322C)", [
        Part("U2", "Regulator_Linear:TLV75733PDRV", "TLV75733PDRV", None,
             {"IN": "+5V", "EN": "+5V", "GND": "GND", "OUT": "+3V3"}, nc=["NC"]),
        C("C8", "10uF", "+5V", "GND", C0603),
        C("C9", "22uF", "+3V3", "GND", C0805),
        C("C10", "100nF", "+3V3", "GND"),
    ]),
    ("3V3 sensors: AP2112K (IMUs only; baro + mag on main 3V3)", [
        Part("U3", "Regulator_Linear:AP2112K-3.3", "AP2112K-3.3", None,
             {"VIN": "+5V", "EN": "+5V", "GND": "GND", "VOUT": "+3V3_SENS"}, nc=["NC"]),
        C("C11", "1uF", "+5V", "GND"),
        C("C12", "10uF", "+3V3_SENS", "GND", C0603),
        C("C13", "100nF", "+3V3_SENS", "GND"),
    ]),
    ("Battery voltage sense (x11)", [
        R("R3", "10k 1%", "VBAT", "VBAT_SENSE"),
        R("R4", "1k 1%", "VBAT_SENSE", "GND"),
        C("C14", "100nF", "VBAT_SENSE", "GND"),
    ]),
    ("Power LED", [
        R("R5", "1k", "+3V3", "LED_PWR_A"),
        Part("D3", "Device:LED", "Green", LED0603, {"A": "LED_PWR_A", "K": "GND"}),
    ]),
    ("3V8 2.5A modem buck: LMR33630B (Vout = 1.0 V x (1 + 100k/35.7k) = 3.80 V)", [
        Part("U4", "Regulator_Switching:LMR33630BDDA", "LMR33630BDDA", None,
             {"VIN": "VBAT", "EN": "VBAT", "GND": "GND", "FB": "LTE_FB", "VCC": "LTE_BUCK_VCC",
              "BOOT": "LTE_BOOT", "SW": "LTE_SW"}, nc=["PG"]),
        C("C80", "10uF 50V X7R", "VBAT", "GND", C1210),
        C("C81", "220nF 50V", "VBAT", "GND", C0603),
        C("C82", "100nF", "LTE_BOOT", "LTE_SW"),
        C("C83", "1uF", "LTE_BUCK_VCC", "GND"),
        Part("L2", "Device:L", "2.2uH 6A (SRP5030T-2R2M)", IND_SRP, {"1": "LTE_SW", "2": "+3V8_LTE"}, rot=90),
        C("C84", "22uF 16V X5R", "+3V8_LTE", "GND", C1206),
        C("C85", "22uF 16V X5R", "+3V8_LTE", "GND", C1206),
        R("R80", "100k 1%", "+3V8_LTE", "LTE_FB"),
        R("R81", "35.7k 1%", "LTE_FB", "GND"),
        FLAG("#FLG04", "+3V8_LTE"),
    ]),
    ("RV1106 rails: 4x TLV62568 (FB 0.6 V) + TLV75718 1.8 V LDO; core, CPU, 1.8 V, DDR, then 3.3 V IO (RC-delayed EN)", [
        # U6: VDD_LOGIC (0.90 V)
        Part("U6", "Regulator_Switching:TLV62568DBV", "TLV62568DBV", None,
             {"VIN": "+5V", "GND": "GND", "SW": "LOGIC_SW", "FB": "LOGIC_FB", "EN": "+5V"}),
        Part("L4", "Device:L", "1uH 2A", IND_1U, {"1": "LOGIC_SW", "2": "VDD_LOGIC"}, rot=90),
        C("C86", "10uF", "+5V", "GND", C0603),
        C("C87", "22uF", "VDD_LOGIC", "GND", C0805),
        R("R84", "49.9k", "VDD_LOGIC", "LOGIC_FB"),
        R("R85", "100k", "LOGIC_FB", "GND"),
        FLAG("#FLG05", "VDD_LOGIC"),
        # U5: VDD_CPU (0.95 V)
        Part("U5", "Regulator_Switching:TLV62568DBV", "TLV62568DBV", None,
             {"VIN": "+5V", "GND": "GND", "SW": "CPU_SW", "FB": "CPU_FB", "EN": "EN_CPU"}),
        Part("L3", "Device:L", "1uH 2A", IND_1U, {"1": "CPU_SW", "2": "VDD_CPU"}, rot=90),
        C("C88", "10uF", "+5V", "GND", C0603),
        C("C89", "22uF", "VDD_CPU", "GND", C0805),
        R("R82", "59k", "VDD_CPU", "CPU_FB"),
        R("R83", "100k", "CPU_FB", "GND"),
        FLAG("#FLG06", "VDD_CPU"),
        # U7: VDDQ_DDR (1.35 V)
        Part("U7", "Regulator_Switching:TLV62568DBV", "TLV62568DBV", None,
             {"VIN": "+5V", "GND": "GND", "SW": "DDR_SW", "FB": "DDR_FB", "EN": "EN_DDR"}),
        Part("L5", "Device:L", "1uH 2A", IND_1U, {"1": "DDR_SW", "2": "VDDQ_DDR"}, rot=90),
        C("C90", "10uF", "+5V", "GND", C0603),
        C("C91", "22uF", "VDDQ_DDR", "GND", C0805),
        R("R86", "124k", "VDDQ_DDR", "DDR_FB"),
        R("R87", "100k", "DDR_FB", "GND"),
        FLAG("#FLG07", "VDDQ_DDR"),
        # U8: +3V3_SOC (3.32 V)
        Part("U8", "Regulator_Switching:TLV62568DBV", "TLV62568DBV", None,
             {"VIN": "+5V", "GND": "GND", "SW": "SOC_SW", "FB": "SOC_FB", "EN": "EN_SOC"}),
        Part("L6", "Device:L", "1uH 2A", IND_1U, {"1": "SOC_SW", "2": "+3V3_SOC"}, rot=90),
        C("C92", "10uF", "+5V", "GND", C0603),
        C("C93", "22uF", "+3V3_SOC", "GND", C0805),
        R("R88", "453k", "+3V3_SOC", "SOC_FB"),
        R("R89", "100k", "SOC_FB", "GND"),
        FLAG("#FLG08", "+3V3_SOC"),
        # RC enables
        R("R90", "100k", "+5V", "EN_CPU"), C("C94", "100nF", "EN_CPU", "GND"),
        R("R91", "100k", "+5V", "EN_DDR"), C("C95", "470nF", "EN_DDR", "GND"),
        R("R92", "100k", "+5V", "EN_SOC"), C("C96", "1uF", "EN_SOC", "GND"),
        # 1.8 V LDO, fed from +5V and enabled by the DDR rail's RC (EN threshold ~1.0 V -> ~10.5 ms, before the DDR
        # buck at ~12.9 ms): power-up order VDD_LOGIC -> VDD_CPU -> +1V8_SOC -> VDDQ_DDR -> +3V3_SOC, as the Luckfox
        # Pico Pro/Max RV1106 reference (0.9 V -> 1.8 V -> DDR -> 3.3 V); fed from +3V3_SOC it came up last.
        Part("U9", "Regulator_Linear:TLV75718PDRV", "TLV75718PDRV", None,
             {"6": "+5V", "4": "EN_DDR", "3": "GND", "7": "GND", "1": "+1V8_SOC"}, nc=["2", "5"]),
        C("C97", "1uF", "+5V", "GND"),
        C("C98", "2.2uF", "+1V8_SOC", "GND", C0603),
    ]),
])

# ---------------------------------------------------------------- 2. MCU
mcu_pins = {
    "PA0": "UART4_TX", "PA1": "UART4_RX", "PA2": "USART2_TX", "PA3": "RC_RX", "PA4": "IMU1_ACC_CS",
    "PA5": "SPI1_SCK", "PA6": "SPI1_MISO", "PA7": "SPI1_MOSI", "PA8": "BUZZER_PWM", "PA9": "USART1_TX",
    "PA10": "USART1_RX", "PA11": "STM_USB_DM", "PA12": "STM_USB_DP", "PA13": "SWDIO", "PA14": "SWCLK", "PA15": "M6",
    "PB0": "M1", "PB1": "M4", "PB2": "CAM_SYNC", "PB3": "M5", "PB4": "M3", "PB5": "M2", "PB6": "I2C1_SCL",
    "PB7": "I2C1_SDA", "PB8": "CAN1_RX", "PB9": "CAN1_TX", "PB10": "USART3_TX", "PB11": "USART3_RX",
    "PB12": "IMU2_CS", "PB13": "SPI2_SCK", "PB14": "SPI2_MISO", "PB15": "SPI2_MOSI",
    "PC0": "ADC_RSSI", "PC1": "ADC_CURR", "PC2": "VBAT_SENSE", "PC3": "IMU1_GYR_CS", "PC4": "SAFETY_SW_IN",
    "PC5": "SAFETY_LED_OUT", "PC6": "USART6_TX", "PC7": "USART6_RX", "PC8": "M7", "PC9": "M8",
    "PC10": "SPI3_SCK", "PC11": "SPI3_MISO", "PC12": "SPI3_MOSI", "PC13": "VBUS_DET", "PC14": "LED_STATUS",
    "PC15": "SD_CS", "PD2": "ESC_TLM", "PH0": "OSC_IN", "PH1": "OSC_OUT",
    "VDD": "+3V3", "VSS": "GND", "VBAT": "+3V3", "VDDA": "VDDA", "VSSA": "GND",
    "VCAP_1": "VCAP1", "VCAP_2": "VCAP2", "NRST": "NRST", "BOOT0": "BOOT0",
}
mcu = Sheet("MCU", "mcu.kicad_sch", "MCU: STM32F405RGT6", [
    ("STM32F405RGT6 (pin map from ArduPilot ACNS-CM4Pilot, see spec)", [
        Part("U10", "MCU_ST_STM32F4:STM32F405RGTx", "STM32F405RGT6", None, mcu_pins),
    ]),
    ("Decoupling (RM0090 / DS8626 power scheme)", [
        C("C20", "100nF", "+3V3", "GND"), C("C21", "100nF", "+3V3", "GND"),
        C("C22", "100nF", "+3V3", "GND"), C("C23", "100nF", "+3V3", "GND"),
        C("C24", "4.7uF", "+3V3", "GND", C0603),
        C("C25", "100nF (VBAT)", "+3V3", "GND"),
        C("C26", "2.2uF low-ESR", "VCAP1", "GND", C0603),
        C("C27", "2.2uF low-ESR", "VCAP2", "GND", C0603),
        Part("FB10", "Device:FerriteBead_Small", "600R@100MHz", FB0402, {"1": "+3V3", "2": "VDDA"}, rot=90),
        C("C28", "1uF", "VDDA", "GND"), C("C29", "10nF", "VDDA", "GND"),
        FLAG("#FLG10", "VDDA"),
    ]),
    ("Clock: 16MHz HSE (CL=10pF)", [
        Part("Y1", "Device:Crystal_GND24", "16MHz CL10pF", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
             {"1": "OSC_IN", "3": "OSC_OUT", "2": "GND", "4": "GND"}),
        C("C30", "12pF C0G", "OSC_IN", "GND"), C("C31", "12pF C0G", "OSC_OUT", "GND"),   # CL 10 pF = 12/2 + ~4 pF stray (TR-006)
    ]),
    ("Reset / boot", [
        C("C32", "100nF", "NRST", "GND"),
        R("R10", "10k", "BOOT0", "GND"),
        TP("TP10", "BOOT0"),
    ]),
    ("Status LED / VBUS detect", [
        R("R11", "330R", "LED_STATUS", "LED_STAT_A"),
        Part("D10", "Device:LED", "Blue", LED0603, {"A": "LED_STAT_A", "K": "GND"}),
        R("R12", "10k", "+5V", "VBUS_DET"),
        R("R13", "20k", "VBUS_DET", "GND"),
    ]),
    ("I2C1 pull-ups", [
        R("R14", "2.2k", "+3V3", "I2C1_SCL"),
        R("R15", "2.2k", "+3V3", "I2C1_SDA"),
    ]),
    ("Analog inputs (RC filtered)", [
        R("R16", "1k", "CURR_IN", "ADC_CURR"), C("C33", "100nF", "ADC_CURR", "GND"),
        R("R17", "1k", "RSSI_IN", "ADC_RSSI"), C("C34", "100nF", "ADC_RSSI", "GND"),
    ]),
    ("Safety switch (Pixhawk GPS port)", [
        R("R18", "1k", "SAFETY_SW", "SAFETY_SW_IN"),
        R("R19", "10k", "SAFETY_SW_IN", "GND"),
        R("R20", "47R", "SAFETY_LED_OUT", "SAFETY_LED"),
    ]),
    ("Buzzer driver", [
        R("R21", "100R", "BUZZER_PWM", "BUZZER_G"),
        R("R22", "100k", "BUZZER_G", "GND"),
        Part("Q10", "Transistor_FET:AO3400A", "AO3400A", None, {"G": "BUZZER_G", "S": "GND", "D": "BUZZER_N"}),
        Part("D11", "Diode:1N4148W", "1N4148W", None, {"A": "BUZZER_N", "K": "+5V"}),
        TP("TP11", "+5V"),
        TP("TP12", "BUZZER_N"),
    ]),
    ("RC input: SBUS inverter, jumper select", [
        Part("U11", "74xGxx:74LVC1G04", "74LVC1G04", "Package_TO_SOT_SMD:SOT-23-5",
             {"2": "RC_RX_RAW", "4": "RC_RX_INV", "5": "+3V3", "3": "GND"}, nc=["1"]),
        C("C35", "100nF", "+3V3", "GND"),
        Part("JP10", "Jumper:SolderJumper_3_Open", "1-2 CRSF / 2-3 SBUS", SJ3,
             {"A": "RC_RX_RAW", "C": "RC_RX", "B": "RC_RX_INV"}),
    ]),
])

# ---------------------------------------------------------------- 3. SENSORS
sensors = Sheet("Sensors", "sensors.kicad_sch", "Sensors: dual IMU, baro, mag", [
    ("IMU1: BMI088 on SPI1 (Bosch DS001 Table 14)", [
        Part("U20", "FC_RevC:BMI088", "BMI088", None,
             {"VDD": "+3V3_SENS", "VDDIO": "+3V3_SENS", "GNDA": "GND", "GNDIO": "GND", "PS": "GND",
              "SCK/SCL": "SPI1_SCK", "SDI/SDA": "SPI1_MOSI", "SDO1": "SPI1_MISO", "SDO2": "SPI1_MISO",
              "~{CSB1}": "IMU1_ACC_CS", "~{CSB2}": "IMU1_GYR_CS"},
             nc=["INT1", "INT2", "INT3", "INT4"]),
        C("C69", "100nF", "+3V3_SENS", "GND"),   # local VDD/VDDIO decoupling under U20 (TR-009 DC-001)
        C("C40", "100nF", "+3V3_SENS", "GND"), C("C41", "100nF", "+3V3_SENS", "GND"),
    ]),
    ("IMU2: ICM-42688-P on SPI2 (TDK DS-000347 sec 4)", [
        Part("U21", "FC_RevC:ICM-42688-P", "ICM-42688-P", None,
             {"AP_CS": "IMU2_CS", "AP_SCLK": "SPI2_SCK", "AP_SDI": "SPI2_MOSI", "AP_SDO": "SPI2_MISO",
              "VDD": "+3V3_SENS", "VDDIO": "+3V3_SENS", "GND": "GND", "RESV_GND": "GND", "INT2/FSYNC": "GND"},
             nc=["INT1", "2", "3", "10", "11"], props={"LCSC": "C1850418"}),
        C("C42", "100nF", "+3V3_SENS", "GND"),
        C("C43", "2.2uF", "+3V3_SENS", "GND", C0603),
        C("C44", "10nF", "+3V3_SENS", "GND"),
    ]),
    ("Baro: MS5611 on I2C1, addr 0x77 (PS=VDD, CSB=GND)", [
        Part("U22", "Sensor_Pressure:MS5611-01BA", "MS5611-01BA03", None,
             {"VDD": "+3V3", "PS": "+3V3", "GND": "GND", "CSB": "GND",
              "SDI/SDA": "I2C1_SDA", "SCLK": "I2C1_SCL"}, nc=["SDO"]),
        C("C45", "100nF", "+3V3", "GND"),
    ]),
    ("Mag: IST8310 on I2C1, addr 0x0C (CAD0=CAD1=GND)", [
        Part("U23", "Sensor_Magnetic:IST8310", "IST8310", None,
             {"SCL": "I2C1_SCL", "SDA": "I2C1_SDA", "AVDD": "+3V3", "DVDD": "+3V3",
              "VPP": "+3V3", "VSS": "GND", "CAD0": "GND", "CAD1": "GND", "C1": "MAG_C1"},
             nc=["NC", "~{RST}", "DRDY"], props={"LCSC": "C2683055"}),
        C("C46", "4.7uF (set/reset)", "MAG_C1", "GND", C0603),
        C("C47", "100nF", "+3V3", "GND"), C("C48", "100nF", "+3V3", "GND"),
    ]),
])

# ---------------------------------------------------------------- 4. COMMS
comms = Sheet("Comms", "comms.kicad_sch", "USB, CAN, microSD, ESP32-C3 WiFi", [
    ("USB-C (device, 5.1k CC pull-downs) + ESD", [
        Part("J30", "Connector:USB_C_Receptacle_USB2.0_16P", "USB-C", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
             {"VBUS": "USBC_VBUS", "GND": "GND", "CC1": "USB_CC1", "CC2": "USB_CC2", "D+": "USBC_DP", "D-": "USBC_DM",
              "SHIELD": "GND"}, nc=["SBU1", "SBU2"]),
        R("R30", "5.1k", "USB_CC1", "GND"), R("R31", "5.1k", "USB_CC2", "GND"),
        Part("U30", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", None,
             # channels swapped (identical TVS lines): D+ on I/O2 (pins 3/4, the column nearer J30) so the pair
             # leaves the ESD with D+ on the east side, the order U44's pins 9/8 need -> no D+/D- crossing
             {"I/O1": "USBC_DM", "I/O2": "USBC_DP", "VBUS": "USBC_VBUS", "GND": "GND"}),
        C("C70", "100nF", "USBC_VBUS", "GND"),    # USBLC6 VBUS decoupling (TR-009 DC-002)
    ]),
    ("CAN1: TJA1051TK/3 (NXP: S=LOW normal, VIO=3V3, EP=GND), 120R term jumper", [
        Part("U31", "Interface_CAN_LIN:TJA1051TK-3", "TJA1051TK/3", None,
             {"TXD": "CAN1_TX", "RXD": "CAN1_RX", "VCC": "+5V", "VIO": "+3V3", "S": "GND", "GND": "GND",
              "CANH": "CAN_H", "CANL": "CAN_L"}),
        C("C50", "100nF", "+5V", "GND"),
        C("C56", "100nF", "+3V3", "GND"),
        R("R32", "120R", "CAN_H", "CAN_TERM"),
        Part("JP30", "Jumper:SolderJumper_2_Open", "CAN TERM", SJ2, {"A": "CAN_TERM", "B": "CAN_L"}),
    ]),
    ("microSD on SPI3 (Hirose DM3AT)", [
        Part("J31", "Connector:Micro_SD_Card_Det_Hirose_DM3AT", "microSD", "Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5",
             {"DAT2": "SD_DAT2", "DAT3/CD": "SD_CS", "CMD": "SPI3_MOSI", "VDD": "+3V3", "CLK": "SPI3_SCK",
              "VSS": "GND", "DAT0": "SPI3_MISO", "DAT1": "SD_DAT1", "SHIELD": "GND"}, nc=["DET_A", "DET_B"]),
        R("R33", "10k", "+3V3", "SD_CS"), R("R34", "10k", "+3V3", "SPI3_MOSI"),
        R("R35", "10k", "+3V3", "SPI3_MISO"), R("R36", "10k", "+3V3", "SD_DAT1"),
        R("R37", "10k", "+3V3", "SD_DAT2"),
        C("C51", "10uF", "+3V3", "GND", C0603), C("C52", "100nF", "+3V3", "GND"),
    ]),
    ("ESP32-C3-MINI-1 WiFi MAVLink bridge (Espressif DS v2.2)", [
        Part("U32", "FC_RevC:ESP32-C3-MINI-1", "ESP32-C3-MINI-1-N4", None,
             {"3V3": "+3V3", "GND": "GND", "EN": "ESP_EN", "RXD0/IO20": "UART4_TX", "TXD0/IO21": "UART4_RX",
              "IO19/USB_D+": "ESP_USB_DP", "IO18/USB_D-": "ESP_USB_DM", "IO9/BOOT": "ESP_IO9",
              "IO8": "ESP_IO8", "IO2": "ESP_IO2"},
             nc=["NC", "IO0", "IO1", "IO3", "IO4", "IO5", "IO6", "IO7", "IO10"]),
        C("C53", "10uF", "+3V3", "GND", C0603), C("C54", "100nF", "+3V3", "GND"),
        R("R38", "10k", "+3V3", "ESP_EN"), C("C55", "1uF", "ESP_EN", "GND"),
        R("R39", "10k", "+3V3", "ESP_IO9"), R("R40", "10k", "+3V3", "ESP_IO8"),
        R("R41", "10k", "+3V3", "ESP_IO2"),
        TP("TP30", "ESP_EN"), TP("TP31", "ESP_IO9"), TP("TP32", "ESP_USB_DP"), TP("TP33", "ESP_USB_DM"),
    ]),
])

# ---------------------------------------------------------------- 5. CONNECTORS
conns = Sheet("Connectors", "connectors.kicad_sch", "Connectors (JST-GH, Pixhawk pinouts)", [
    ("ESC (8-pin)", [
        GH("J1", "ESC1 M1-M4", ["VBAT", "GND", "CURR_IN", "ESC_TLM", "M1", "M2", "M3", "M4"]),
        GH("J2", "ESC2 M5-M8", [None, "GND", None, None, "M5", "M6", "M7", "M8"])   # VBAT taken from ESC1 / pads only,
    ]),
    ("GPS1 (10-pin Pixhawk)", [
        GH("J3", "GPS1", ["+5V", "USART1_TX", "USART1_RX", "I2C1_SCL", "I2C1_SDA", "SAFETY_SW", "SAFETY_LED",
                          "+3V3", "BUZZER_N", "GND"]),
    ]),
    ("Telemetry", [
        GH("J4", "TELEM1", ["+5V", "USART3_TX", "USART3_RX", None, None, "GND"], vertical=True),
    ]),
    ("RC / CAN / I2C / CAM", [
        GH("J6", "RC IN", ["+5V", "RC_RX_RAW", "USART2_TX", "RSSI_IN", "GND"]),
        GH("J7", "CAN1", ["+5V", "CAN_H", "CAN_L", "GND"]),
        GH("J8", "I2C", ["+5V", "I2C1_SCL", "I2C1_SDA", "GND"]),
        GH("J9", "CAM", ["+5V", "CAM_SYNC", "GND"]),
    ]),
    ("Webcam (USB 2.0, hub port 1)", [
        GH("J11", "WEBCAM USB", ["+5V_CAM", "CAM_USB_DM", "CAM_USB_DP", "GND"]),
    ]),
    ("Debug", [
        Part("J10", "Connector_Generic:Conn_02x03_Odd_Even", "SWD Tag-Connect TC2030",
             "Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical",
             {"1": "+3V3", "2": "SWDIO", "3": "NRST", "4": "SWCLK", "5": "GND"}, nc=["6"]),
    ]),
    ("Mounting (corner M3, 68 x 68 mm)", [
        Part(f"H{i}", "Mechanical:MountingHole", "M3", "MountingHole:MountingHole_3.2mm_M3") for i in range(1, 5)
    ]),
])

# ---------------------------------------------------------------- 6. SOC
rv_map = {
    **{str(p): "VDD_LOGIC" for p in (10, 51, 54, 55, 82, 103, 116, 67, 71)},
    "115": "VDD_CPU",
    **{str(p): "VDDQ_DDR" for p in (49, 50, 56)},
    **{str(p): "+1V8_SOC" for p in (1, 24, 31, 53, 70, 96)},
    **{str(p): "+3V3_SOC" for p in (13, 19, 28, 43, 61, 81, 88, 101, 108)},
    **{str(p): "GND" for p in (37, 57, 129)},
    "41": "NAND_D0", "42": "NAND_D1", "44": "NAND_D2", "39": "NAND_D3", "47": "NAND_CS", "48": "NAND_CLK",
    "26": "RV_USB_DM", "27": "RV_USB_DP", "25": "RV_VBUSDET",
    "66": "RV_NPOR", "68": "RV_XIN", "69": "RV_XOUT", "21": "RTC_XIN", "20": "RTC_XOUT",
    "52": "DRAM_ZQ", "30": "CODEC_VCM", "23": "RV_BOOT",
    "79": "RV_DBG_TX", "80": "RV_DBG_RX",
    "111": "RV_SD_CLK", "112": "RV_SD_CMD", "110": "RV_SD_D0", "109": "RV_SD_D1",
    "114": "RV_SD_D2", "113": "RV_SD_D3", "106": "RV_SD_DET",
    "72": "LTE_PWRKEY_CTL", "85": "LTE_RESET_CTL",  # reset on GPIO1_D3 (pin 85): free escape (layout)
    "75": "LTE_STATUS_N", "76": "HUB_RESET_N", "78": "RV_LED",
}
rv_nc = [str(n) for n in range(1, 130) if str(n) not in rv_map]

soc = Sheet("SoC", "soc.kicad_sch", "SoC: RV1106G3 + boot NAND + clocks + microSD #2 for video", [
    ("RV1106G3 vision SoC", [
        Part("U40", "FC_RevC:RV1106G3", "RV1106G3", None, rv_map, nc=rv_nc),
        R("R101", "240R 1%", "DRAM_ZQ", "GND"),
        C("C105", "1uF", "CODEC_VCM", "GND"),
    ]),
    ("Boot SPI NAND: W25N02KVZEIR (2 Gbit QSPI)", [
        Part("U41", "Memory_Flash:W25Q32JVZP", "W25N02KVZEIR",
             "Package_SON:WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm",
             {"1": "NAND_CS", "2": "NAND_D1", "3": "NAND_D2", "4": "GND", "5": "NAND_D0",
              "6": "NAND_CLK", "7": "NAND_D3", "8": "+3V3_SOC", "9": "GND"}),
        R("R100", "10k", "+3V3_SOC", "NAND_CS"),
        C("C100", "100nF", "+3V3_SOC", "GND"),
    ]),
    ("Clocks: 24 MHz main + 32.768 kHz RTC", [
        Part("Y40", "Device:Crystal_GND24", "24MHz CL12pF", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
             {"1": "RV_XIN", "3": "RV_XOUT", "2": "GND", "4": "GND"}),
        C("C101", "18pF C0G", "RV_XIN", "GND"),
        C("C102", "18pF C0G", "RV_XOUT", "GND"),
        Part("Y41", "Device:Crystal", "32.768kHz CL9pF", "Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm",
             {"1": "RTC_XIN", "2": "RTC_XOUT"}),
        C("C103", "12pF C0G", "RTC_XIN", "GND"),
        C("C104", "12pF C0G", "RTC_XOUT", "GND"),
    ]),
    ("POR reset, maskrom boot, VBUS detect, debug UART, LED", [
        R("R102", "10k", "+3V3_SOC", "RV_NPOR"),
        C("C106", "1uF", "RV_NPOR", "GND"),
        TP("TP40", "RV_NPOR"),
        R("R103", "10k", "+1V8_SOC", "RV_BOOT"),
        Part("SW40", "Switch:SW_Push", "BOOT", "Button_Switch_SMD:SW_SPST_PTS810",
             {"1": "RV_BOOT", "2": "GND"}),
        R("R104", "10k", "USBC_VBUS", "RV_VBUSDET"),
        R("R105", "20k", "RV_VBUSDET", "GND"),
        TP("TP41", "RV_DBG_TX"),
        TP("TP42", "RV_DBG_RX"),
        R("R106", "1k", "RV_LED", "RV_LED_A"),
        Part("D40", "Device:LED", "Green", LED0603, {"A": "RV_LED_A", "K": "GND"}),
    ]),
    ("microSD #2 on SDMMC1 (video storage)", [
        Part("J40", "Connector:Micro_SD_Card_Det_Hirose_DM3AT", "microSD (video)",
             "Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5",
             {"DAT2": "RV_SD_D2", "DAT3/CD": "RV_SD_D3", "CMD": "RV_SD_CMD", "VDD": "+3V3_SOC",
              "CLK": "RV_SD_CLK", "VSS": "GND", "DAT0": "RV_SD_D0", "DAT1": "RV_SD_D1",
              "SHIELD": "GND", "DET_A": "RV_SD_DET", "DET_B": "GND"}),
        R("R107", "10k", "+3V3_SOC", "RV_SD_CMD"),
        R("R108", "10k", "+3V3_SOC", "RV_SD_D0"),
        R("R109", "10k", "+3V3_SOC", "RV_SD_D1"),
        R("R110", "10k", "+3V3_SOC", "RV_SD_D2"),
        R("R111", "10k", "+3V3_SOC", "RV_SD_D3"),
        R("R112", "10k", "+3V3_SOC", "RV_SD_DET"),
        C("C107", "10uF", "+3V3_SOC", "GND", C0603),
        C("C108", "100nF", "+3V3_SOC", "GND"),
    ]),
    ("RV1106 decoupling (Rockchip: one 100nF per supply pin)", [
        *[C(f"C{i}", "100nF", "VDD_LOGIC", "GND") for i in range(110, 119)],
        C("C119", "10uF", "VDD_LOGIC", "GND", C0603),
        C("C120", "100nF", "VDD_CPU", "GND"),
        C("C121", "10uF", "VDD_CPU", "GND", C0603),
        *[C(f"C{i}", "100nF", "VDDQ_DDR", "GND") for i in range(122, 125)],
        C("C125", "10uF", "VDDQ_DDR", "GND", C0603),
        *[C(f"C{i}", "100nF", "+1V8_SOC", "GND") for i in range(126, 132)],
        *[C(f"C{i}", "100nF", "+3V3_SOC", "GND") for i in range(132, 141)],
    ]),
])

# ---------------------------------------------------------------- 7. USBHUB
hub_map = {
    "30": "HUB_UP_DM", "31": "HUB_UP_DP",
    "1": "CAM_USB_DM", "2": "CAM_USB_DP",
    "3": "LTE_USB_DM", "4": "LTE_USB_DP",
    "6": "STM_USB_DM", "7": "STM_USB_DP",
    "8": "ESP_USB_DM", "9": "ESP_USB_DP",
    **{str(p): "+3V3_SOC" for p in (5, 10, 29, 36, 15, 23)},
    "14": "HUB_CRFILT", "34": "HUB_PLLFILT", "35": "HUB_RBIAS",
    "33": "HUB_XIN", "32": "HUB_XOUT",
    "26": "HUB_RESET_N", "27": "HUB_VBUSDET",
    "11": "GND", "37": "GND",
    "12": "CAM_PRTPWR", "13": "CAM_OCS_N",
    "17": "HUB_OCS2_N", "19": "HUB_OCS3_N", "21": "HUB_OCS4_N",
    "22": "HUB_SDA_STRAP", "24": "HUB_CFG0", "25": "HUB_CFG1", "28": "HUB_LOCALPWR",
}
hub_nc = ["16", "18", "20"]

usbhub = Sheet("USBHub", "usbhub.kicad_sch", "USB Hub: USB2514B + 2x FSUSB42 mux + webcam power switch", [
    ("USB2514B 4-port USB 2.0 hub + straps + crystal + decoupling", [
        Part("U42", "Interface_USB:USB2514B_Bi", "USB2514B", None, hub_map, nc=hub_nc),
        R("R120", "10k", "HUB_SDA_STRAP", "GND"),
        R("R121", "10k", "HUB_CFG0", "GND"),
        R("R122", "10k", "HUB_CFG1", "GND"),
        R("R123", "10k", "+3V3_SOC", "HUB_LOCALPWR"),
        R("R124", "12k 1%", "HUB_RBIAS", "GND"),
        C("C141", "1uF", "HUB_CRFILT", "GND"),
        C("C142", "1uF", "HUB_PLLFILT", "GND"),
        R("R125", "10k", "+3V3_SOC", "HUB_RESET_N"),
        C("C143", "100nF", "HUB_RESET_N", "GND"),
        R("R126", "47k", "+5V", "HUB_VBUSDET"),
        R("R127", "100k", "HUB_VBUSDET", "GND"),
        R("R128", "10k", "+3V3_SOC", "CAM_OCS_N"),
        R("R129", "10k", "+3V3_SOC", "HUB_OCS2_N"),
        R("R130", "10k", "+3V3_SOC", "HUB_OCS3_N"),
        R("R131", "10k", "+3V3_SOC", "HUB_OCS4_N"),
        Part("Y42", "Device:Crystal_GND24", "24MHz CL12pF", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
             {"1": "HUB_XIN", "3": "HUB_XOUT", "2": "GND", "4": "GND"}),
        C("C144", "18pF C0G", "HUB_XIN", "GND"),
        C("C145", "18pF C0G", "HUB_XOUT", "GND"),
        *[C(f"C{i}", "100nF", "+3V3_SOC", "GND") for i in range(146, 152)],
        C("C152", "4.7uF", "+3V3_SOC", "GND", C0603),
    ]),
    ("Webcam port power switch: TPS2051C", [
        Part("U43", "Power_Management:TPS2051CDBV", "TPS2051CDBV", None,
             {"IN": "+5V", "GND": "GND", "EN": "CAM_PRTPWR", "~{FLT}": "CAM_OCS_N", "OUT": "+5V_CAM"}),
        C("C153", "100nF", "+5V", "GND"),
        C("C154", "47uF 10V", "+5V_CAM", "GND", C1206),
        C("C155", "100nF", "+5V_CAM", "GND"),
    ]),
    ("USB routing muxes (2x FSUSB42) + mode logic", [
        Part("U44", "Interface_USB:FSUSB42MUX", "FSUSB42MUX", None,
             {"VCC": "+3V3_SOC", "GND": "GND", "SEL": "USB_SEL_RVFLASH", "~{OE}": "GND",
              "D+": "RV_USB_DP", "D-": "RV_USB_DM", "HSD1+": "RVH_USB_DP", "HSD1-": "RVH_USB_DM",
              "HSD2+": "USBC_DP", "HSD2-": "USBC_DM"}),
        Part("U45", "Interface_USB:FSUSB42MUX", "FSUSB42MUX", None,
             {"VCC": "+3V3_SOC", "GND": "GND", "SEL": "USB_SEL_SERVICE", "~{OE}": "GND",
              "D+": "HUB_UP_DP", "D-": "HUB_UP_DM", "HSD1+": "RVH_USB_DP", "HSD1-": "RVH_USB_DM",
              "HSD2+": "USBC_DP", "HSD2-": "USBC_DM"}),
        C("C156", "100nF", "+3V3_SOC", "GND"),
        C("C157", "100nF", "+3V3_SOC", "GND"),
        R("R132", "100k", "USB_SEL_RVFLASH", "GND"),
        Part("JP41", "Jumper:SolderJumper_2_Open", "RV-FLASH", SJ2,
             {"A": "+3V3_SOC", "B": "USB_SEL_RVFLASH"}),
        R("R133", "100k", "USBC_VBUS", "USB_SEL_SERVICE"),
        R("R134", "100k", "USB_SEL_SERVICE", "GND"),
        Part("Q41", "Transistor_FET:2N7002", "2N7002", None,
             {"G": "USB_SEL_RVFLASH", "S": "GND", "D": "USB_SEL_SERVICE"}),
    ]),
])

# ---------------------------------------------------------------- 8. MODEM
eg_map = {
    **{str(p): "+3V8_LTE" for p in (59, 60, 57, 58)},
    **{str(p): "GND" for p in (8, 9, 10, 19, 22, 36, 46, 48, 50, 51, 52, 53, 54, 56, 72, *range(85, 113))},
    "7": "LTE_VDD_EXT", "21": "LTE_PWRKEY", "20": "LTE_RESET_N", "61": "LTE_STATUS", "6": "LTE_NETLIGHT",
    "71": "+5V", "69": "LTE_USB_DP", "70": "LTE_USB_DM",
    "14": "SIM_VDD", "15": "USIM_DATA", "16": "USIM_CLK", "17": "USIM_RST",
    "49": "LTE_ANT_MAIN", "35": "LTE_ANT_DIV",
    "12": "LTE_DBG_TX", "11": "LTE_DBG_RX", "115": "LTE_USB_BOOT",
}
eg_nc = [str(n) for n in range(1, 145) if not 73 <= n <= 84 and str(n) not in eg_map]

modem = Sheet("Modem", "modem.kicad_sch", "Modem: EG25-G + nano-SIM + antennas", [
    ("Quectel EG25-G LTE Cat-4 modem + supply decoupling", [
        Part("U50", "FC_RevC:EG25-G", "EG25-G", None, eg_map, nc=eg_nc),
        Part("C160", "Device:C_Polarized", "100uF 6.3V polymer ESR<0.7R", CP7343,
             {"1": "+3V8_LTE", "2": "GND"}, rot=90),
        C("C161", "100nF", "+3V8_LTE", "GND"),
        C("C162", "33pF", "+3V8_LTE", "GND"),
        C("C163", "10pF", "+3V8_LTE", "GND"),
        C("C164", "100nF", "+3V8_LTE", "GND"),
        C("C165", "33pF", "+3V8_LTE", "GND"),
        C("C166", "10pF", "+3V8_LTE", "GND"),
        Part("D50", "Device:D_TVS", "ESD9B5.0ST5G", "Diode_SMD:D_SOD-923",
             {"1": "+3V8_LTE", "2": "GND"}),
        C("C167", "1uF", "LTE_VDD_EXT", "GND"),
        TP("TP50", "LTE_DBG_TX"),
        TP("TP51", "LTE_DBG_RX"),
        TP("TP52", "LTE_USB_BOOT"),
    ]),
    ("Control: PWRKEY, RESET_N, STATUS, NET_STATUS LED", [
        Part("Q50", "Transistor_BJT:MMBT3904", "MMBT3904", None,
             {"B": "Q50_B", "E": "GND", "C": "LTE_PWRKEY"}),
        R("R150", "4.7k", "LTE_PWRKEY_CTL", "Q50_B"),
        R("R151", "47k", "Q50_B", "GND"),
        Part("Q51", "Transistor_BJT:MMBT3904", "MMBT3904", None,
             {"B": "Q51_B", "E": "GND", "C": "LTE_RESET_N"}),
        R("R152", "4.7k", "LTE_RESET_CTL", "Q51_B"),
        R("R153", "47k", "Q51_B", "GND"),
        R("R154", "10k", "LTE_VDD_EXT", "LTE_STATUS"),
        Part("Q52", "Transistor_BJT:MMBT3904", "MMBT3904", None,
             {"B": "Q52_B", "E": "GND", "C": "LTE_STATUS_N"}),
        R("R155", "10k", "LTE_STATUS", "Q52_B"),
        R("R156", "10k", "+3V3_SOC", "LTE_STATUS_N"),
        Part("Q53", "Transistor_BJT:MMBT3904", "MMBT3904", None,
             {"B": "Q53_B", "E": "GND", "C": "LTE_LED_K"}),
        R("R157", "4.7k", "LTE_NETLIGHT", "Q53_B"),
        R("R158", "1k", "+3V3_SOC", "LTE_LED_A"),
        Part("D51", "Device:LED", "Blue", LED0603, {"A": "LTE_LED_A", "K": "LTE_LED_K"}),
    ]),
    ("Nano-SIM + ESD protection (Quectel HD V1.4 sec 3.9)", [
        Part("J50", "Connector:SIM_Card", "nano-SIM push-push",
             "Connector_Card:nanoSIM_GCT_SIM8060-6-0-14-00",
             {"VCC": "SIM_VDD", "RST": "SIM_RST", "CLK": "SIM_CLK", "GND": "GND", "I/O": "SIM_DATA"},
             nc=["VPP"]),
        R("R159", "22R", "USIM_DATA", "SIM_DATA"),
        R("R160", "22R", "USIM_CLK", "SIM_CLK"),
        R("R161", "22R", "USIM_RST", "SIM_RST"),
        R("R162", "10k", "SIM_VDD", "SIM_DATA"),
        C("C168", "100nF", "SIM_VDD", "GND"),
        C("C169", "33pF", "SIM_DATA", "GND"),
        C("C170", "33pF", "SIM_CLK", "GND"),
        C("C171", "33pF", "SIM_RST", "GND"),
        Part("U51", "Power_Protection:TPD4E05U06DQA", "TPD4E05U06DQA", None,
             {"1": "SIM_DATA", "2": "SIM_CLK", "9": "SIM_CLK", "4": "SIM_RST", "5": "SIM_VDD", "3": "GND", "8": "GND"},
             nc=["6", "7", "10"]),   # pin 9 = flow-through partner of pin 2 (NC inside, TI layout guide)
    ]),
    ("LTE antennas (main + diversity, 50 ohm pi-match)", [
        R("R163", "0R", "LTE_ANT_MAIN", "ANT_MAIN_C"),
        C("C172", "DNP", "LTE_ANT_MAIN", "GND"),
        C("C173", "DNP", "ANT_MAIN_C", "GND"),
        Part("J51", "Connector:Conn_Coaxial", "u.FL LTE MAIN",
             "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical",
             {"1": "ANT_MAIN_C", "2": "GND"}),
        R("R164", "0R", "LTE_ANT_DIV", "ANT_DIV_C"),
        C("C174", "DNP", "LTE_ANT_DIV", "GND"),
        C("C175", "DNP", "ANT_DIV_C", "GND"),
        Part("J52", "Connector:Conn_Coaxial", "u.FL LTE DIV",
             "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical",
             {"1": "ANT_DIV_C", "2": "GND"}),
    ]),
])

# ---------------------------------------------------------------- 9. GNSS
gnss = Sheet("GNSS", "gnss.kicad_sch", "GNSS: u-blox MAX-M10S on USART6", [
    ("u-blox MAX-M10S GNSS + active antenna bias", [
        Part("U60", "RF_GPS:MAX-M10S", "MAX-M10S", None,
             {"VCC": "+3V3", "VCC_IO": "+3V3", "V_BCKP": "+3V3",
              "1": "GND", "10": "GND", "12": "GND",
              "TXD": "USART6_RX", "RXD": "USART6_TX",
              "RF_IN": "GNSS_RF_IN", "VCC_RF": "GNSS_VCC_RF",
              "~{RESET}": "GNSS_RESET_N", "~{SAFEBOOT}": "GNSS_SAFEBOOT_N", "TIMEPULSE": "GNSS_PPS"},
             nc=["EXTINT", "LNA_EN", "VIO_SEL", "SDA", "SCL"]),
        R("R170", "10R", "GNSS_VCC_RF", "GNSS_BIAS"),
        Part("L60", "Device:L", "47nH", "Inductor_SMD:L_0402_1005Metric",
             {"1": "GNSS_BIAS", "2": "GNSS_ANT"}, rot=90),
        C("C190", "100nF", "GNSS_BIAS", "GND"),
        C("C191", "47pF C0G", "GNSS_ANT", "GNSS_RF_IN"),
        Part("J60", "Connector:Conn_Coaxial", "u.FL GNSS",
             "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical",
             {"1": "GNSS_ANT", "2": "GND"}),
        C("C192", "10uF", "+3V3", "GND", C0603),
        C("C193", "100nF", "+3V3", "GND"),
        TP("TP60", "GNSS_RESET_N"),
        TP("TP61", "GNSS_SAFEBOOT_N"),
        TP("TP62", "GNSS_PPS"),
    ]),
])

SHEETS = [power, mcu, sensors, comms, conns, soc, usbhub, modem, gnss]
META = {"title": "STM32F405 Connected Flight Controller Rev C", "date": "2026-10-16", "company": "",
        "comment": "Generated from RevC/tools/design.py - see docs/RevC_Design_Spec.md"}
NOTES = ("Rev C: STM32F405 + RV1106G3 (1080p30 H.264) + EG25-G 4G + MAX-M10S GNSS + USB2514B hub, 8-layer ~75x75 mm.\n"
         "All nets are global labels; net names are identical across sheets.\n"
         "STM32 talks to the RV1106 over USB (hub port 3); USART6 = onboard GNSS.")

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else len(SHEETS)
    write_project(SHEETS[:n], META, NOTES)
    print("wrote", n, "sheet(s)")
