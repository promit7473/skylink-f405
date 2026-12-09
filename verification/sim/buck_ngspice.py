"""TR-003 (part 1): LMR33630B 5 V buck power stage — switching simulation in ngspice.

Synchronous buck at 1.4 MHz, steady-state duty from the loss-corrected conversion ratio, real parts:
  L1  SRP5030T-2R2M 2.2 uH, DCR 21 mohm
  Cout 2 x 22 uF 16 V X5R 1206 derated to 14 uF each at 5 V bias (ESR 3 mohm, ESL 0.4 nH) + C8 10 uF 0603 -> 5 uF at 5 V
  Switch Rds_on HS 75 mohm / LS 55 mohm (LMR33630 class), 3 A load
Measures inductor ripple and peak current, output ripple; the loop (load step) is a bench test because TI's
internal compensation is not published (TR-003 part 2, scope).
Run: python3 buck_ngspice.py   (ngspice 44 in ~/opt/ngspice/bin)
"""
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "evidence", "TR-003_buck")
NGSPICE = os.path.expanduser("~/opt/ngspice/bin/ngspice")
os.makedirs(OUT, exist_ok=True)

FSW, VOUT, IOUT = 1.4e6, 5.016, 3.0
RHS, RLS, DCR = 0.075, 0.055, 0.021


def deck(vin):
    # loss-corrected duty: D = (Vout + I*(RLS + DCR)) / (Vin - I*(RHS - RLS))
    d = (VOUT + IOUT * (RLS + DCR)) / (vin - IOUT * (RHS - RLS))
    per = 1 / FSW
    return f"""* LMR33630B power stage, Vin={vin} V
.param per={per} ton={d * per}
VIN vin 0 DC {vin}
VG g 0 PULSE(0 1 0 2n 2n {{ton}} {{per}})
SHS vin sw g 0 SWH
SLS sw 0 0 g SWL
.model SWH SW(Ron={RHS} Roff=1e6 Vt=0.5 Vh=0)
.model SWL SW(Ron={RLS} Roff=1e6 Vt=-0.5 Vh=0)
L1 sw n1 2.2u IC={IOUT}
RL n1 out {DCR}
C6 out c6 14u IC={VOUT}
R6 c6 c6l 3m
L6 c6l 0 0.4n
C7 out c7 14u IC={VOUT}
R7 c7 c7l 3m
L7 c7l 0 0.4n
C8 out c8 5u IC={VOUT}
R8 c8 0 5m
RLOAD out 0 {VOUT / IOUT}
.tran 2n 300u 250u UIC
.control
run
meas tran il_pp PP i(L1) from=280u to=300u
meas tran il_max MAX i(L1) from=280u to=300u
meas tran vout_pp PP v(out) from=280u to=300u
meas tran vout_avg AVG v(out) from=280u to=300u
wrdata {os.path.join(OUT, f'wave_{vin:g}V.txt')} v(out) i(L1) v(sw)
quit
.endc
.end
"""


def main():
    lines = ["LMR33630B 5 V / 3 A power stage (ngspice 44.2), steady state after 250 us",
             "Vin [V]  duty   IL p-p [A]  IL peak [A]  Vout avg [V]  Vout ripple [mVpp]"]
    for vin in (7.0, 11.1, 16.8, 25.2):
        p = os.path.join(OUT, f"buck_{vin:g}V.cir")
        open(p, "w").write(deck(vin))
        r = subprocess.run([NGSPICE, "-b", p], capture_output=True, text=True)
        g = lambda k: float(re.search(rf"{k}\s*=\s*([-\d.eE+]+)", r.stdout).group(1))
        d = (VOUT + IOUT * (RLS + DCR)) / (vin - IOUT * (RHS - RLS))
        lines.append(f"{vin:6.1f}  {d:5.3f}   {g('il_pp'):8.3f}   {g('il_max'):9.3f}    {g('vout_avg'):9.3f}     {g('vout_pp') * 1e3:8.2f}")
        open(os.path.join(OUT, f"buck_{vin:g}V.log"), "w").write(r.stdout + r.stderr)
    txt = "\n".join(lines)
    open(os.path.join(OUT, "summary.txt"), "w").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
