"""Engine additions for Mechatronics Studio's native panels: the mechanism generators (Calculate ›
Generate) and the circuit simulator view (Electronics › Circuit sim). Mixed into Engine."""
from __future__ import annotations

import json
import tempfile
import threading
import time
import traceback
from pathlib import Path

from workbench import circuits, generators, parts


def _vals_text(d: dict) -> str:
    return ", ".join(f"{k}={v:g}" if isinstance(v, (int, float)) else f"{k}={v}" for k, v in d.items())


def _parse_kv(text: str) -> dict:
    out = {}
    for part in (text or "").replace(";", ",").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            try:
                out[k.strip()] = float(v.strip())
            except ValueError:
                pass
    return out


class EngineExt:
    def ext_init(self):
        self.s.setdefault("gen", {"kind": "gear_pair", "values": _vals_text(generators.GENERATORS["gear_pair"]["inputs"])})
        self.s.setdefault("csim", {"template": "rc_step", "values": circuits.TEMPLATES["rc_step"]["values"], "netlist": ""})
        self.gen_result = {"summary": [], "warnings": []}
        self.gen_status = ("Ready", "Pick a mechanism, set its values, press Generate: it is built and put in the design.")
        self.csim_result = None
        self.csim_status = ("Ready", "Pick a circuit, set its values, press Run.")

    # ------------------------------------------------------------------ generators
    def gen_rows(self) -> list[tuple]:
        g = self.s["gen"]
        rows = [("/gen/kind", g["kind"]), ("/gen/values", g["values"]), ("/gen/state", self.gen_status[0]), ("/gen/message", self.gen_status[1])]
        rows += self.rows("/generators", [{"id": k, "label": v["label"], "inputs": ", ".join(v["inputs"])} for k, v in generators.GENERATORS.items()],
                          ["label", "inputs"], "id")
        rows += self.rows("/genres", [{"name": k, "value": v} for k, v in self.gen_result["summary"]], ["name", "value"])
        rows += self.rows("/genwarn", [{"message": w} for w in self.gen_result["warnings"]], ["message"])
        return rows

    def on_gen_pick(self, r, row, value):
        if row in generators.GENERATORS:
            self.s["gen"] = {"kind": row, "values": _vals_text(generators.GENERATORS[row]["inputs"])}
            self.gen_result = {"summary": [], "warnings": []}
            self.gen_status = ("Ready", f"{generators.GENERATORS[row]['label']}: check the values, then Generate.")

    def on_gen_preview(self, r, row, value):
        g = self.s["gen"]
        try:
            res = generators.generate(g["kind"], _parse_kv(g["values"]))
            self.gen_result = {"summary": res["summary"], "warnings": res["warnings"]}
            self.gen_status = ("Worked out", "Numbers below; Generate puts it in the design.")
        except Exception as e:
            self.gen_status = ("Not possible", str(e))

    def on_gen_run(self, r, row, value):
        g = dict(self.s["gen"])
        try:
            res = generators.generate(g["kind"], _parse_kv(g["values"]))
        except Exception as e:
            self.gen_status = ("Not possible", str(e))
            return
        self.gen_result = {"summary": res["summary"], "warnings": res["warnings"]}
        self.gen_status = ("Building", f"Building {res['part'].name} …")

        def work():
            try:
                cli = parts.solidcraft_cli()
                if not cli:
                    raise RuntimeError("solidcraft-cli was not found next to the app")
                out = self.bridge / "outbox" / f"gen-{int(time.time() * 1000)}.step"
                with tempfile.TemporaryDirectory() as td:
                    script = Path(td) / "gen.json"
                    script.write_text(json.dumps(res["part"].script()))
                    import subprocess
                    from workbench.common import NO_WINDOW
                    p = subprocess.run([cli, "run", str(script), "--out", str(out), "--quiet"], capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=240, **NO_WINDOW)
                    if p.returncode != 0 or not out.exists():
                        raise RuntimeError((p.stderr or p.stdout)[-400:])
                reply = self.app_run([{"command": "file.insert_step", "params": {"path": str(out), "name": res["part"].name, "link": False}}], 60)
                if reply is None:
                    self.gen_status = ("Built", f"Saved {out}; the app did not answer, so insert it with Insert › STEP.")
                elif reply and not reply[0].get("ok"):
                    self.gen_status = ("Not inserted", str(reply[0].get("error"))[:300])
                else:
                    self.gen_status = ("In the design", f"{res['part'].name} is in the design at the origin.")
            except Exception as e:
                from team_agent.bridge import log
                log("generator failed", traceback.format_exc())
                self.gen_status = ("Failed", str(e)[:300])
            self.write_all()
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ circuit sim
    def csim_rows(self) -> list[tuple]:
        c = self.s["csim"]
        rows = [("/csim/template", c["template"]), ("/csim/values", c["values"]), ("/csim/netlist", c.get("netlist", "")),
                ("/csim/state", self.csim_status[0]), ("/csim/message", self.csim_status[1])]
        rows += self.rows("/circuits", [{"id": k, "label": v["label"]} for k, v in circuits.TEMPLATES.items()], ["label"], "id")
        res = self.csim_result
        if res:
            names = list(res["series"])
            n = len(res["x"])
            step = max(1, n // 500)
            idx = list(range(0, n, step))
            rows += [("/plot/xlabel", res["xlabel"]), ("/plot/ylabel", res["ylabel"]), ("/plot/logx", 1 if res["log_x"] else 0),
                     ("/plot/names", "\t".join(names))]
            rows += [(f"/plot/x/{k}", float(res["x"][i])) for k, i in enumerate(idx)]
            for j, nm in enumerate(names):
                rows += [(f"/plot/y{j}/{k}", float(res["series"][nm][i])) for k, i in enumerate(idx)]
            rows += self.rows("/csimres", [{"name": k, "value": v} for k, v in res["summary"]], ["name", "value"])
        return rows

    def on_csim_pick(self, r, row, value):
        if row in circuits.TEMPLATES:
            self.s["csim"].update({"template": row, "values": circuits.TEMPLATES[row]["values"]})
            self.on_csim_run(r, row, value)

    def on_csim_run(self, r, row, value):
        c = self.s["csim"]
        try:
            self.csim_result = circuits.simulate(c["template"], c["values"])
            self.csim_status = ("Simulated", circuits.TEMPLATES[c["template"]]["label"])
        except Exception as e:
            self.csim_status = ("Not simulated", str(e))

    def on_csim_spice(self, r, row, value):
        c = self.s["csim"]
        path = Path(c.get("netlist") or "")
        if not path.is_file() and self.board.name:
            cands = sorted(self.board.root.rglob("*.cir")) + sorted(self.board.root.rglob("*.spice"))
            path = cands[0] if cands else path
        if not path.is_file():
            self.csim_status = ("No netlist", "Give a .cir/.spice netlist (KiCad: Simulator › Export netlist) in Netlist file.")
            return
        self.csim_status = ("Running", f"ngspice on {path.name} …")

        def work():
            try:
                self.csim_result = circuits.run_spice(path)
                self.csim_status = ("Simulated", f"ngspice: {path.name}")
            except Exception as e:
                self.csim_status = ("ngspice failed", str(e)[:400])
            self.write_all()
        threading.Thread(target=work, daemon=True).start()
