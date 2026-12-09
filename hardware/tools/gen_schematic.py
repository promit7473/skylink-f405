"""Generates the Rev B multi-sheet KiCad 9 schematic from the netlist in design.py.

Every pin of every part must be assigned a net or listed as no-connect; the
generator refuses to write anything otherwise. Connections are made with
global labels placed on pin endpoints, so the drawing is wire-free but exact.
"""
import math
import os
import sys
import uuid as _uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kisexp as k  # noqa: E402

PROJ_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PROJECT = "stm32_fc_revc"
LOCAL_LIBS = {"FC_RevC": os.path.join(PROJ_DIR, "FC_RevC.kicad_sym")}
GRID = 1.27


def uid(*parts):
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, "fc-revc/" + "/".join(parts)))


def snap(v):
    return round(round(v / GRID) * GRID, 4)


class Part:
    def __init__(self, ref, lib_id, value, footprint=None, nets=None, nc=(), rot=0, props=None, dnp=False):
        self.ref, self.lib_id, self.value = ref, lib_id, value
        self.footprint = footprint
        self.nets = dict(nets or {})
        self.nc = list(nc)
        self.rot = rot
        self.props = props or {}
        self.dnp = dnp
        lib, name = lib_id.split(":")
        self.sym = k.flatten(LOCAL_LIBS.get(lib, lib), name)
        if self.footprint is None:
            self.footprint = k.prop(self.sym, "Footprint")[2]
        if not self.footprint and not ref.startswith("#"):
            raise SystemExit(f"{ref} ({lib_id}): no footprint assigned")
        self.pins = k.pins(self.sym)
        self.resolve()

    def resolve(self):
        by_num = {p[0]: p for p in self.pins}
        assigned = {}
        for key, net in list(self.nets.items()) + [(n, None) for n in self.nc]:
            key = str(key)
            if key in by_num:
                targets = [key]
            else:
                targets = [p[0] for p in self.pins if p[1] == key]
            if not targets:
                raise SystemExit(f"{self.ref}: no pin '{key}' in {self.lib_id}")
            for t in targets:
                if t in assigned and assigned[t] != net:
                    raise SystemExit(f"{self.ref}: pin {t} assigned twice ({assigned[t]} / {net})")
                assigned[t] = net
        missing = [f"{p[0]}:{p[1]}" for p in self.pins if p[0] not in assigned]
        if missing:
            raise SystemExit(f"{self.ref} ({self.lib_id}): unassigned pins {missing}")
        self.assigned = assigned

    # geometry -----------------------------------------------------------
    def xform(self, x, y):
        sx, sy = x, -y
        for _ in range(self.rot // 90):
            sx, sy = sy, -sx
        return sx, sy

    def pin_points(self):
        """[(num, dx, dy, angle)] relative to symbol origin in sheet coords; one entry per unique location."""
        out = []
        for num, name, x, y, ang, length, et, unit in self.pins:
            dx, dy = self.xform(x, y)
            out.append((num, dx, dy, (ang + self.rot) % 360))
        return out

    def body_box(self):
        xs, ys = [], []

        def add(x, y):
            sx, sy = self.xform(x, y)
            xs.append(sx)
            ys.append(sy)
        for sub in k.find(self.sym, "symbol"):
            for r in k.find(sub, "rectangle"):
                add(float(k.first(r, "start")[1]), float(k.first(r, "start")[2]))
                add(float(k.first(r, "end")[1]), float(k.first(r, "end")[2]))
            for pl in k.find(sub, "polyline") + k.find(sub, "arc") + k.find(sub, "bezier"):
                pts = k.first(pl, "pts")
                for xy in (k.find(pts, "xy") if pts else []):
                    add(float(xy[1]), float(xy[2]))
                for key in ("start", "mid", "end"):
                    e = k.first(pl, key)
                    if e:
                        add(float(e[1]), float(e[2]))
            for c in k.find(sub, "circle"):
                cx, cy = float(k.first(c, "center")[1]), float(k.first(c, "center")[2])
                r = float(k.first(c, "radius")[1])
                add(cx - r, cy - r)
                add(cx + r, cy + r)
        for _, dx, dy, _ in self.pin_points():
            xs.append(dx)
            ys.append(dy)
        if not xs:
            xs, ys = [-1.27, 1.27], [-1.27, 1.27]
        return min(xs), min(ys), max(xs), max(ys)


def label_len(name):
    return 1.05 * len(name) + 3.0


class Sheet:
    def __init__(self, name, fname, title, blocks):
        self.name, self.fname, self.title, self.blocks = name, fname, title, blocks
        self.uuid = uid("sheet", fname)


def layout(sheet):
    """Assign positions: blocks flow left-to-right in rows; parts inside a block flow in rows too."""
    placed = []  # (part, x, y)
    texts = []
    page_w = 0
    x0, y0 = 15.0, 22.0
    max_w = 380.0
    bx, by, row_h = x0, y0, 0.0
    for btitle, parts in sheet.blocks:
        # measure parts
        metrics = []
        for p in parts:
            minx, miny, maxx, maxy = p.body_box()
            lpad = rpad = tpad = bpad = 0.0
            for num, dx, dy, ang in p.pin_points():
                net = p.assigned[num]
                ln = label_len(net) if net else 2.0
                if ang == 0:
                    lpad = max(lpad, ln)
                elif ang == 180:
                    rpad = max(rpad, ln)
                elif ang == 90:
                    bpad = max(bpad, ln)
                else:
                    tpad = max(tpad, ln)
            w = max((maxx - minx) + lpad + rpad + 6, 1.0 * max(len(p.value), len(p.ref)) + 6)
            h = (maxy - miny) + tpad + bpad + 9
            metrics.append((p, minx, miny, maxx, maxy, lpad, rpad, tpad, bpad, w, h))
        bw = min(max(sum(m[9] for m in metrics), 60), max_w)
        # simple row packing inside block
        rows, cur, cw = [], [], 0
        for m in metrics:
            if cur and cw + m[9] > bw:
                rows.append(cur)
                cur, cw = [], 0
            cur.append(m)
            cw += m[9]
        rows.append(cur)
        bw = max(sum(m[9] for m in r) for r in rows)
        bh = sum(max(m[10] for m in r) for r in rows) + 8
        if bx + bw > x0 + max_w and bx > x0:
            bx, by, row_h = x0, by + row_h + 10, 0.0
        texts.append((btitle, bx, by, bw, bh))
        cy = by + 8
        for r in rows:
            cx = bx
            rh = max(m[10] for m in r)
            for (p, minx, miny, maxx, maxy, lpad, rpad, tpad, bpad, w, h) in r:
                ox = snap(cx + 3 + lpad - minx)
                oy = snap(cy + 4.5 + tpad - miny)
                placed.append((p, ox, oy))
                cx += w
            cy += rh
        page_w = max(page_w, bx + bw)
        bx += bw + 10
        row_h = max(row_h, bh)
    page_h = by + row_h + 15
    return placed, texts, page_w + 15, page_h


def paper_for(w, h):
    for name, pw, ph in (("A4", 297, 210), ("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841)):
        if w <= pw and h <= ph:
            return name
    return "A0"


def fmt(v):
    return f"{v:.4f}".rstrip("0").rstrip(".")


def eff(justify=None, hide=False, size=1.27):
    j = f" (justify {justify})" if justify else ""
    h = " (hide yes)" if hide else ""
    return f"(effects (font (size {size} {size})){j}{h})"


def no_bom(ref):
    """board-only items: mounting holes, test points, solder jumpers, Tag-Connect pads, battery pads"""
    return ref.rstrip("0123456789") in ("H", "TP", "JP") or ref in ("J10", "J20", "J21")


def sheet_text(sheet, root_uuid, design_meta):
    placed, texts, w, h = layout(sheet)
    paper = paper_for(w, h)
    lib_syms = {}
    body = []
    path = f"/{root_uuid}/{sheet.uuid}"
    for title, bx, by, bw, bh in texts:
        body.append(f'\t(rectangle (start {fmt(bx)} {fmt(by)}) (end {fmt(bx + bw)} {fmt(by + bh)}) '
                    f'(stroke (width 0.254) (type dash) (color 120 120 120 1)) (fill (type none)) (uuid "{uid(sheet.fname, "box", title)}"))')
        body.append(f'\t(text {k.q(title)} (exclude_from_sim no) (at {fmt(bx + 2)} {fmt(by + 4)} 0) '
                    f'(effects (font (size 2.2 2.2) (thickness 0.44) bold) (justify left)) (uuid "{uid(sheet.fname, "title", title)}"))')
    for p, ox, oy in placed:
        lib_syms[p.lib_id] = p
        minx, miny, maxx, maxy = p.body_box()
        angs = {a for _, _, _, a in p.pin_points()}
        if 90 not in angs:            # nothing below the body: value goes underneath
            vpos = (ox + minx, oy + maxy + 2.2)
        elif 270 not in angs:         # pins below, none above: stack value under the reference
            vpos, miny = (ox + minx, oy + miny - 1.6), miny - 1.9
        else:                         # pins on both: put the value at the top-right corner
            vpos = (ox + maxx + 1.0, oy + miny - 1.6)
        props = [("Reference", p.ref, ox + minx, oy + miny - 1.6, "left", False),
                 ("Value", p.value, vpos[0], vpos[1], "left", False),
                 ("Footprint", p.footprint, ox, oy, None, True),
                 ("Datasheet", (k.prop(p.sym, "Datasheet") or [0, 0, "~"])[2] or "~", ox, oy, None, True),
                 ("Description", (k.prop(p.sym, "Description") or [0, 0, ""])[2], ox, oy, None, True)]
        for kk, vv in p.props.items():
            props.append((kk, vv, ox, oy, None, True))
        fang = 90 if p.rot in (90, 270) else 0
        ptxt = "\n".join(f'\t\t(property {k.q(n)} {k.q(v)} (at {fmt(x)} {fmt(y)} {fang}) {eff(j, hid)})'
                         for n, v, x, y, j, hid in props)
        pins_txt = "\n".join(f'\t\t(pin {k.q(num)} (uuid "{uid(sheet.fname, p.ref, "pin", num)}"))'
                             for num in dict.fromkeys(pp[0] for pp in p.pins))
        body.append(
            f'\t(symbol (lib_id {k.q(p.lib_id)}) (at {fmt(ox)} {fmt(oy)} {p.rot}) (unit 1)\n'
            f'\t\t(exclude_from_sim no) (in_bom {"no" if no_bom(p.ref) else "yes"}) (on_board yes) (dnp {"yes" if p.dnp else "no"})\n'
            f'\t\t(uuid "{uid(sheet.fname, p.ref)}")\n{ptxt}\n{pins_txt}\n'
            f'\t\t(instances (project {k.q(PROJECT)} (path {k.q(path)} (reference {k.q(p.ref)}) (unit 1))))\n\t)')
        seen = set()
        for num, dx, dy, ang in p.pin_points():
            px, py = snap(ox + dx), snap(oy + dy)
            if (px, py) in seen:
                continue
            seen.add((px, py))
            net = p.assigned[num]
            if net is None:
                body.append(f'\t(no_connect (at {fmt(px)} {fmt(py)}) (uuid "{uid(sheet.fname, p.ref, "nc", num)}"))')
                continue
            la = {0: 180, 180: 0, 90: 270, 270: 90}[ang]
            just = "left" if la in (0, 90) else "right"
            body.append(
                f'\t(global_label {k.q(net)} (shape passive) (at {fmt(px)} {fmt(py)} {la}) (fields_autoplaced yes) '
                f'{eff(just)} (uuid "{uid(sheet.fname, p.ref, "lbl", num)}")\n'
                f'\t\t(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {fmt(px)} {fmt(py)} 0) {eff(just, True)}))')
    libs = []
    for lib_id, p in lib_syms.items():
        s = [k.Sym("symbol"), lib_id] + p.sym[2:]
        libs.append(k.dump(s, 1))
    tb = (f'\t(title_block (title {k.q(sheet.title)}) (date "{design_meta["date"]}") (rev "B") '
          f'(company {k.q(design_meta["company"])}) (comment 1 {k.q(design_meta["comment"])}))')
    return (f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") '
            f'(uuid "{sheet.uuid}") (paper "{paper}")\n{tb}\n\t(lib_symbols\n' + "\n".join("\t" + l for l in libs)
            + "\n\t)\n" + "\n".join(body) + "\n)\n")


def root_text(sheets, root_uuid, meta, notes):
    body = []
    x = 20.0
    for i, s in enumerate(sheets):
        sw, sh = 60.96, 30.48
        body.append(
            f'\t(sheet (at {fmt(x)} 40.64) (size {sw} {sh}) (fields_autoplaced yes) '
            f'(stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000)) (uuid "{s.uuid}")\n'
            f'\t\t(property "Sheetname" {k.q(s.name)} (at {fmt(x)} 39.9284 0) {eff("left bottom")})\n'
            f'\t\t(property "Sheetfile" {k.q(s.fname)} (at {fmt(x)} {fmt(40.64 + sh + 0.6)} 0) {eff("left top")})\n'
            f'\t\t(instances (project {k.q(PROJECT)} (path "/{root_uuid}" (page "{i + 2}"))))\n\t)')
        x += sw + 12.7
    body.append(f'\t(text {k.q(notes)} (exclude_from_sim no) (at 20.32 88.9 0) '
                f'(effects (font (size 1.8 1.8)) (justify left top)) (uuid "{uid("root", "notes")}"))')
    tb = (f'\t(title_block (title {k.q(meta["title"])}) (date "{meta["date"]}") (rev "B") '
          f'(company {k.q(meta["company"])}) (comment 1 {k.q(meta["comment"])}))')
    return (f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") '
            f'(uuid "{root_uuid}") (paper "A3")\n{tb}\n\t(lib_symbols)\n' + "\n".join(body)
            + '\n\t(sheet_instances (path "/" (page "1")))\n)\n')


def write_project(sheets, meta, notes, only=None):
    root_uuid = uid("root")
    os.makedirs(PROJ_DIR, exist_ok=True)
    pro = os.path.join(PROJ_DIR, PROJECT + ".kicad_pro")
    if not os.path.exists(pro):
        import json
        json.dump({"meta": {"filename": PROJECT + ".kicad_pro", "version": 1},
                   "sheets": [[root_uuid, "Root"]] + [[s.uuid, s.name] for s in sheets]},
                  open(pro, "w"), indent=2)
    for name, body in (("sym-lib-table", '(sym_lib_table\n  (version 7)\n  (lib (name "FC_RevC")(type "KiCad")(uri "${KIPRJMOD}/FC_RevC.kicad_sym")(options "")(descr "Rev C custom symbols"))\n)\n'),
                       ("fp-lib-table", '(fp_lib_table\n  (version 7)\n  (lib (name "FC_RevC")(type "KiCad")(uri "${KIPRJMOD}/FC_RevC.pretty")(options "")(descr "Rev C custom footprints"))\n)\n')):
        open(os.path.join(PROJ_DIR, name), "w").write(body)
    os.makedirs(os.path.join(PROJ_DIR, "FC_RevC.pretty"), exist_ok=True)
    for s in sheets:
        if only and s.fname not in only:
            continue
        open(os.path.join(PROJ_DIR, s.fname), "w", encoding="utf-8").write(sheet_text(s, root_uuid, meta))
    open(os.path.join(PROJ_DIR, PROJECT + ".kicad_sch"), "w", encoding="utf-8").write(root_text(sheets, root_uuid, meta, notes))
