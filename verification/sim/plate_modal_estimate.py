"""TR-002: first-order estimate of the Rev B board's first bending mode vs. F450 motor/prop excitation.

Model: square Kirchhoff plate point-supported at the 4 M3 holes (48 mm pattern), component mass smeared over the board.
Fundamental: f1 = lambda2 / (2*pi*a^2) * sqrt(D / (rho*h)),  D = E h^3 / (12 (1 - nu^2)).
lambda2 = 7.12 for a square plate supported at its four corners (Leissa, "Vibration of Plates", NASA SP-160, 1969).
This is a screening estimate; TR-004 (CalculiX FEA) and TR-1xx (in-flight gyro FFT) are the real tests.
Run: python3 plate_modal_estimate.py
"""
import math

E, NU, RHO = 22e9, 0.15, 1850.0          # FR-4 flexural modulus (Pa), Poisson, density (kg/m^3)
H = 1.6e-3                               # 6-layer, 1.6 mm
SIDE, PITCH = 55e-3, 48e-3               # board edge, hole pattern (support span)
PARTS_G = 8.0                            # populated-board component mass estimate (g): ESP32 module, SD, IMUs, ICs, GH
LAMBDA2 = 7.12

D = E * H ** 3 / (12 * (1 - NU ** 2))
for parts in (PARTS_G * 0.5, PARTS_G, PARTS_G * 1.5):
    mass_area = RHO * H + parts / 1000 / SIDE ** 2
    f1 = LAMBDA2 / (2 * math.pi * PITCH ** 2) * math.sqrt(D / mass_area)
    print(f"parts {parts:4.1f} g -> plate mass {mass_area * SIDE ** 2 * 1000:4.1f} g total, f1 = {f1:5.0f} Hz")

print("\nF450 excitation (2-blade props): motor KV x V x throttle x 0.85 load factor")
for kv, cells in ((920, 3), (920, 4), (1000, 3)):
    v = cells * 3.8
    for thr in (0.5, 0.8):
        rpm = kv * v * thr * 0.85
        f_rot = rpm / 60
        print(f"  KV{kv} {cells}S thr {thr:.0%}: rotor {f_rot:5.0f} Hz, blade-pass {2 * f_rot:5.0f} Hz, "
              f"2x blade-pass {4 * f_rot:5.0f} Hz")
