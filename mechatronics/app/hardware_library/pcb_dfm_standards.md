# PCB DFM Standards & KiCad Handoff

> Typical low-cost prototype fab capabilities (JLCPCB / PCBWay standard service, 2025–26).
> Always check the fab's current capability page before ordering; design to the "recommended"
> column, not the minimum.

## 1. Fab capabilities (2-layer / 4-layer standard)

| Parameter | Absolute min (typical) | **Recommended for this agent** |
|---|---|---|
| Trace width / spacing | 0.127 / 0.127 mm (5/5 mil); 0.09 mm on 4-layer | **0.20 / 0.20 mm** signals |
| Via drill / pad | 0.3 / 0.6 mm (0.2/0.45 on multilayer) | **0.4 / 0.8 mm** |
| Min PTH drill | 0.3 mm | 0.4 mm |
| Annular ring | 0.13 mm | 0.2 mm |
| Copper to board edge | 0.3 mm | **0.5 mm** (1 mm if V-scored) |
| Silkscreen line / text height | 0.15 mm / 1.0 mm | 0.15 mm / 1.2 mm |
| Solder-mask dam | 0.1 mm (color dependent) | 0.15 mm |
| Board thickness | 0.4–2.0 mm | **1.6 mm** |
| Copper weight | 1 oz outer (2 oz optional) | 1 oz signals; **2 oz** if motor currents > 3 A |
| Mounting holes | — | **M3: 3.2 mm NPTH/PTH, 6 mm keep-out pad** |

## 2. Trace width (IPC-2221, external, 10 °C rise) — use `systems_calc trace` for exact values

| Current | 1 oz | 2 oz |
|---|---|---|
| 0.5 A | 0.12 mm (use 0.2) | 0.06 mm (use 0.2) |
| 1 A | 0.30 mm | 0.15 mm (use 0.2) |
| 2 A | 0.78 mm | 0.39 mm |
| 3 A | 1.37 mm | 0.68 mm |
| 5 A | 2.77 mm | 1.38 mm |
| 6 A | 3.56 mm | 1.78 mm |
| 10 A | 7.2 mm (use pour) | 3.6 mm |
Internal layers need ~2.6× the width for the same rise. Prefer polygon pours for VMOT/GND.
Vias: ~1 A per 0.3 mm via (1 oz plating) — stitch ≥ 2 vias per amp on power transitions.

## 3. Clearance (IPC-2221B Table 6-1, external uncoated, sea level)
| Voltage (DC / peak) | Min spacing | Practical |
|---|---|---|
| 0–30 V | 0.10 mm | 0.2 mm |
| 31–50 V | 0.60 mm | 0.6–1.0 mm |
| 51–100 V | 0.60 mm | 1.0 mm |
| Mains (230 VAC) | Use IEC 62368-1 creepage: ≥ 2.5–3 mm functional, ≥ 6 mm reinforced | Avoid mains on hobby PCBs — use enclosed PSU modules |

## 4. Layout rules for motion-control carrier boards
- **Power tree**: input connector → fuse → reverse-polarity FET → TVS → bulk cap → VMOT pour → drivers; separate buck for 5 V; LDO/buck for 3.3 V.
- **Star/split ground**: motor return currents must not flow under MCU/encoder ground; single tie point near the input or solid ground plane with motor power partitioned on one side.
- Driver modules: ≥ 3 mm gap between sockets for heatsinks; orient for airflow; thermal vias under driver ICs (if chip-down).
- Decoupling: 100 nF per IC power pin within 2 mm; 10 µF per rail per board region.
- Encoder/SPI lines: route over continuous ground, < 150 mm on-board, series 22–33 Ω at source for long cables.
- CAN: 120 Ω termination with solder jumper; common-mode choke optional; TVS (e.g. PESD2CAN) at connector.
- Test points: every rail, GND, UART TX/RX, CAN H/L, E-stop sense. 1.0 mm pads labeled in silk.
- Connector keying and silkscreen pin-1 / signal names on every connector; polarity marks on caps/diodes.
- Fiducials (3×) if assembly service is used; keep SMD parts on one side for cheap PCBA.

## 5. KiCad handoff from Mechatronics Studio
1. In Mechatronics Studio, sketch the board outline on the enclosure mounting plane using the parameters `pcb_w`, `pcb_h`, `pcb_corner_r`, `pcb_hole_inset` (default 4 mm).
2. Export the outline as **DXF (mm, R12/R2000)** → KiCad **Edge.Cuts** via *File → Import → Graphics*, origin at mounting-hole 1, line width 0.1 mm.
3. Export the surrounding enclosure + connectors keep-out as **STEP** → place in KiCad 3D viewer / use as reference for connector positions and component height limits (`max_component_h`).
4. Mounting holes in KiCad: `MountingHole_3.2mm_M3_Pad` at the exact CAD coordinates (export a CSV of hole centers from `measure`).
5. After layout, export the board **STEP** from KiCad back into Mechatronics Studio and run an interference check against the enclosure.
6. Deliverables to fab: Gerbers + drill (Excellon), BOM CSV, CPL/position file, fab notes (1.6 mm, 1/2 oz, HASL-LF or ENIG, green/black mask).

## 6. Netlist CSV format used by this agent
```
net,ref,pin,pin_name,footprint,notes
VMOT,J1,1,+24V,Connector_AMASS:AMASS_XT30PW-M_1x02_P2.50mm_Horizontal,input
GND,J1,2,GND,Connector_AMASS:AMASS_XT30PW-M_1x02_P2.50mm_Horizontal,
VMOT,F1,1,,Fuse:Fuseholder_Blade_ATO_Littelfuse_FLR_178.6164,
```
