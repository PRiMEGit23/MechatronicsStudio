"""Quick workbench self-test: python tests/test_workbench.py  (skips tools that are not installed)."""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from workbench.registry import build_workbench_tools

root = Path(tempfile.mkdtemp(prefix="wbtest_"))
T = {t.name: t for t in build_workbench_tools(lambda: root)}

def show(name, r):
    status = "OK " if r.get("ok", True) else ("SKIP" if "install" in r else "FAIL")
    print(f"[{status}] {name}: {json.dumps(r)[:160]}")

show("systems_calc", T["systems_calc"].fn(args="awg --current 5 --length 1 --voltage 24"))
show("material_compare", T["material_compare"].fn(names=["pla", "petg", "pa-cf"]))
show("spice_run", T["spice_run"].fn(netlist="V1 in 0 PULSE(0 5 0 1n 1n 10m 20m)\nR1 in out 1k\nC1 out 0 1u\n"
                                       ".tran 10u 10m\n.meas tran vfinal FIND v(out) AT=9m", name="rc"))
show("kicad_board_outline", T["kicad_board_outline"].fn(path="pcb/test.kicad_pcb", width_mm=80, height_mm=60))
show("pio_new", T["pio_new"].fn(project_dir="firmware", target="esp32-s3"))
show("pio_build", T["pio_build"].fn(project_dir="firmware"))
show("netlist_check", T["netlist_check"].fn(csv_text="net,ref,pin\nVMOT,J1,1\nVMOT,F1,1\nGND,J1,2\nGND,U1,4\n"))
print("workdir:", root)
