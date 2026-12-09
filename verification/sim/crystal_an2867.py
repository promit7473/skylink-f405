"""TR-006: 16 MHz HSE crystal — oscillation margin and load-capacitance pulling (ST AN2867 method).

gm_crit = 4 * ESR * (2 pi f)^2 * (C0 + CL)^2 ; gain margin = gm_osc / gm_crit (AN2867 requires >= 5)
CL = C1*C2/(C1+C2) + Cstray ; frequency pulling vs. the crystal's specified CL:
  df/f = Cm/2 * (1/(C0 + CL_actual) - 1/(C0 + CL_spec))   (more load capacitance -> slower)
Crystal: generic 3225 16 MHz, CL 10 pF (Y1). STM32F405 HSE gm (startup) from the datasheet.
Run: python3 crystal_an2867.py
"""
import math

F = 16e6
CL_SPEC = 10e-12
ESR_MAX = 60.0            # ohm, 3225 16 MHz worst case (typ. 40-80 ohm max in datasheets)
C0 = 2.0e-12              # shunt capacitance, typ. 1.5-3 pF
CM = 4e-15                # motional capacitance, typ. 3-6 fF for 3225 16 MHz
GM_OSC = 25e-3            # STM32F405 HSE oscillator transconductance at startup (min), A/V
w = 2 * math.pi * F

print("gm_crit and gain margin (worst-case ESR {:.0f} ohm):".format(ESR_MAX))
for cl in (10e-12, 12.5e-12):
    gmc = 4 * ESR_MAX * w ** 2 * (C0 + cl) ** 2
    print(f"  CL {cl * 1e12:4.1f} pF: gm_crit {gmc * 1e3:.3f} mA/V, gain margin {GM_OSC / gmc:5.1f} (need >= 5)")

print("\nLoad caps C30 = C31 = C, stray Cs (pin + trace) 3-5 pF -> CL and pulling vs. CL_spec 10 pF:")
for c in (10e-12, 12e-12, 15e-12):
    row = []
    for cs in (3e-12, 4e-12, 5e-12):
        cl = c / 2 + cs
        ppm = CM / 2 * (1 / (C0 + cl) - 1 / (C0 + CL_SPEC)) * 1e6
        row.append(f"Cs {cs * 1e12:.0f} pF: CL {cl * 1e12:4.1f} pF, {ppm:+6.1f} ppm")
    print(f"  C = {c * 1e12:4.1f} pF | " + " | ".join(row))
print("\nInterface tolerance: USB FS +/-2500 ppm, CAN ~ +/-5000 ppm (bit-timing), UART ~ +/-20000 ppm.")
