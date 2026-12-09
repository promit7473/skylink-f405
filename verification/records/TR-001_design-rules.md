# TR-001: Design rules — ERC, DRC, schematic parity

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Board | Rev B, `RevB/stm32_fc_revb.kicad_pcb` sha256 `15b281b97911d6ba` |
| Criterion | ERC 0 errors; DRC 0 errors, 0 unconnected; 0 schematic-parity issues |
| Tool | 9.0.9 `kicad-cli sch erc`, `kicad-cli pcb drc --schematic-parity --severity-all` |
| Rules | 0.127 mm signal clearance, 0.15 mm USB / 3V3 classes, 0.2 mm power class, 0.1 mm min track, 0.45/0.2 mm min via, 0.3 mm edge, 0.25 mm hole-to-hole |
| Raw outputs | `../evidence/TR-001_erc.json`, `../evidence/TR-001_drc.json` |
| Result | ERC 0 violations. DRC 0 errors, 0 unconnected, 0 parity; 31 warnings, all "footprint differs from library" (cosmetic: labels repositioned) |
| Verdict | **PASS** |
| Notes | Re-run after every board change (gate). Fab package `fab/RevB` generated from this exact board. |
