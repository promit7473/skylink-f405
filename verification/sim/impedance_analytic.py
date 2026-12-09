"""TR-005 (part 1): analytical microstrip impedance on L1/L6 of JLC06161H-3313 (Hammerstad-Jensen + thickness correction,
edge-coupled differential per IPC-2141A). openEMS (part 2) checks the routed USB nets full-wave.
Run: python3 impedance_analytic.py
"""
import math

H, ER, T = 0.0994, 4.1, 0.035 + 0.02      # prepreg 3313 to L2 GND, Dk; outer copper incl. plating (mm)


def microstrip(w):
    dw = T / math.pi * (1 + math.log(2 * H / T))
    u = (w + dw) / H
    eeff = (ER + 1) / 2 + (ER - 1) / 2 * (1 + 12 / u) ** -0.5
    z0 = 120 * math.pi / (math.sqrt(eeff) * (u + 1.393 + 0.667 * math.log(u + 1.444)))
    return z0, eeff


def zdiff(z0, s):
    return 2 * z0 * (1 - 0.48 * math.exp(-0.96 * s / H))


for w in (0.127, 0.15, 0.2, 0.25):
    z0, ee = microstrip(w)
    tpd = math.sqrt(ee) / 299.792458 * 1000     # ps/mm
    print(f"w {w:5.3f} mm: Z0 {z0:5.1f} ohm, eps_eff {ee:4.2f}, delay {tpd:4.2f} ps/mm")
z0, _ = microstrip(0.2)
print("\nUSB pair (w 0.2 mm): uncoupled Zdiff = 2*Z0 = {:.1f} ohm".format(2 * z0))
for s in (0.15, 0.2, 0.3):
    print(f"  if edge-coupled at gap {s} mm: Zdiff {zdiff(z0, s):5.1f} ohm")
print("USB 2.0 target 90 ohm +/-15 % (76.5-103.5); Full-Speed is tolerant, High-Speed (Rev C) is not.")
