"""Engine side of the Sim prep panel (ANSA-style pre-processing): mesh a part, check and repair the
mesh, add connections, boundary conditions and load cases, write solver decks, solve, morph.
Mixed into Engine; draws on workbench.preproc."""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
import traceback
from pathlib import Path

from workbench import preproc as P

KINDS = list(P.MESH_KINDS)


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _vec(text: str, n: int = 3) -> list[float]:
    v = [float(x) for x in str(text).replace(",", " ").split()]
    if len(v) != n:
        raise ValueError(f"give {n} numbers")
    return v


class PrepExt:
    def prep_init(self):
        self.s.setdefault("prep", {"kind": "solid_tet10", "size": 0.0, "min_size": 0.0, "curvature": 12, "optimise": "yes",
                                   "material": "steel", "thickness": 2.0,
                                   "aspect": P.DEFAULT_LIMITS["aspect"], "min_angle": P.DEFAULT_LIMITS["min_angle"],
                                   "max_angle": P.DEFAULT_LIMITS["max_angle"], "skew": P.DEFAULT_LIMITS["skew"],
                                   "warp": P.DEFAULT_LIMITS["warp"], "jacobian": P.DEFAULT_LIMITS["jacobian"],
                                   "gamma": P.DEFAULT_LIMITS["gamma"],
                                   "bc_on": "x_min", "bc_fix": "all",
                                   "load_on": "x_max", "load_type": "force", "load_value": "0 0 -100", "load_case": "Case 1",
                                   "conn_type": "bolt", "conn_a": "", "conn_b": "", "conn_size": 6.0, "conn_friction": 0.2,
                                   "morph_on": "x_max", "morph_move": "5 0 0", "morph_fixed": "x_min", "morph_radius": 0.0})
        self.s.setdefault("prep_model", {"bcs": [], "loads": [], "connections": []})
        self.s.setdefault("prep_runs", [])
        self.prep_status = ("Ready", "Pick a part, choose the mesh, press Mesh.")
        self.prep_mesh: P.Mesh | None = None
        self.prep_quality: dict | None = None
        self.prep_results: list[dict] = []
        self.prep_dir: Path | None = None
        mf = self.s.get("prep_mesh_file")
        if mf and Path(mf).exists():
            try:
                self.prep_mesh = P.Mesh.from_json(json.loads(Path(mf).read_text()))
                self.prep_dir = Path(mf).parent
            except Exception:
                self.prep_mesh = None

    # ------------------------------------------------------------------ panel
    def write_prep(self):
        c = self.s["prep"]
        st = self.prep_status
        rows = [("/status/state", st[0]), ("/status/message", st[1])]
        rows += [(f"/prep/{k}", float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)) for k, v in c.items()]
        rows += self.rows("/bodies", [{"name": b} for b in self.bodies], ["name"], "name")
        m = self.prep_mesh
        if m:
            counts = ", ".join(f"{n} {t}" for t, n in m.counts().items())
            rows += [("/mesh/summary", f"{len(m.nodes)} nodes, {counts}, size {m.size:.2g} mm" + (f". {m.note}" if m.note else "")),
                     ("/mesh/source", Path(m.source).name if m.source else "")]
        q = self.prep_quality
        if q:
            rows += [("/quality/summary", f"{q['failed']} of {q['elements']} elements fail ({q['failed_pct']} %)")]
            rows += self.rows("/qsummary", [{"metric": k.replace("_", " "), "min": round(v["min"], 3), "mean": round(v["mean"], 3),
                                             "max": round(v["max"], 3), "limit": q["limits"].get(k, "")} for k, v in q["summary"].items()],
                              ["metric", "min", "mean", "max", "limit"])
            rows += self.rows("/qreasons", [{"reason": k, "count": n} for k, n in sorted(q["by_reason"].items(), key=lambda x: -x[1])],
                              ["reason", "count"])
            rows += self.rows("/worst", q["worst"], ["element", "type", "why", "at"], "element")
        md = self.s["prep_model"]
        rows += self.rows("/bcs", [{"i": i, "on": P.describe_selector(b["on"]), "fix": b["fix"], "nodes": b.get("nodes", "")}
                                   for i, b in enumerate(md["bcs"])], ["on", "fix", "nodes"], "i")
        rows += self.rows("/loads", [{"i": i, "case": l.get("case", "Case 1"), "type": l["type"], "on": P.describe_selector(l["on"]),
                                      "value": " ".join(f"{x:g}" for x in l["value"]) if isinstance(l["value"], list) else f"{l['value']:g}"}
                                     for i, l in enumerate(md["loads"])], ["case", "type", "on", "value"], "i")
        rows += self.rows("/connections", [{"i": i, "type": x["type"], "name": x.get("name", ""), "detail": x.get("detail", "")}
                                           for i, x in enumerate(md["connections"])], ["type", "name", "detail"], "i")
        rows += self.rows("/results", self.prep_results, ["case", "max_displacement_mm", "max_von_mises_mpa", "safety_factor"], "case")
        rows += self.rows("/decks", self.s["prep_runs"][-30:], ["file", "format", "when"], "file")
        rows += self.rows("/kinds", [{"id": k, "label": v} for k, v in P.MESH_KINDS.items()], ["label"], "id")
        self.panel("prep", rows)
        body = self.s.get("prep_body")
        self.pre("prep-mesh", [("file.export", {"path": "grant:bridge/outbox/prep.step", "format": "step", "bodies": [body]})] if body else [])
        glb = self.bridge / "results" / "prep-mesh.glb"
        self.pre("prep-show", [("file.insert_mesh", {"path": "grant:bridge/results/prep-mesh.glb", "name": "Mesh " + (body or ""),
                                                     "up": "z"})] if glb.exists() else [])
        self.pre("prep-clear", [("component.delete", {"component": c}) for c in self.s.get("prep_shown", [])])
        for e in ("prep-bc-face", "prep-load-face", "prep-conn-pick", "prep-morph-face"):
            self.pre(e, [("selection.get", {})])

    def prep_set(self, path: str, key: str, value):
        if path.startswith("/prep/") and key in self.s["prep"]:
            old = self.s["prep"][key]
            self.s["prep"][key] = _f(value, old) if isinstance(old, (int, float)) and not isinstance(old, bool) else (value or "")

    def on_prep_pick(self, r, row, value):
        table = r.get("_table", "")
        if table == "/bodies":
            self.s["prep_body"] = row
            self.prep_status = ("Ready", f"{row}: set the mesh, then press Mesh.")
        elif table == "/kinds" and row in P.MESH_KINDS:
            self.s["prep"]["kind"] = row
        else:
            self.s.setdefault("prep_pick", {})[table] = row

    # ------------------------------------------------------------------ mesh
    def _limits(self):
        c = self.s["prep"]
        return {k: _f(c[k], P.DEFAULT_LIMITS[k]) for k in P.DEFAULT_LIMITS}

    def _prep_finish(self, m: P.Mesh, what: str):
        self.prep_mesh = m
        self.prep_quality = P.quality(m, self._limits())
        f = self.prep_dir / "mesh.json"
        f.write_text(json.dumps(m.to_json()))
        self.s["prep_mesh_file"] = str(f)
        P.mesh_glb(m, self.bridge / "results" / "prep-mesh.glb", P.quality_colour(self.prep_quality))
        q = self.prep_quality
        self.prep_status = ("Meshed" if not q["failed"] else "Check quality",
                            f"{what}: {len(m.elements)} elements, {q['failed']} fail the quality limits ({q['failed_pct']} %). "
                            "Show in model colours failed elements red.")

    def _bg(self, label: str, job):
        self.prep_status = ("Working", label + " …")

        def work():
            try:
                job()
            except Exception as e:
                from team_agent.bridge import log
                log("sim prep failed", traceback.format_exc())
                self.prep_status = ("Failed", str(e)[:400])
            with self.lock:
                self.write_all()
                self.save()
            if self.app:
                self.app.refresh()
        threading.Thread(target=work, daemon=True).start()

    def on_prep_mesh(self, r, row, value):
        step = self.bridge / "outbox" / "prep.step"
        if not self.s.get("prep_body"):
            self.prep_status = ("Needs a part", "Press Refresh parts, then pick the part to mesh.")
            return
        if not step.exists():
            self.prep_status = ("No geometry", "The part was not exported. Pick it again, then Mesh.")
            return
        proj = self.board.root if self.board.name else self.bridge / "results"
        wd = proj / "exports" / f"prep_{re.sub(r'[^A-Za-z0-9_-]+', '_', self.s['prep_body'])}"
        wd.mkdir(parents=True, exist_ok=True)
        shutil.move(str(step), str(wd / "part.step"))
        self.prep_dir = wd
        c = dict(self.s["prep"])

        def job():
            m = P.mesh(wd / "part.step", c["kind"], _f(c["size"]) or None, _f(c["min_size"]) or None, int(_f(c["curvature"], 12)),
                       str(c["optimise"]).lower() not in ("no", "0", "false"))
            self._prep_finish(m, P.MESH_KINDS[m.kind].split(" (")[0])
        self._bg(f"Meshing {self.s['prep_body']}", job)

    def on_prep_repair(self, r, row, value):
        m = self.prep_mesh
        if not m or not self.prep_dir:
            self.prep_status = ("No mesh", "Mesh a part first.")
            return
        c = dict(self.s["prep"])

        def job():
            size = m.size * 0.8
            m2 = P.mesh(self.prep_dir / "part.step", m.kind, size, size / 8, max(int(_f(c["curvature"], 12)), 16), True, smoothing=6)
            before = self.prep_quality["failed"] if self.prep_quality else 0
            self._prep_finish(m2, f"Repaired (was {before} failing)")
        self._bg("Remeshing with optimisation and smoothing", job)

    def on_prep_requality(self, r, row, value):
        if self.prep_mesh:
            self._prep_finish(self.prep_mesh, "Re-checked")

    def on_prep_show(self, r, row, value):
        for res in r.get("pre") or []:
            if res.get("ok") and isinstance(res.get("result"), dict):
                comp = res["result"].get("component_name") or res["result"].get("component")
                if comp:
                    self.s.setdefault("prep_shown", []).append(comp)
        self.prep_status = ("Shown", "The mesh is in the model (failed elements red); Remove mesh takes it out.")

    def on_prep_clear(self, r, row, value):
        self.s["prep_shown"] = []
        self.prep_status = ("Ready", "Mesh removed from the model.")

    # ------------------------------------------------------------------ picks from the model
    def _picked_selector(self, r):
        sel = self._pre_result(r, "selection.get") or {}
        items = [i for i in sel.get("items", []) if i.get("point")]
        if not items:
            return None
        it = items[0]
        surf = it.get("surface") or {}
        if surf.get("type") == "plane" and surf.get("normal"):
            return {"plane": it["point"], "normal": surf["normal"]}
        return {"point": it["point"], "radius": (self.prep_mesh.size * 2 if self.prep_mesh else 5.0)}

    def on_prep_bc_face(self, r, row, value):
        s = self._picked_selector(r)
        if not s:
            self.prep_status = ("Select a face", "Click a face of the part in the model, then Use selected face.")
            return
        self.s["prep"]["bc_on"] = json.dumps(s)
        self.on_prep_bc_add(r, row, value)

    def on_prep_load_face(self, r, row, value):
        s = self._picked_selector(r)
        if not s:
            self.prep_status = ("Select a face", "Click a face of the part in the model, then Use selected face.")
            return
        self.s["prep"]["load_on"] = json.dumps(s)
        self.on_prep_load_add(r, row, value)

    # ------------------------------------------------------------------ boundary conditions and loads
    def on_prep_bc_add(self, r, row, value):
        c = self.s["prep"]
        try:
            sel = P.parse_selector(c["bc_on"])
            n = len(P.select_nodes(self.prep_mesh, sel)) if self.prep_mesh else ""
        except Exception as e:
            self.prep_status = ("Not added", str(e))
            return
        self.s["prep_model"]["bcs"].append({"on": sel, "fix": c["bc_fix"], "nodes": n})
        self.prep_status = ("Added", f"Constraint on {P.describe_selector(sel)} ({n} nodes)." if n != "" else "Constraint added.")

    def on_prep_load_add(self, r, row, value):
        c = self.s["prep"]
        try:
            sel = P.parse_selector(c["load_on"])
            t = c["load_type"]
            v = _vec(c["load_value"]) if t in ("force", "gravity") else float(str(c["load_value"]).split()[0])
        except Exception as e:
            self.prep_status = ("Not added", f"{e}. Force and gravity take three numbers (N or mm/s²); pressure one (MPa).")
            return
        self.s["prep_model"]["loads"].append({"on": sel, "type": t, "value": v, "case": c["load_case"] or "Case 1"})
        self.prep_status = ("Added", f"{t} in {c['load_case']} on {P.describe_selector(sel)}.")

    def _del(self, key, table):
        pick = self.s.get("prep_pick", {}).get(table)
        lst = self.s["prep_model"][key]
        try:
            lst.pop(int(pick))
            self.s["prep_pick"].pop(table, None)
        except (TypeError, ValueError, IndexError):
            self.prep_status = ("Pick a row", "Select the row to delete first.")

    def on_prep_bc_del(self, r, row, value):
        self._del("bcs", "/bcs")

    def on_prep_load_del(self, r, row, value):
        self._del("loads", "/loads")

    def on_prep_conn_del(self, r, row, value):
        self._del("connections", "/connections")

    # ------------------------------------------------------------------ connections
    def on_prep_conn_pick(self, r, row, value):
        """Fill A, then B, from the selected point in the model."""
        sel = self._pre_result(r, "selection.get") or {}
        pts = [i["point"] for i in sel.get("items", []) if i.get("point")]
        if not pts:
            self.prep_status = ("Select a point", "Click a face where the connection goes, then Use selected point.")
            return
        c = self.s["prep"]
        txt = " ".join(f"{x:.3f}" for x in pts[0])
        if len(pts) >= 2:
            c["conn_a"], c["conn_b"] = txt, " ".join(f"{x:.3f}" for x in pts[1])
        elif not c["conn_a"] or c["conn_b"]:
            c["conn_a"], c["conn_b"] = txt, ""
        else:
            c["conn_b"] = txt

    def on_prep_conn_add(self, r, row, value):
        c = self.s["prep"]
        t = c["conn_type"]
        md = self.s["prep_model"]["connections"]
        try:
            if t == "spot":
                pts = [_vec(p) for p in str(c["conn_a"]).split(";") if p.strip()]
                x = {"type": "spot", "points": pts, "diameter": _f(c["conn_size"], 5), "name": f"Spot welds {len(md) + 1}",
                     "detail": f"{len(pts)} welds, Ø{_f(c['conn_size'], 5):g} mm"}
            elif t == "bolt":
                a, b = _vec(c["conn_a"]), _vec(c["conn_b"])
                x = {"type": "bolt", "head": a, "nut": b, "diameter": _f(c["conn_size"], 6), "name": f"Bolt {len(md) + 1}",
                     "detail": f"M{_f(c['conn_size'], 6):g} spider to spider"}
            else:
                a, b = P.parse_selector(c["conn_a"]), P.parse_selector(c["conn_b"])
                x = {"type": "contact", "master": a, "slave": b, "friction": _f(c["conn_friction"]), "name": f"Contact {len(md) + 1}",
                     "detail": f"{P.describe_selector(a)} ↔ {P.describe_selector(b)}, μ {_f(c['conn_friction']):g}"}
        except Exception as e:
            self.prep_status = ("Not added", f"{e}. Spot: points 'x y z; x y z'. Bolt: head point in A, nut point in B. "
                                             "Contact: a selector in A and B (x_min, box …, near …).")
            return
        md.append(x)
        self.prep_status = ("Added", x["name"] + ": " + x["detail"])

    # ------------------------------------------------------------------ decks, solve, morph
    def _model(self) -> P.Model:
        c, md = self.s["prep"], self.s["prep_model"]
        return P.Model(material=c["material"], thickness=_f(c["thickness"], 2), bcs=md["bcs"], loads=md["loads"],
                       connections=md["connections"], title=f"{self.s.get('prep_body', 'part')} (Mechatronics Studio)")

    def _deck(self, fmt):
        m = self.prep_mesh
        if not m or not self.prep_dir:
            self.prep_status = ("No mesh", "Mesh a part first.")
            return
        if not self.s["prep_model"]["bcs"]:
            self.prep_status = ("No constraints", "Add at least one constraint in Loads first.")
            return
        writer, ext = {"inp": (P.write_inp, "inp"), "bdf": (P.write_bdf, "bdf"), "k": (P.write_k, "k")}[fmt]
        path = self.prep_dir / f"{re.sub(r'[^A-Za-z0-9_-]+', '_', self.s.get('prep_body', 'model'))}.{ext}"
        info = writer(m, self._model(), path)
        self.s["prep_runs"].append({"file": str(path), "format": info["format"], "when": time.strftime("%Y-%m-%d %H:%M")})
        self.prep_status = ("Written", f"{info['format']}: {path}")

    def on_prep_inp(self, r, row, value):
        self._deck("inp")

    def on_prep_bdf(self, r, row, value):
        self._deck("bdf")

    def on_prep_k(self, r, row, value):
        self._deck("k")

    def on_prep_solve(self, r, row, value):
        if not self.prep_mesh or not self.s["prep_model"]["bcs"]:
            self.prep_status = ("Not ready", "Mesh a part and add constraints and loads first.")
            return
        model, m = self._model(), self.prep_mesh

        def job():
            res = P.solve(m, model, self.prep_dir / "solve")
            if not res.get("solved"):
                self.prep_status = ("Deck written", res.get("note", "") + f" Deck: {res['path']}")
                return
            self.prep_results = res["results"]
            worst = min((x["safety_factor"] or 1e9) for x in res["results"])
            self.prep_status = ("Solved", f"{len(res['results'])} load case(s); lowest safety factor {worst:g}. Deck and .frd in {self.prep_dir / 'solve'}.")
        self._bg("Solving with CalculiX", job)

    def on_prep_morph(self, r, row, value):
        m = self.prep_mesh
        if not m:
            self.prep_status = ("No mesh", "Mesh a part first.")
            return
        c = self.s["prep"]
        try:
            handle = {"on": P.parse_selector(c["morph_on"]), "move": _vec(c["morph_move"])}
            fixed = [P.parse_selector(c["morph_fixed"])] if str(c["morph_fixed"]).strip() else []
        except Exception as e:
            self.prep_status = ("Not morphed", str(e))
            return

        def job():
            m2 = P.morph(m, [handle], fixed, _f(c["morph_radius"]) or None)
            self._prep_finish(m2, "Morphed")
        self._bg("Morphing the mesh", job)

    def on_prep_morph_face(self, r, row, value):
        s = self._picked_selector(r)
        if not s:
            self.prep_status = ("Select a face", "Click the face to drag, then Use selected face.")
            return
        self.s["prep"]["morph_on"] = json.dumps(s)
