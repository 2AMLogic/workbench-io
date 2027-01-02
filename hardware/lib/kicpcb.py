"""Board writer for KiCad: places the footprints of a schematic netlist, then adds saved routing and ground vias.

Runs on pcbnew, the Python module of KiCad 10. Coordinates are mm with y down, as in a KiCad file.
"""
import json, math, os, re
from collections import Counter
from itertools import combinations
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
import pcbnew

PCB_LAYERS = {0: pcbnew.F_Cu, 1: pcbnew.B_Cu, 2: pcbnew.In1_Cu, 3: pcbnew.In2_Cu, 4: pcbnew.In3_Cu, 5: pcbnew.In4_Cu}


def parse(text):
    """Read an s-expression into lists."""
    toks = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+', text)

    def rd(i):
        out = []
        while toks[i] != ')':
            if toks[i] == '(':
                sub, i = rd(i + 1)
                out.append(sub)
            else:
                out.append(toks[i].strip('"'))
                i += 1
        return out, i + 1
    return rd(1)[0]


def field(item, key):
    """The value of the first (key value) in item."""
    for it in item:
        if isinstance(it, list) and it[0] == key:
            return it[1]
    return None


# Where KiCad installs its footprints on Linux and on a Mac
FOOTPRINTS = ("/usr/share/kicad/footprints", "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
OWN_FOOTPRINTS = {"workbench_io": str(Path(__file__).resolve().parent / "workbench_io.pretty")}


# Fiducials, the marks that an assembly machine's camera aligns to. Bare copper, mask opening and the distance from the
# centre that other copper and silkscreen keep, in mm. The distance is the mark's radius plus the clearance set in the footprint.
# The role goes into the Gerbers. KiCad's own 0.5 mm footprint calls its pad global, so the local one is ours.
GLOBAL_MARK = dict(footprint="Fiducial:Fiducial_1mm_Mask2mm", copper=1.0, opening=2.0, clear=1.1, role=pcbnew.PAD_PROP_FIDUCIAL_GLBL)
LOCAL_MARK = dict(footprint="workbench_io:Fiducial_Local_0.5mm_Mask1mm", copper=0.5, opening=1.0, clear=0.6, role=pcbnew.PAD_PROP_FIDUCIAL_LOCAL)
UNEVEN = 2.0                # the sides of the triangle differ by at least this much, so a turned board does not match
FLAT = 5.0                  # and each mark is at least this far from the line through the other two
CORNER = 15.0               # a global mark is at most this far from a corner of the board
PACKAGE_CORNER = 5.0        # and a local mark this far from a corner of its package


def write_footprint_table(path, libraries):
    """Check footprints against the libraries used for placement on this run."""
    rows = ["(fp_lib_table", "  (version 7)"]
    for name, directory in sorted(libraries.items()):
        rows.append(f'  (lib (name {json.dumps(name)})(type "KiCad")(uri {json.dumps(directory)})(options "")(descr ""))')
    path.write_text("\n".join(rows + [")", ""]), encoding="utf-8")


class Netlist:
    """KiCad netlist: every component with its footprint, schematic path and pin nets."""

    def __init__(self, path):
        root = parse(open(path, encoding="utf-8").read())
        self.comps = {}
        for c in [x for x in root if x[0] == "components"][0][1:]:
            sheet = [x for x in c if x[0] == "sheetpath"][0]
            fields = {}
            for f in [x for x in c if x[0] == "fields"]:
                for x in f[1:]:
                    if x[0] == "field" and len(x) > 2:
                        fields[x[1][1] if isinstance(x[1], list) else x[1]] = x[2] if len(x) > 2 else ""
            for x in c:
                if x[0] == "property" and isinstance(field(x, "name"), str):
                    fields[field(x, "name")] = field(x, "value") or ""
            self.comps[field(c, "ref")] = dict(ref=field(c, "ref"), value=field(c, "value"), footprint=field(c, "footprint"),
                                               path=field(sheet, "tstamps") + field(c, "tstamps"), pins={}, fields=fields)
        for n in [x for x in root if x[0] == "nets"][0][1:]:
            name = field(n, "name")
            for x in n:
                if x[0] == "node":
                    self.comps[field(x, "ref")]["pins"][field(x, "pin")] = name


class Rules:
    """Design rules, all in mm. project() writes them to the project file."""

    def __init__(self, layers=4, clearance=0.15, track=0.15, power=0.3, via_drill=0.3, via_dia=0.6,
                 edge=0.3, hole=0.25, hole_to_hole=0.25, pth=0.15):
        self.layers, self.clearance, self.track, self.power = layers, clearance, track, power
        self.via_drill, self.via_dia, self.edge, self.hole, self.hole_to_hole, self.pth = via_drill, via_dia, edge, hole, hole_to_hole, pth

    def project(self, name, power_nets):
        """The .kicad_pro file: design rules and net classes."""
        nc = {"clearance": self.clearance, "via_diameter": self.via_dia, "via_drill": self.via_drill, "microvia_diameter": 0.3,
              "microvia_drill": 0.1, "diff_pair_gap": 0.25, "diff_pair_width": 0.2, "diff_pair_via_gap": 0.25, "bus_width": 12,
              "wire_width": 6, "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
        return json.dumps({
            "board": {"design_settings": {
                "defaults": {"board_outline_line_width": 0.1, "copper_line_width": 0.2, "copper_text_size_h": 1.5,
                             "copper_text_size_v": 1.5, "copper_text_thickness": 0.3, "other_line_width": 0.15,
                             "silk_line_width": 0.15, "silk_text_size_h": 1.0, "silk_text_size_v": 1.0, "silk_text_thickness": 0.15},
                "diff_pair_dimensions": [], "drc_exclusions": [],
                "rules": {"min_clearance": self.clearance, "min_connection": 0.0, "min_copper_edge_clearance": self.edge,
                          "min_hole_clearance": self.hole, "min_hole_to_hole": self.hole_to_hole, "min_microvia_diameter": 0.2,
                          "min_microvia_drill": 0.1, "min_resolved_spokes": 2, "min_silk_clearance": 0.0, "min_text_height": 0.8,
                          "min_text_thickness": 0.08, "min_through_hole_diameter": self.via_drill, "min_track_width": self.track,
                          "min_via_annular_width": 0.12, "min_via_diameter": self.via_dia, "use_height_for_length_calcs": True},
                "track_widths": [0.0, self.track, self.power], "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": self.via_dia, "drill": self.via_drill}],
                "zones_allow_external_fillets": False}, "layer_presets": [], "viewports": []},
            "boards": [], "cvpcb": {"equivalence_files": []}, "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
            "meta": {"filename": f"{name}.kicad_pro", "version": 1},
            "net_settings": {"classes": [dict(name="Default", track_width=self.track, **nc), dict(name="Power", track_width=self.power, **nc)],
                             "meta": {"version": 4}, "netclass_assignments": {n: ["Power"] for n in power_nets},
                             "netclass_patterns": [{"netclass": "Power", "pattern": n} for n in power_nets]},
            "pcbnew": {"page_layout_descr_file": ""}, "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
            "sheets": [], "text_variables": {}}, indent=2) + "\n"


class Board:
    """A KiCad board built from a netlist. Footprints come from KiCad's libraries or from libdirs."""

    def __init__(self, name, netlist, rules, libdirs=None):
        self.name, self.nl, self.rules = name, netlist, rules
        self.libdirs = libdirs or {}
        self.width = self.height = self.radius = 0.0
        self.pcb = pcbnew.BOARD()
        self._id_counts = Counter()
        self.pcb.SetCopperLayerCount(rules.layers)
        if rules.layers == 4:
            self.pcb.SetLayerName(pcbnew.In1_Cu, "In1.GND")
            self.pcb.SetLayerName(pcbnew.In2_Cu, "In2.PWR")
        if rules.layers == 6:
            self.pcb.SetLayerName(pcbnew.In1_Cu, "In1.GND")
            self.pcb.SetLayerName(pcbnew.In4_Cu, "In4.PWR")
        self.parts, self.stitch_nets = {}, []
        ds = self.pcb.GetDesignSettings()
        ds.m_TrackMinWidth, ds.m_ViasMinSize, ds.m_ViasMinAnnularWidth = (pcbnew.FromMM(v) for v in (rules.track, rules.via_dia, 0.12))
        ds.m_MinClearance, ds.m_CopperEdgeClearance, ds.m_MinThroughDrill = (pcbnew.FromMM(v) for v in (rules.clearance, rules.edge, rules.via_drill))
        ds.m_HoleClearance, ds.m_HoleToHoleMin = pcbnew.FromMM(rules.hole), pcbnew.FromMM(rules.hole_to_hole)
        nc = ds.m_NetSettings.GetDefaultNetclass()
        nc.SetClearance(pcbnew.FromMM(rules.clearance)); nc.SetTrackWidth(pcbnew.FromMM(rules.track))
        nc.SetViaDiameter(pcbnew.FromMM(rules.via_dia)); nc.SetViaDrill(pcbnew.FromMM(rules.via_drill))

    def net(self, name):
        n = self.pcb.FindNet(name)
        if n is None:
            n = pcbnew.NETINFO_ITEM(self.pcb, name)
            self.pcb.Add(n)
        return n

    def libdir(self, lib):
        if lib not in self.libdirs:
            self.libdirs[lib] = OWN_FOOTPRINTS.get(lib) or f'{os.environ.get("KICAD_FOOTPRINT_DIR") or next((d for d in FOOTPRINTS if os.path.isdir(d)), FOOTPRINTS[0])}/{lib}.pretty'
        return self.libdirs[lib]

    def _identify(self, item, *key):
        # KiCad sorts several lists by UUID, so identify items before serialization
        # and before filling zones. Count repeated keys for coincident items.
        number = self._id_counts[key]
        self._id_counts[key] += 1
        value = uuid5(NAMESPACE_URL, repr(("workbench-io", self.name, key, number)))
        item.SetUuid(pcbnew.KIID(str(value)))

    def _identify_footprint(self, fp, ref):
        self._identify(fp, "footprint", ref)
        for pad in fp.Pads():
            self._identify(pad, "pad", ref, pad.GetNumber())
        for field in fp.GetFields():
            self._identify(field, "field", ref, field.GetName())
        for child in fp.GraphicalItems():
            self._identify(child, "graphic", ref)
        for zone in fp.Zones():
            self._identify(zone, "footprint zone", ref)

    def place(self, ref, x, y, rot=0, hide_ref=False):
        """Footprint of netlist component ref, top side, at x, y, turned by rot degrees."""
        c = self.nl.comps[ref]
        lib, item = c["footprint"].split(":")
        fp = pcbnew.FootprintLoad(self.libdir(lib), item)
        if not fp:
            raise SystemExit(f"cannot load {c['footprint']}")
        fp.SetFPID(pcbnew.LIB_ID(lib, item))
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        if "exclude_from_bom" in c["fields"]:
            fp.SetExcludedFromBOM(True)
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
        fp.SetPosition(pcbnew.VECTOR2I_MM(x, y))
        fp.SetOrientationDegrees(rot)
        self.pcb.Add(fp)
        for p in fp.Pads():
            if p.GetNumber() in c["pins"]:
                p.SetNet(self.net(c["pins"][p.GetNumber()]))
        if hide_ref:
            fp.Reference().SetVisible(False)
        for name, value in c["fields"].items():               # as "update PCB from schematic" does, for the parity check
            if value and name not in ("Footprint", "Sheetname", "Sheetfile") and not (fp.HasField(name) and fp.GetFieldText(name) == value):
                fp.SetField(name, value)
                fp.GetField(name).SetVisible(False)
        self._identify_footprint(fp, ref)
        self.parts[ref] = fp
        return fp

    def model(self, ref, filename):
        """Point the single 3D model of a placed footprint at another file. Its offset, scale and rotation stay."""
        models = self.parts[ref].Models()
        if len(models) != 1:
            raise SystemExit(f"{ref}: expected one 3D model to replace, found {len(models)}")
        models[0].m_Filename = filename

    def add(self, ref, footprint, x, y, rot=0):
        """A footprint that is not in the schematic, such as a mounting hole."""
        lib, item = footprint.split(":")
        fp = pcbnew.FootprintLoad(self.libdir(lib), item)
        fp.SetFPID(pcbnew.LIB_ID(lib, item))
        fp.SetReference(ref)
        fp.SetValue(item)
        fp.SetPosition(pcbnew.VECTOR2I_MM(x, y))
        fp.SetOrientationDegrees(rot)
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        self._identify_footprint(fp, ref)
        self.pcb.Add(fp)
        self.parts[ref] = fp
        return fp

    def fiducials(self, corners, package=()):
        """Marks on the top side: three global ones near corners of the board, and two local ones for a fine-pitch package."""
        for n, (x, y, kind) in enumerate([(*at, GLOBAL_MARK) for at in corners] + [(*at, LOCAL_MARK) for at in package], 1):
            self.add(f"FID{n}", kind["footprint"], x, y).Reference().SetVisible(False)

    def _edge_item(self, shape, *pts):
        s = pcbnew.PCB_SHAPE(self.pcb)
        s.SetShape(shape)
        if shape == pcbnew.SHAPE_T_ARC:
            s.SetArcGeometry(*[pcbnew.VECTOR2I_MM(*p) for p in pts])
        else:
            s.SetStart(pcbnew.VECTOR2I_MM(*pts[0]))
            s.SetEnd(pcbnew.VECTOR2I_MM(*pts[1]))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        self._identify(s, "edge", *pts)
        self.pcb.Add(s)

    def outline(self, width, height, radius=0.0):
        """Board edge: a rectangle at the origin with corners of radius r."""
        self.width, self.height, self.radius = width, height, radius
        r, k = radius, 2 ** -0.5
        self._edge_item(pcbnew.SHAPE_T_SEGMENT, (r, 0), (width - r, 0))
        self._edge_item(pcbnew.SHAPE_T_SEGMENT, (width, r), (width, height - r))
        self._edge_item(pcbnew.SHAPE_T_SEGMENT, (width - r, height), (r, height))
        self._edge_item(pcbnew.SHAPE_T_SEGMENT, (0, height - r), (0, r))
        if r:
            self._edge_item(pcbnew.SHAPE_T_ARC, (width - r, 0), (width - r + r * k, r - r * k), (width, r))
            self._edge_item(pcbnew.SHAPE_T_ARC, (width, height - r), (width - r + r * k, height - r + r * k), (width - r, height))
            self._edge_item(pcbnew.SHAPE_T_ARC, (r, height), (r - r * k, height - r + r * k), (0, height - r))
            self._edge_item(pcbnew.SHAPE_T_ARC, (0, r), (r - r * k, r - r * k), (r, 0))

    def polygon(self, pts):
        """Board edge: any closed polygon, for a board with a cut corner."""
        self.width = max(x for x, _ in pts)
        self.height = max(y for _, y in pts)
        for a, b in zip(pts, pts[1:] + pts[:1]):
            self._edge_item(pcbnew.SHAPE_T_SEGMENT, a, b)

    def zone(self, netname, layer, box=None, inset=0.5, name="", connection=pcbnew.ZONE_CONNECTION_THERMAL, priority=0):
        """A zone on one layer: the whole board, or a rectangle (x0, y0, x1, y1)."""
        z = pcbnew.ZONE(self.pcb)
        z.SetLayer(PCB_LAYERS[layer])
        z.SetNet(self.net(netname))
        z.SetZoneName(name or netname)
        z.SetLocalClearance(pcbnew.FromMM(self.rules.clearance))
        z.SetMinThickness(pcbnew.FromMM(0.25))
        z.SetThermalReliefGap(pcbnew.FromMM(0.3))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.3))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetPadConnection(connection)
        z.SetAssignedPriority(priority)                       # the higher one keeps the copper where zones overlap
        x0, y0, x1, y1 = box if box else (inset, inset, self.width - inset, self.height - inset)
        o = z.Outline()
        o.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            o.Append(pcbnew.VECTOR2I_MM(x, y))
        self._identify(z, "zone", layer, netname)
        self.pcb.Add(z)
        return z

    def text(self, s, x, y, layer="F.SilkS", size=1.0, thickness=0.15, angle=0):
        t = pcbnew.PCB_TEXT(self.pcb)
        t.SetText(s)
        if angle:
            t.SetTextAngleDegrees(angle)
        t.SetPosition(pcbnew.VECTOR2I_MM(x, y))
        t.SetLayer(getattr(pcbnew, layer.replace(".", "_")))
        t.SetTextSize(pcbnew.VECTOR2I_MM(size, size))
        t.SetTextThickness(pcbnew.FromMM(thickness))
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        self._identify(t, "text", s, layer)
        self.pcb.Add(t)
        return t

    def track(self, net, x0, y0, x1, y1, layer, width):
        t = pcbnew.PCB_TRACK(self.pcb)
        t.SetStart(pcbnew.VECTOR2I_MM(x0, y0))
        t.SetEnd(pcbnew.VECTOR2I_MM(x1, y1))
        t.SetWidth(pcbnew.FromMM(width))
        t.SetLayer(PCB_LAYERS[layer])
        t.SetNet(self.net(net))
        start, end = t.GetStart(), t.GetEnd()
        self._identify(t, "track", net, layer, start.x, start.y, end.x, end.y)
        self.pcb.Add(t)
        return t

    def via(self, net, x, y):
        v = pcbnew.PCB_VIA(self.pcb)
        v.SetPosition(pcbnew.VECTOR2I_MM(x, y))
        v.SetWidth(pcbnew.FromMM(self.rules.via_dia))
        v.SetDrill(pcbnew.FromMM(self.rules.via_drill))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(self.net(net))
        pos = v.GetPosition()
        self._identify(v, "via", net, pos.x, pos.y)
        self.pcb.Add(v)
        return v

    def via_grid(self, ref, pin, pitch, n):
        """An n by n grid of vias in a large pad, such as a QFN's exposed pad. Locked, so routing keeps them."""
        pad = next(p for p in self.parts[ref].Pads() if p.GetNumber() == pin)
        cx, cy = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
        for i in range(n):
            for j in range(n):
                self.via(pad.GetNetname(), cx + (i - (n - 1) / 2) * pitch, cy + (j - (n - 1) / 2) * pitch).SetLocked(True)

    @staticmethod
    def _place_of(item):
        ends = sorted((p.x, p.y) for p in (item.GetStart(), item.GetEnd()))
        return item.GetNetname(), item.Type() == pcbnew.PCB_VIA_T or item.GetLayer(), *ends

    def import_session(self, ses, scratch):
        """Add the tracks and vias of a Specctra session. Returns how many of each.

        Freerouting can narrow a track where it enters a pad. Those pieces get the minimum width back; DRC then checks them."""
        copy = str(Path(scratch) / "session-import.kicad_pcb")
        self.save(copy)
        routed = pcbnew.LoadBoard(copy)
        if not pcbnew.ImportSpecctraSES(routed, str(ses)):
            raise SystemExit(f"cannot import {ses}")
        layers = {pcb: ours for ours, pcb in PCB_LAYERS.items()}
        xy = lambda v: (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
        drawn = {self._place_of(item) for item in self.pcb.GetTracks()}          # drawn by the script and still in the copy
        tracks, vias = set(), set()
        for item in routed.GetTracks():
            if self._place_of(item) in drawn:
                continue
            if item.Type() == pcbnew.PCB_VIA_T:
                vias.add((item.GetNetname(), *xy(item.GetPosition())))
            else:
                a, b = sorted((xy(item.GetStart()), xy(item.GetEnd())))
                if a != b:
                    tracks.add((item.GetNetname(), *a, *b, layers[item.GetLayer()], max(pcbnew.ToMM(item.GetWidth()), self.rules.track)))
        for t in sorted(tracks):
            self.track(*t)
        for v in sorted(vias):
            self.via(*v)
        Path(copy).unlink()
        for extra in (".kicad_prl", ".kicad_pro"):
            Path(copy).with_suffix(extra).unlink(missing_ok=True)
        return len(tracks), len(vias)

    def stitch(self, reach=2.0):
        """A ground via beside each layer change of the stitch_nets, where one fits within reach."""
        r, layers = self.rules, [PCB_LAYERS[n] for n in range(self.rules.layers)]
        gnd, mm = self.net("GND").GetNetCode(), pcbnew.FromMM
        items = [t for t in self.pcb.GetTracks()] + [p for fp in self.pcb.GetFootprints() for p in fp.Pads()]
        changes = [t.GetPosition() for t in self.pcb.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() in self.stitch_nets]
        changes.sort(key=lambda p: (p.x, p.y))
        ground = [t.GetPosition() for t in self.pcb.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == gnd]
        edge = r.edge + r.via_dia / 2 + max(self.radius * 0.3, 0)

        def fits(pos):
            x, y = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            if not (edge < x < self.width - edge and edge < y < self.height - edge):
                return False
            for item in items:
                box = item.GetBoundingBox()
                box.Inflate(mm(1.0))
                if not box.Contains(pos):
                    continue
                is_pad = isinstance(item, pcbnew.PAD)
                same = item.GetNetCode() == gnd and not (is_pad and item.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH)
                if not same or is_pad:                        # also keep out of ground pads: solder would wick away
                    pth = is_pad and item.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
                    own = pcbnew.ToMM(is_pad and item.GetLocalClearance() or 0)       # a fiducial asks for more
                    gap = r.via_dia / 2 + max(r.pth if pth else r.clearance, own) + 0.01
                    for layer in layers:
                        if item.IsOnLayer(layer) and item.GetEffectiveShape(layer).Collide(pos, mm(gap)):
                            return False
                drill = item.GetDrillValue() if item.Type() == pcbnew.PCB_VIA_T else max(item.GetDrillSize().x, item.GetDrillSize().y) if is_pad else 0
                if drill:
                    need = (pcbnew.ToMM(drill) + r.via_drill) / 2 + r.hole_to_hole + 0.01
                    if (item.GetPosition() - pos).EuclideanNorm() < mm(need):
                        return False
            return True

        added = 0
        for p in changes:
            if any((g - p).EuclideanNorm() <= mm(reach) for g in ground):
                continue
            for step in range(7, int(reach * 10) + 1):
                spots = [p + pcbnew.VECTOR2I_MM(round(step / 10 * math.cos(a * math.pi / 12), 3), round(step / 10 * math.sin(a * math.pi / 12), 3))
                         for a in range(24)]
                spot = next((s for s in spots if fits(s)), None)
                if spot:
                    items.append(self.via("GND", pcbnew.ToMM(spot.x), pcbnew.ToMM(spot.y)))
                    ground.append(spot)
                    added += 1
                    break
        return added

    def vias_in_pads(self, allowed=()):
        """Vias that touch a surface-mount pad: solder drains into the hole. KiCad's rule check does not report these."""
        found = []
        vias = [t for t in self.pcb.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
        for fp in self.pcb.GetFootprints():
            for pad in fp.Pads():
                if pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or (fp.GetReference(), pad.GetNumber()) in allowed:
                    continue
                layer = next((n for n in (pcbnew.F_Cu, pcbnew.B_Cu) if pad.IsOnLayer(n)), None)
                if layer is None:                             # a solder paste opening, not copper
                    continue
                box, shape = pad.GetBoundingBox(), pad.GetEffectiveShape(layer)
                radius = pcbnew.FromMM(self.rules.via_dia / 2)
                box.Inflate(radius)
                found += [f"{v.GetNetname()} via in {fp.GetReference()}.{pad.GetNumber()}" for v in vias
                          if box.Contains(v.GetPosition()) and shape.Collide(v.GetPosition(), radius - 1000)]
        return found

    def save(self, path):
        pcbnew.SaveBoard(path, self.pcb)


def _near(pcb, mark, pos, layer, mm):
    """What lies within mm of a mark's centre and would hide it or confuse the camera."""
    front = layer == pcbnew.F_Cu
    silk, paste, yard = (pcbnew.F_SilkS, pcbnew.F_Paste, pcbnew.F_CrtYd) if front else (pcbnew.B_SilkS, pcbnew.B_Paste, pcbnew.B_CrtYd)
    reach = pcbnew.FromMM(mm)

    def touches(item, on):
        return item.IsOnLayer(on) and item.GetEffectiveShape(on).Collide(pos, reach)

    def paste_touches(pad):
        """KiCad's shape of a pad on the paste layer leaves out the paste margin, which the exported opening has."""
        grow = pad.GetSolderPasteMargin(paste)
        return pad.IsOnLayer(paste) and pad.GetEffectiveShape(paste).Collide(pos, max(0, reach + max(grow.x, grow.y)))

    found = [f"{t.GetNetname()} {'via' if t.Type() == pcbnew.PCB_VIA_T else 'track'}" for t in pcb.GetTracks() if touches(t, layer)]
    names = {layer: "copper", silk: "silkscreen", paste: "paste", pcbnew.Edge_Cuts: "board edge"}
    zones = [*pcb.Zones(), *(z for fp in pcb.GetFootprints() for z in fp.Zones())]
    found += [f"{z.GetZoneName() or 'zone'} {names[on]} fill" for z in zones for on in (layer, silk, paste)
              if z.IsOnLayer(on) and z.HasFilledPolysForLayer(on) and z.GetFilledPolysList(on).Collide(pos, reach)]
    drawn = [("", d) for d in pcb.GetDrawings()]
    for fp in pcb.GetFootprints():
        ref = fp.GetReference()
        drawn += [(ref + " ", d) for d in [*fp.GraphicalItems(), *fp.GetFields()]]
        if fp.m_Uuid.AsString() == mark.m_Uuid.AsString():
            continue
        for pad in fp.Pads():
            hole = pad.GetDrillSize().x and pad.GetEffectiveHoleShape().Collide(pos, reach)
            if hole or touches(pad, layer):
                found.append(f"{ref}.{pad.GetNumber()} pad")
            elif paste_touches(pad):
                found.append(f"{ref}.{pad.GetNumber()} paste opening")
        if fp.GetCourtyard(yard).OutlineCount() and fp.GetCourtyard(yard).Collide(pos, reach):
            found.append(f"{ref} body")
    for owner, d in drawn:
        shown = d.IsVisible() if hasattr(d, "IsVisible") else True
        if shown and d.GetLayer() in names and touches(d, d.GetLayer()):
            found.append(owner + names[d.GetLayer()])
    return found


def mark_faults(pcb, package=None):
    """What is wrong with the fiducials of a finished board, or an empty list. Fill the zones first.

    The top side always needs three global marks. The bottom needs them once it has a surface-mount part, because a machine
    would place that. Through-hole parts are soldered by hand. package names a part whose side also needs two local marks."""
    faults, mm = [], pcbnew.ToMM
    parts = [fp for fp in pcb.GetFootprints() if not fp.GetReference().startswith("FID")]
    marks = [fp for fp in pcb.GetFootprints() if fp.GetReference().startswith("FID")]
    edges = pcb.GetBoardEdgesBoundingBox()
    corners = [(mm(x), mm(y)) for x in (edges.GetLeft(), edges.GetRight()) for y in (edges.GetTop(), edges.GetBottom())]
    outline = pcbnew.SHAPE_POLY_SET()
    if not pcb.GetBoardPolygonOutlines(outline, False):
        return ["the board has no closed outline"]
    faces = {"top": pcbnew.F_Cu}
    if any(fp.IsFlipped() and any(p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for p in fp.Pads()) for fp in parts):
        faces["bottom"] = pcbnew.B_Cu
    for face, layer in faces.items():
        mask, paste = (pcbnew.F_Mask, pcbnew.F_Paste) if face == "top" else (pcbnew.B_Mask, pcbnew.B_Paste)
        good = {"global": [], "local": []}
        for fp in marks:
            if fp.IsFlipped() != (face == "bottom"):
                continue
            ref, pads = f"{fp.GetReference()} ({face})", list(fp.Pads())
            if len(pads) != 1:
                faults.append(f"{ref}: has {len(pads)} pads, not one")
                continue
            pad, pos = pads[0], pads[0].GetPosition()
            kind = next((k for k, m in (("global", GLOBAL_MARK), ("local", LOCAL_MARK))
                         if pad.GetShape(layer) == pcbnew.PAD_SHAPE_CIRCLE and abs(mm(pad.GetSize(layer).x) - m["copper"]) < 0.001), None)
            if kind is None or not pad.IsOnLayer(layer):
                faults.append(f"{ref}: is not a round copper mark of a known size")
                continue
            want, wrong = GLOBAL_MARK if kind == "global" else LOCAL_MARK, []
            opening = mm(pad.GetSize(layer).x + 2 * pad.GetSolderMaskExpansion(layer)) if pad.IsOnLayer(mask) else 0
            if opening < want["opening"] - 0.001:
                wrong.append(f"solder mask opening is {opening:g} mm, not {want['opening']:g} mm")
            if pad.GetProperty() != want["role"]:
                wrong.append(f"is not marked as a {kind} fiducial")
            if not outline.Contains(pos):
                wrong.append("is outside the board")
            if pad.IsOnLayer(paste):
                wrong.append("has solder paste")
            if not (fp.IsExcludedFromBOM() and fp.IsExcludedFromPosFiles()):
                wrong.append("is listed as a part")
            wrong += [f"{item} within {want['clear']:g} mm" for item in _near(pcb, fp, pos, layer, want["clear"])]
            faults += [f"{ref}: {w}" for w in wrong]
            if not wrong:
                good[kind].append((mm(pos.x), mm(pos.y)))
        at = good["global"]
        if len(at) != 3:
            faults.append(f"{face}: {len(at)} usable global marks, not 3")
        else:
            nearest = [min((math.dist(p, c), c) for c in corners) for p in at]
            if len({c for _, c in nearest}) != 3 or max(d for d, _ in nearest) > CORNER:
                faults.append(f"{face}: the global marks are not near three corners")
            sides = [math.dist(a, b) for a, b in combinations(at, 2)]
            if min(abs(a - b) for a, b in combinations(sides, 2)) < UNEVEN:
                faults.append(f"{face}: the triangle of global marks is not uneven enough")
            (ax, ay), (bx, by), (cx, cy) = at
            if abs((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) / max(sides) < FLAT:      # twice the area over the longest side: the least height
                faults.append(f"{face}: the global marks are nearly in a line")
        chip = next((fp for fp in parts if fp.GetReference() == package and fp.IsFlipped() == (face == "bottom")), None)
        if chip:
            xs, ys = ([mm(v) for p in chip.Pads() for v in ends(p.GetBoundingBox())] for ends in
                      (lambda b: (b.GetLeft(), b.GetRight()), lambda b: (b.GetTop(), b.GetBottom())))
            spots = [(x, y) for x in (min(xs), max(xs)) for y in (min(ys), max(ys))]           # spots 0 and 3 are opposite, 1 and 2 too
            hit = {min(range(4), key=lambda k: math.dist(p, spots[k])) for p in good["local"]
                   if min(math.dist(p, s) for s in spots) <= PACKAGE_CORNER}
            if not ({0, 3} <= hit or {1, 2} <= hit):
                faults.append(f"{face}: {package} lacks two usable local marks at opposite corners")
    return faults
