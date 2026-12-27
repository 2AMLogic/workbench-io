"""Board writer and router for KiCad: places the footprints of a schematic netlist and attempts to route its nets.

Runs on pcbnew, the Python module of KiCad 10. Coordinates are mm with y down, as in a KiCad file.
"""
import heapq, math, os, re
from array import array
from collections import Counter, deque
from uuid import NAMESPACE_URL, uuid5
import pcbnew

FREE, BLOCKED = -1, -2          # cell owners: no copper near, or copper of two different nets near
SIGNAL, POWER = 0, 1            # width classes
PCB_LAYERS = {0: pcbnew.F_Cu, 1: pcbnew.B_Cu, 2: pcbnew.In1_Cu, 3: pcbnew.In2_Cu}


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
        self.nets = {}
        for n in [x for x in root if x[0] == "nets"][0][1:]:
            name = field(n, "name")
            self.nets[name] = [(field(x, "ref"), field(x, "pin")) for x in n if x[0] == "node"]
            for ref, pin in self.nets[name]:
                self.comps[ref]["pins"][pin] = name


class Rules:
    """Design rules, all in mm. project() writes them to the project file."""

    def __init__(self, layers=4, thickness=1.6, clearance=0.15, track=0.15, power=0.3, via_drill=0.3, via_dia=0.6,
                 edge=0.3, hole=0.25, hole_to_hole=0.25, pth=0.15, halo_power=None):
        self.layers, self.thickness, self.clearance, self.track, self.power = layers, thickness, clearance, track, power
        self.halo_power = halo_power or power               # widest track of the power class, for the router's maps
        self.via_drill, self.via_dia, self.edge, self.hole, self.hole_to_hole, self.pth = via_drill, via_dia, edge, hole, hole_to_hole, pth

    def project(self, name, power_nets):
        """The .kicad_pro file: design rules and net classes."""
        import json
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
                          "min_via_annular_width": 0.13, "min_via_diameter": self.via_dia, "use_height_for_length_calcs": True},
                "track_widths": [0.0, self.track, self.power], "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": self.via_dia, "drill": self.via_drill}],
                "zones_allow_external_fillets": False}, "layer_presets": [], "viewports": []},
            "boards": [], "cvpcb": {"equivalence_files": []}, "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
            "meta": {"filename": f"{name}.kicad_pro", "version": 1},
            "net_settings": {"classes": [dict(name="Default", track_width=self.track, **nc), dict(name="Power", track_width=self.power, **nc)],
                             "meta": {"version": 4}, "netclass_assignments": {n: "Power" for n in power_nets},
                             "netclass_patterns": [{"netclass": "Power", "pattern": n} for n in power_nets]},
            "pcbnew": {"page_layout_descr_file": ""}, "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
            "sheets": [], "text_variables": {}}, indent=2) + "\n"


def poly_distance(poly, x, y):
    """Signed distance from a point to a closed polygon outline: negative inside."""
    inside, best = False, float("inf")
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        vx, vy, l2 = x1 - x0, y1 - y0, (x1 - x0) ** 2 + (y1 - y0) ** 2
        t = min(1.0, max(0.0, ((x - x0) * vx + (y - y0) * vy) / l2)) if l2 else 0.0
        dx, dy = x - x0 - t * vx, y - y0 - t * vy
        best = min(best, dx * dx + dy * dy)
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return -math.sqrt(best) if inside else math.sqrt(best)


class Board:
    """A KiCad board built from a netlist. Footprints come from KiCad's libraries or from libdirs."""

    def __init__(self, name, netlist, rules, libdirs=None):
        self.name, self.nl, self.rules = name, netlist, rules
        self.libdirs = libdirs or {}
        self.width = self.height = self.ox = self.oy = self.radius = 0.0
        self.edge_poly = None
        self.pcb = pcbnew.BOARD()
        self._id_counts = Counter()
        self.pcb.SetCopperLayerCount(rules.layers)
        if rules.layers == 4:
            self.pcb.SetLayerName(pcbnew.In1_Cu, "In1.GND")
            self.pcb.SetLayerName(pcbnew.In2_Cu, "In2.PWR")
        self.parts, self.plane_nets, self.plane_boxes, self.zone_nets = {}, {}, {}, []
        ds = self.pcb.GetDesignSettings()
        ds.m_TrackMinWidth, ds.m_ViasMinSize, ds.m_ViasMinAnnularWidth = (pcbnew.FromMM(v) for v in (rules.track, rules.via_dia, 0.13))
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
            self.libdirs[lib] = f'{os.environ.get("KICAD_FOOTPRINT_DIR", "/usr/share/kicad/footprints")}/{lib}.pretty'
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
        self.edge_poly = list(pts)
        self.width = max(x for x, _ in pts)
        self.height = max(y for _, y in pts)
        for a, b in zip(pts, pts[1:] + pts[:1]):
            self._edge_item(pcbnew.SHAPE_T_SEGMENT, a, b)

    def zone(self, netname, layer, box=None, inset=0.5, name="", connection=pcbnew.ZONE_CONNECTION_THERMAL):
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
        x0, y0, x1, y1 = box if box else (inset, inset, self.width - inset, self.height - inset)
        o = z.Outline()
        o.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            o.Append(pcbnew.VECTOR2I_MM(x, y))
        self._identify(z, "zone", layer, netname)
        self.pcb.Add(z)
        self.plane_boxes.setdefault(netname, []).append((x0, y0, x1, y1))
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

    def save(self, path):
        pcbnew.SaveBoard(path, self.pcb)


class Router:
    """Grid maze router on the two outer layers.

    Every map holds one value per 0.1 mm cell: FREE, BLOCKED, or the net that owns the copper near the cell.
    """
    G = 0.1
    MARGIN = 0.02                # a diagonal step drifts 0.035 mm; more margin blocks the 0.4 mm pitch pads of U1
    POUR = 0.25                # extra room kept around pads that a pour must reach

    def __init__(self, board):
        self.b = b = board
        r = b.rules
        self.nx, self.ny = int(round(b.width / self.G)), int(round(b.height / self.G))
        self.N = N = self.nx * self.ny
        self.padnet = [array('h', [FREE]) * N for _ in (0, 1)]
        self.ph_s, self.ph_p = [array('h', [FREE]) * N for _ in (0, 1)], [array('h', [FREE]) * N for _ in (0, 1)]
        self.th_s, self.th_p = [array('h', [FREE]) * N for _ in (0, 1)], [array('h', [FREE]) * N for _ in (0, 1)]
        self.vh = array('h', [FREE]) * N
        self.tree, self.failed, self.vias, self.expanded = {}, [], 0, 0
        m = self.MARGIN
        self.R = dict(pad_s=r.clearance + r.track / 2 + m, pad_p=r.clearance + r.halo_power / 2 + m,
                      via_pad=r.via_dia / 2 + r.clearance + m, pth=r.pth - r.clearance)
        self.scan()

    def xy(self, i):
        return (i % self.nx + 0.5) * self.G, (i // self.nx + 0.5) * self.G

    def cell(self, x, y):
        return min(self.ny - 1, int(y / self.G)) * self.nx + min(self.nx - 1, int(x / self.G))

    # ---- maps -----------------------------------------------------------------------------
    def _cells(self, x0, y0, x1, y1, R):
        G = self.G
        return (max(0, int(math.floor((x0 - R) / G))), max(0, int(math.floor((y0 - R) / G))),
                min(self.nx - 1, int(math.ceil((x1 + R) / G))), min(self.ny - 1, int(math.ceil((y1 + R) / G))))

    @staticmethod
    def shape(pad):
        """A pad as ('rect', x0, y0, x1, y1) or ('circle', cx, cy, r), in mm."""
        bb = pad.GetBoundingBox()
        x0, y0, x1, y1 = (pcbnew.ToMM(v) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()))
        if pad.GetShape() == pcbnew.PAD_SHAPE_CIRCLE and x1 > x0:
            return ("circle", (x0 + x1) / 2, (y0 + y1) / 2, min(x1 - x0, y1 - y0) / 2)
        return ("rect", x0, y0, x1, y1)

    def _own(self, m, k, val):
        v = m[k]
        if v == FREE:
            m[k] = val
        elif v != val:
            m[k] = BLOCKED

    def _mark(self, m, sh, R, val):
        """Cells whose centre is within R of a pad shape get val, or BLOCKED if another net is already there."""
        G = self.G
        if sh[0] == "circle":
            _, ccx, ccy, rad = sh
            x0, y0, x1, y1 = ccx - rad, ccy - rad, ccx + rad, ccy + rad
        else:
            x0, y0, x1, y1 = sh[1:]
        i0, j0, i1, j1 = self._cells(x0, y0, x1, y1, R)
        R2 = R * R
        for j in range(j0, j1 + 1):
            cy = (j + 0.5) * G
            if sh[0] == "circle":
                dy = 0.0
            else:
                dy = y0 - cy if cy < y0 else cy - y1 if cy > y1 else 0.0
            base = j * self.nx
            for i in range(i0, i1 + 1):
                cx = (i + 0.5) * G
                if sh[0] == "circle":
                    if math.hypot(cx - ccx, cy - ccy) - rad < R:
                        self._own(m, base + i, val)
                    continue
                dx = x0 - cx if cx < x0 else cx - x1 if cx > x1 else 0.0
                if dx * dx + dy * dy < R2:
                    self._own(m, base + i, val)

    def _fill(self, m, sh, val, inset=0.05):
        """Cells well inside a pad shape get val: the copper a track can end on."""
        G, nx = self.G, self.nx
        if sh[0] == "circle":
            _, ccx, ccy, rad = sh
            rad -= inset
            x0, y0, x1, y1 = ccx - rad, ccy - rad, ccx + rad, ccy + rad
        else:
            x0, y0, x1, y1 = sh[1:]
            x0, y0, x1, y1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
            if x1 <= x0 or y1 <= y0:                               # tiny pad: use its centre cell
                x0 = x1 = (sh[1] + sh[3]) / 2
                y0 = y1 = (sh[2] + sh[4]) / 2
        out = []
        i0, j0, i1, j1 = self._cells(x0, y0, x1, y1, 0.0)
        for j in range(j0, j1 + 1):
            cy = (j + 0.5) * G
            base = j * nx
            for i in range(i0, i1 + 1):
                cx = (i + 0.5) * G
                if x0 <= cx <= x1 and y0 <= cy <= y1 and (sh[0] != "circle" or math.hypot(cx - ccx, cy - ccy) <= rad):
                    k = base + i
                    v = m[k]
                    m[k] = val if v in (FREE, val) else BLOCKED
                    out.append(k)
        return out

    def _mark_segment(self, m, x0, y0, x1, y1, R, val):
        """Cells within R of a line segment."""
        G = self.G
        i0, j0, i1, j1 = self._cells(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), R)
        R2, vx, vy, L2 = R * R, x1 - x0, y1 - y0, (x1 - x0) ** 2 + (y1 - y0) ** 2
        for j in range(j0, j1 + 1):
            cy = (j + 0.5) * G
            base = j * self.nx
            for i in range(i0, i1 + 1):
                cx = (i + 0.5) * G
                t = ((cx - x0) * vx + (cy - y0) * vy) / L2 if L2 else 0.0
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                dx, dy = cx - (x0 + t * vx), cy - (y0 + t * vy)
                if dx * dx + dy * dy < R2:
                    self._own(m, base + i, val)

    def scan(self):
        """Pads, holes and the board edge into the maps."""
        for fp in self.b.parts.values():
            for p in fp.Pads():
                sh = self.shape(p)
                on = [L for L, layer in ((0, pcbnew.F_Cu), (1, pcbnew.B_Cu)) if p.IsOnLayer(layer)]
                if not on:
                    continue
                npth = p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
                if npth:
                    e = self.b.rules.hole - self.b.rules.clearance
                    if sh[0] == "circle":
                        _, x, y, radius = sh
                        sh = ("circle", x, y, radius + e)
                    else:
                        sh = ("rect", sh[1] - e, sh[2] - e, sh[3] + e, sh[4] + e)
                    net = BLOCKED
                else:
                    net = p.GetNetCode()
                    if net <= 0:
                        continue
                R = self.R
                pth = p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
                tight = self.MARGIN - 0.03 if pth else 0.0         # a hole needs more room; keep a 2.54 mm pitch passable
                for L in on:
                    self._fill(self.padnet[L], sh, net)
                    self._mark(self.ph_s[L], sh, R["pad_s"] + R["pth"] - tight if pth else R["pad_s"], net)
                    self._mark(self.ph_p[L], sh, R["pad_p"] + R["pth"] - tight if pth else R["pad_p"], net)
                self._mark(self.vh, sh, R["via_pad"] + R["pth"] - tight if pth else R["via_pad"], net)
                if pth or npth:                                   # hole to hole, regardless of net
                    drill = pcbnew.ToMM(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2
                    x, y = self.center(p)
                    self._mark(self.vh, ("circle", x, y, drill),
                               self.b.rules.hole_to_hole + self.b.rules.via_drill / 2 + self.MARGIN, BLOCKED)
                if net > 0 and self.b.pcb.FindNet(net).GetNetname() in self.b.zone_nets:   # leave room for the pour to reach it
                    for L in (0, 1):
                        self._mark(self.ph_s[L], sh, R["pad_s"] + self.POUR, net)
                        self._mark(self.ph_p[L], sh, R["pad_p"] + self.POUR, net)
        self._edge()
    def _edge(self):
        """Keep copper away from the board edge."""
        b, G, nx, ny = self.b, self.G, self.nx, self.ny
        r = b.rules
        m = self.MARGIN
        rt_s, rt_p, rv = r.edge + r.track / 2 + m, r.edge + r.halo_power / 2 + m, r.edge + r.via_dia / 2 + m
        poly, rad = b.edge_poly, b.radius
        for j in range(ny):
            cy = (j + 0.5) * G
            base = j * nx
            for i in range(nx):
                cx = (i + 0.5) * G
                if poly:
                    d = -poly_distance(poly, cx, cy)
                else:
                    qx = abs(cx - b.width / 2) - (b.width / 2 - rad)
                    qy = abs(cy - b.height / 2) - (b.height / 2 - rad)
                    d = -(math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - rad)
                k = base + i
                if d < rt_s:
                    self.ph_s[0][k] = self.ph_s[1][k] = BLOCKED
                    self.padnet[0][k] = self.padnet[1][k] = FREE      # no track may end this close to the edge
                if d < rt_p:
                    self.ph_p[0][k] = self.ph_p[1][k] = BLOCKED
                if d < rv:
                    self.vh[k] = BLOCKED

    # ---- routing --------------------------------------------------------------------------
    def _netid(self, name):
        return self.b.pcb.FindNet(name).GetNetCode()

    def pad_cells(self, pad, L):
        """Grid centres on the pad's copper, including for nonrectangular pads."""
        if not hasattr(self, "_scratch"):
            self._scratch = array('h', [FREE]) * self.N
        return [i for i in self._fill(self._scratch, self.shape(pad), FREE)
                if pad.HitTest(pcbnew.VECTOR2I_MM(*self.xy(i)), 0, PCB_LAYERS[L])]

    def layers(self, pad):
        return [L for L, layer in ((0, pcbnew.F_Cu), (1, pcbnew.B_Cu)) if pad.IsOnLayer(layer)]

    def _passable(self, net, cls):
        ph = self.ph_s if cls == SIGNAL else self.ph_p
        th = self.th_s if cls == SIGNAL else self.th_p
        def ok(L, i):
            v = ph[L][i]
            if v not in (FREE, net):
                return False
            v = th[L][i]
            return v == FREE or v == net
        return ok

    def _search(self, net, cls, starts, targets, anchor, via_cost):
        # The via halo covers existing drills. A maze path can also propose
        # several new vias at once, so validate those against one another.
        blocked_vias = set()
        min_pitch = self.b.rules.via_drill + self.b.rules.hole_to_hole
        for _ in range(4):
            path = self._find_path(net, cls, starts, targets, anchor, via_cost, blocked_vias)
            if path is None:
                return None
            blocked_before = len(blocked_vias)
            vias = []
            for (layer, i), (next_layer, _) in zip(path, path[1:]):
                if layer != next_layer:
                    x, y = self.xy(i)
                    if any(math.hypot(x - a, y - b) < min_pitch - 1e-9 for a, b in vias):
                        blocked_vias.add(i)
                    else:
                        vias.append((x, y))
            if len(blocked_vias) == blocked_before:
                return path
        return None

    def _find_path(self, net, cls, starts, targets, anchor, via_cost, blocked_vias, limit=300000):
        """A* from any start cell to any target cell. Returns the path [(layer, cell)] from start to target, or None."""
        N, nx = self.N, self.nx
        ph = self.ph_s if cls == SIGNAL else self.ph_p
        th = self.th_s if cls == SIGNAL else self.th_p
        pn, vh = self.padnet, self.vh
        INF = 1 << 30
        gs = array('i', [INF]) * (2 * N)
        came = array('i', [-1]) * (2 * N)
        closed = bytearray(2 * N)
        ax, ay = anchor
        W = 1.2
        MOVES = ((1, 0, 10), (-1, 0, 10), (0, 1, 10), (0, -1, 10), (1, 1, 14), (1, -1, 14), (-1, 1, 14), (-1, -1, 14))
        h_cache = {}

        def h(i):
            v = h_cache.get(i)
            if v is None:
                y, x = divmod(i, nx)
                dx, dy = abs(x - ax), abs(y - ay)
                v = h_cache[i] = int(W * 10 * (max(dx, dy) + 0.4142 * min(dx, dy)))
            return v
        heap = []
        for L, i in starts:
            k = L * N + i
            if gs[k] == 0 or ph[L][i] not in (FREE, net) or th[L][i] not in (FREE, net):
                continue
            gs[k] = 0
            heap.append((h(i), 0, k))
        heapq.heapify(heap)
        pop, push = heapq.heappop, heapq.heappush
        n = 0
        while heap:
            f, g, k = pop(heap)
            if closed[k]:
                continue
            closed[k] = 1
            if targets[k]:
                path = []
                while k != -1:
                    path.append((k // N, k % N))
                    k = came[k]
                path.reverse()
                self.expanded += n
                return path
            n += 1
            if n > limit:
                self.expanded += n
                return None
            L, i = divmod(k, N)
            y, x = divmod(i, nx)
            phl, thl = ph[L], th[L]
            for dx, dy, cost in MOVES:
                xx, yy = x + dx, y + dy
                if xx < 0 or yy < 0 or xx >= nx or yy >= self.ny:
                    continue
                if dx and dy:
                    i1, i2 = i + dx, i + dy * nx
                    v = phl[i1]
                    if v != FREE and v != net:
                        continue
                    v = thl[i1]
                    if not (v == FREE or v == net):
                        continue
                    v = phl[i2]
                    if v != FREE and v != net:
                        continue
                    v = thl[i2]
                    if not (v == FREE or v == net):
                        continue
                ni = i + dy * nx + dx
                if closed[k + dy * nx + dx]:
                    continue
                v = phl[ni]
                if v != FREE and v != net:
                    continue
                v = thl[ni]
                if not (v == FREE or v == net):
                    continue
                ng = g + cost
                nk = k + dy * nx + dx
                if ng < gs[nk]:
                    gs[nk] = ng
                    came[nk] = k
                    push(heap, (ng + h(ni), ng, nk))
            v = vh[i]
            if (v == FREE or v == net) and i not in blocked_vias:
                if pn[0][i] == FREE and pn[1][i] == FREE:     # never in a pad
                    o = 1 - L
                    nk = o * N + i
                    if not closed[nk]:
                        v = ph[o][i]
                        if v == FREE or v == net:
                            v = th[o][i]
                            if v == FREE or v == net:
                                ng = g + via_cost
                                if ng < gs[nk]:
                                    gs[nk] = ng
                                    came[nk] = k
                                    push(heap, (ng + h(i), ng, nk))
        self.expanded += n
        return None

    def _runs(self, path):
        """[(layer, [corner cells])] with only the end cells of each straight piece."""
        runs, nx = [], self.nx
        for L, i in path:
            if runs and runs[-1][0] == L:
                run = runs[-1][1]
                if len(run) >= 2:
                    a, b, c = divmod(run[-2], nx), divmod(run[-1], nx), divmod(i, nx)
                    if ((b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1])) == ((c[0] > b[0]) - (c[0] < b[0]), (c[1] > b[1]) - (c[1] < b[1])):
                        run[-1] = i
                        continue
                run.append(i)
            else:
                runs.append((L, [i]))
        return runs

    def _draw(self, netname, runs, width):
        """Tracks and vias for the runs, then their halos. Returns the centreline cells."""
        r, m = self.b.rules, self.MARGIN
        cells, net = [], self._netid(netname)
        Rs, Rp, Rv = r.clearance + width / 2 + r.track / 2 + m, r.clearance + width / 2 + r.halo_power / 2 + m, r.clearance + width / 2 + r.via_dia / 2 + m
        for L, idx in runs:
            xy = [self.xy(c) for c in idx]
            cells += [(L, c) for c in idx]
            for (x0, y0), (x1, y1) in zip(xy, xy[1:]):
                if (x0, y0) == (x1, y1):
                    continue
                self.b.track(netname, x0, y0, x1, y1, L, width)
                self._mark_segment(self.th_s[L], x0, y0, x1, y1, Rs, net)
                self._mark_segment(self.th_p[L], x0, y0, x1, y1, Rp, net)
                self._mark_segment(self.vh, x0, y0, x1, y1, Rv, net)
        for a, b in zip(runs, runs[1:]):
            c = a[1][-1]
            self._via(netname, *self.xy(c))
            cells.append((1 - a[0], c))
        return cells

    def _via(self, netname, x, y):
        r, m, net = self.b.rules, self.MARGIN, self._netid(netname)
        self.b.via(netname, x, y)
        self.vias += 1
        dot = ("rect", x, y, x, y)
        for L in (0, 1):
            self._mark(self.th_s[L], dot, r.clearance + r.via_dia / 2 + r.track / 2 + m, net)
            self._mark(self.th_p[L], dot, r.clearance + r.via_dia / 2 + r.halo_power / 2 + m, net)
        self._mark(self.vh, dot, r.via_dia + r.clearance + m, net)
        self._mark(self.vh, dot, r.via_drill + r.hole_to_hole + m, BLOCKED)

    def pads(self, netname):
        """[(footprint, pad)] of a net, in netlist order."""
        return [(self.b.parts[ref], pad) for ref, pin in self.b.nl.nets.get(netname, [])
                if ref in self.b.parts for pad in self.b.parts[ref].Pads() if pad.GetNumber() == pin]

    def center(self, pad):
        p = pad.GetPosition()
        return pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)

    def over_zone(self, netname, x, y, margin=0.45):
        """True where a via of netname would land in one of its zones."""
        boxes = self.b.plane_boxes.get(netname)
        return not boxes or any(x0 + margin <= x <= x1 - margin and y0 + margin <= y <= y1 - margin for x0, y0, x1, y1 in boxes)

    def stub(self, pad, netname, width=None, max_r=2.5):
        """Track from an SMD pad to a new via into a plane, for a net with a zone under it."""
        r = self.b.rules
        width = width or r.track
        net = self._netid(netname)
        L = 0
        ok, vh, pn, N, nx = self._passable(net, SIGNAL), self.vh, self.padnet, self.N, self.nx
        cx, cy = self.center(pad)
        if any((0, i) in self.tree.get(netname, []) for i in self.pad_cells(pad, 0)):
            return True                                           # already has its via
        q, seen, prev = deque(), array('b', [0]) * N, array('i', [-1]) * N
        for i in self.pad_cells(pad, L):
            if ok(L, i):
                seen[i] = 1
                q.append(i)
        best = None
        while q:
            i = q.popleft()
            yi, xi = divmod(i, nx)
            if abs(xi * self.G - cx) <= max_r and abs(yi * self.G - cy) <= max_r:
                v = vh[i]
                if (v == FREE or v == net) and pn[0][i] == FREE and pn[1][i] == FREE and ok(1, i) and self.over_zone(netname, *self.xy(i)):
                    best = i
                    break
            for d in (-1, 1, -nx, nx):
                j = i + d
                if j < 0 or j >= N or (d == -1 and i % nx == 0) or (d == 1 and i % nx == nx - 1):
                    continue
                if seen[j] or not ok(L, j):
                    continue
                seen[j] = 1
                prev[j] = i
                q.append(j)
        if best is None:
            return False
        run = []
        i = best
        while i != -1:
            run.append(i)
            i = prev[i]
        run.reverse()
        runs = self._runs([(L, c) for c in run])
        self._draw(netname, runs, width)
        self._via(netname, *self.xy(best))
        self.tree.setdefault(netname, []).extend([(L, c) for _, r in runs for c in r] + [(1 - L, best)])
        return True

    def fanout(self, refs, max_r=2.6):
        """A via beside every pad of fine-pitch parts before any net is routed, so later routes cannot wall them in."""
        n = 0
        for ref in refs:
            for pad in self.b.parts[ref].Pads():
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH or pad.GetNetCode() <= 0 or \
                        pad.GetNetname().startswith("unconnected") or pad.GetNumber() == "81":
                    continue
                if self.stub(pad, pad.GetNetname(), max_r=max_r):
                    n += 1
        return n

    def via_array(self, pad, netname, pitch, n):
        """A grid of vias inside a large pad, such as a QFN's exposed pad."""
        cx, cy = self.center(pad)
        for a in range(n):
            for b in range(n):
                self._via(netname, cx + (a - (n - 1) / 2) * pitch, cy + (b - (n - 1) / 2) * pitch)
        self.tree.setdefault(netname, []).extend((L, i) for L in self.layers(pad) for i in self.pad_cells(pad, L))

    def connect(self, netname, width=None, cls=SIGNAL, via_cost=100):
        """Route one net: join every pad that is not yet in the tree to it."""
        r = self.b.rules
        width = width or (r.power if cls == POWER else r.track)
        net = self._netid(netname)
        pads = self.pads(netname)
        if len(pads) < 2 and netname not in self.tree:
            return True
        tree = self.tree.setdefault(netname, [])
        tset = set(tree)
        todo = list(pads)
        seq = [todo.pop(0)]
        while todo:
            cx, cy = self.center(seq[-1][1])
            todo.sort(key=lambda t: (self.center(t[1])[0] - cx) ** 2 + (self.center(t[1])[1] - cy) ** 2)
            seq.append(todo.pop(0))
        anchors = []
        for fp, pad in seq:
            cells = [(L, i) for L in self.layers(pad) for i in self.pad_cells(pad, L)]
            if not cells:
                self.failed.append(f"{netname} pad {fp.GetReference()}.{pad.GetNumber()} has no cell")
                continue
            if any(c in tset for c in cells):
                anchors += cells[:1]
                continue
            cx, cy = self.center(pad)
            if not tree:
                tree.extend(cells)
                tset.update(cells)
                anchors = [(0, cells[0][1])]
                continue
            tgt = bytearray(2 * self.N)
            for L, i in tree:
                tgt[L * self.N + i] = 1
            ax, ay = min((self.xy(i) for L, i in anchors or tree), key=lambda a: (a[0] - cx) ** 2 + (a[1] - cy) ** 2)
            anchor = (int(ax / self.G), int(ay / self.G))
            path = self._search(net, cls, cells, tgt, anchor, via_cost)
            for fallback in (via_cost // 3, 10):                  # prefer few layer changes, but connect first
                if path is not None or fallback >= via_cost:
                    break
                path = self._search(net, cls, cells, tgt, anchor, fallback)
            if path is None:
                self.failed.append(f"{netname} to {fp.GetReference()}.{pad.GetNumber()}")
                tree.extend(cells)                                # try the remaining pads anyway
                tset.update(cells)
                continue
            new = self._draw(netname, self._runs(path), width)
            tree.extend(new)
            tset.update(new)
            anchors.append(path[-1])
        return not self.failed

    def route(self, nets, via_cost=100):
        for name in nets:
            self.connect(name, via_cost=via_cost)
        return self.failed


    def stubs(self, net, max_r=1.2):
        """A via beside every pad of a plane net that has room for one. Others are joined by tracks later."""
        n = 0
        for fp, pad in self.pads(net):
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH or (fp.GetReference() == "U1" and pad.GetNumber() == "81"):
                continue
            if self.stub(pad, net, max_r=max_r):
                n += 1
        return n
