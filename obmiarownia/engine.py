"""Dokładne całkowanie liniowych TIN na nakładce obu triangulacji."""
from dataclasses import dataclass, field
from math import fsum
import numpy as np
import shapely
from .model import Mesh, GeometryError, parts, holes, validate
from .crs import diagnose, compare

MODES = {"A": "Dwa modele LandXML", "B": "Model i rzędna", "C": "Odniesienie z obwiedni"}


def boundary_height(mesh, xy):
    """Nearest boundary segment, linear height along that segment (no slope extension)."""
    coordinates = mesh.points
    # Boundary from union includes only real edges; recover endpoint Z from mesh vertices.
    lookup = {tuple(p[:2]): p[2] for p in coordinates}
    lines, heights = [], []
    for poly in parts(mesh.footprint):
        for ring in [poly.exterior, *poly.interiors]:
            coords = list(ring.coords)
            for a, b in zip(coords, coords[1:]):
                try:
                    heights.append((lookup[a], lookup[b]))
                except KeyError as exc:
                    raise GeometryError("Nie można przypisać wysokości obwiedni. Sprawdź topologię siatki.") from exc
                lines.append(shapely.LineString([a, b]))
    tree = shapely.STRtree(lines)
    result = []
    for x, y in xy:
        pt = shapely.Point(float(x), float(y))
        idx = int(tree.nearest(pt))
        segment = lines[idx]
        u = segment.project(pt, normalized=True)
        za, zb = heights[idx]
        result.append(za + u * (zb - za))
    return np.asarray(result)


def triangulate_region(region, height, template, name, note):
    polys = []
    for p in parts(region):
        polys.extend(shapely.constrained_delaunay_triangles(p).geoms)
    if not polys:
        raise GeometryError("Nie udało się utworzyć powierzchni: pusty obszar triangulacji.")
    coords = np.array([list(t.exterior.coords)[:3] for t in polys], dtype=float)
    xy, inverse = np.unique(coords.reshape(-1, 2), axis=0, return_inverse=True)
    z = height(xy)
    if not np.isfinite(z).all():
        raise GeometryError("Interpolacja zwróciła nieprawidłowe wysokości.")
    return Mesh(name, np.column_stack((xy, z)), inverse.reshape(-1, 3), template.unit,
                template.crs, notes=[note], modified=True,crs_metadata=template.crs_metadata,
                user_crs=template.user_crs,axis_order=template.axis_order,axis_basis=template.axis_basis)


def combine(base, addition, label):
    # Exact deduplication also keeps source vertices and face connectivity.
    points, inverse = np.unique(np.concatenate((base.points, addition.points)), axis=0, return_inverse=True)
    faces = np.vstack((inverse[:len(base.points)][base.faces],
                       inverse[len(base.points):][addition.faces]))
    return Mesh(label, points, faces, base.unit, base.crs, base.source,
                base.notes + addition.notes, True,base.crs_metadata,base.user_crs,base.axis_order,base.axis_basis)


def fill_holes(mesh):
    voids = holes(mesh)
    if not voids:
        return mesh
    patch = triangulate_region(shapely.union_all(voids), lambda xy: boundary_height(mesh, xy), mesh,
                               mesh.name + " - wypełnienie", "⚠ Wypełniono dziury: ograniczona triangulacja obwodów, liniowe wysokości. Geometria szacunkowa.")
    return combine(mesh, patch, mesh.name + " - dziury wypełnione")


def boundary_reference(top):
    # Only exterior rings define heights. Internal hole rims must not become
    # reference-height observations (they can be high up on the stockpile).
    triangles = []
    for domain in parts(top.footprint):
        base = triangulate_region(shapely.Polygon(domain.exterior), lambda xy: boundary_height(top, xy), top,
                                  'Odniesienie', '')
        if not domain.interiors:
            triangles.extend(base.points[base.faces])
            continue
        for i, poly in enumerate(base.polygons):
            region = poly.intersection(domain)
            for clipped in parts(region):
                for triangle in shapely.constrained_delaunay_triangles(clipped).geoms:
                    xy = np.array(triangle.exterior.coords)[:3]
                    triangles.append(np.column_stack((xy,plane(base,i,xy))))
    points, inverse = np.unique(np.asarray(triangles).reshape(-1,3),axis=0,return_inverse=True)
    return Mesh('Odniesienie z obwiedni',points,inverse.reshape(-1,3),top.unit,top.crs,
                notes=['⚠ Odniesienie: triangulacja ograniczona zewnętrznymi obrysami, wysokości wyłącznie ich punktów. Dziury bez wypełnienia wyłączono z dziedziny. Model szacunkowy; wnętrze hałdy nie jest używane.'],modified=True,
                crs_metadata=top.crs_metadata,user_crs=top.user_crs,axis_order=top.axis_order,axis_basis=top.axis_basis)


@dataclass(frozen=True)
class Options:
    mode: str = "A"
    level: float = 0.0
    fill_top: bool = False
    fill_bottom: bool = False


@dataclass
class Analysis:
    top: Mesh
    bottom: Mesh | None
    options: Options
    messages: list[str]
    overlap_area: float = 0
    extrapolation_area: float = 0
    omitted_bottom_holes: float = 0
    extrapolation: Mesh | None = None
    can_calculate: bool = True
    exports: dict[str, Mesh] = field(default_factory=dict)
    source_top_holes: float = 0
    spatial: dict = field(default_factory=dict)


def analyze(top, bottom=None, options=Options(), progress=lambda *_: None):
    if options.mode not in MODES:
        raise GeometryError("Nieznany tryb.")
    if not np.isfinite(options.level):
        raise GeometryError("Rzędna musi być skończoną liczbą.")
    messages = ["GÓRA: " + m for m in validate(top)]
    spatial={'top':diagnose(top)}
    progress(.1, "Analiza topologii góry")
    source_holes = sum(h.area for h in holes(top))
    exports = {}
    if options.fill_top:
        top = fill_holes(top)
        if top.modified:
            exports["Góra po wypełnieniu"] = top
            messages.extend(top.notes)
    if options.mode == "A":
        if bottom is None:
            raise GeometryError("Wczytaj model dołu.")
        messages.extend("DÓŁ: " + m for m in validate(bottom))
        spatial['bottom']=diagnose(bottom)
        messages.extend(compare(spatial['top'],spatial['bottom']))
        if top.unit != bottom.unit:
            messages.append("⚠ Metadane jednostek modeli różnią się. Wartości traktujemy jako metry.")
        if options.fill_bottom:
            bottom = fill_holes(bottom)
            if bottom.modified:
                exports["Dół po wypełnieniu"] = bottom
                messages.extend(bottom.notes)
    elif options.mode == "C":
        bottom = boundary_reference(top)
        exports["Odniesienie z obwiedni"] = bottom
        messages.extend(bottom.notes)
    else:
        bottom = None
    progress(.5, "Sprawdzanie pokrycia")
    result = Analysis(top, bottom, options, messages, exports=exports, source_top_holes=source_holes,spatial=spatial)
    if bottom is None:
        result.overlap_area = top.footprint.area
        return result
    overlap = top.footprint.intersection(bottom.footprint).area
    result.overlap_area = overlap
    tolerance = max(1e-8, top.footprint.area * 1e-10)
    if overlap <= tolerance:
        result.can_calculate = False
        messages.append("⛔ Brak pokrycia modeli. Obliczenia i ekstrapolacja zablokowane. Sprawdź pliki lub wybierz tryb C.")
        return result
    if options.mode == "A":
        # Internal bottom voids stay omitted unless explicitly filled; extrapolate exterior only.
        shells = shapely.union_all([shapely.Polygon(p.exterior) for p in parts(bottom.footprint)])
        missing = top.footprint.difference(shells)
        result.omitted_bottom_holes = top.footprint.intersection(shells.difference(bottom.footprint)).area
        if missing.area > tolerance:
            result.extrapolation_area = missing.area
            percent = missing.area / top.footprint.area * 100
            messages.append(f"⚠ Brak zewnętrznego pokrycia: {missing.area:.2f} m² ({percent:.2f}% góry). Wymagana jawna zgoda na ekstrapolację przed obliczeniem.")
            try:
                result.extrapolation = triangulate_region(missing, lambda xy: boundary_height(bottom, xy), bottom,
                    "Ekstrapolacja dołu", "⚠ Ekstrapolacja: wysokości z najbliższego odcinka obwiedni dołu, triangulacja ograniczona brakującym obszarem. Model szacunkowy, bez ograniczenia zasięgu.")
                result.exports["Dół z ekstrapolacją"] = combine(bottom, result.extrapolation, bottom.name + " - ekstrapolowany")
            except (ValueError, shapely.errors.GEOSException) as exc:
                result.can_calculate = False
                messages.append(f"⛔ Ekstrapolacja nie powiodła się: {exc}. Sprawdź dane lub wybierz tryb C (decyzja użytkownika).")
        if result.omitted_bottom_holes > tolerance:
            messages.append(f"⚠ Dziury dołu bez wypełnienia: pominiemy {result.omitted_bottom_holes:.2f} m² góry.")
    progress(1, "Analiza gotowa")
    return result


def plane(mesh, i, xy):
    """Evaluate with a local origin, avoiding cancellation at Polish CRS coordinates."""
    origin = mesh.points[mesh.faces[i, 0]]
    return (np.asarray(xy) - origin[:2]) @ mesh.gradients[i] + origin[2]


def clip_sign(vertices, positive):
    out = []
    for a, b in zip(vertices, np.roll(vertices, -1, axis=0)):
        ina, inb = (a[2] >= 0, b[2] >= 0) if positive else (a[2] <= 0, b[2] <= 0)
        if ina:
            out.append(a)
        if ina != inb:
            out.append(a + (b - a) * (a[2] / (a[2] - b[2])))
    return out


def integral(vertices):
    if len(vertices) < 3:
        return 0.0
    a = vertices[0]
    values = []
    for b, c in zip(vertices[1:-1], vertices[2:]):
        u, v = b[:2] - a[:2], c[:2] - a[:2]
        area = abs(u[0] * v[1] - u[1] * v[0]) / 2
        values.append(area * (a[2] + b[2] + c[2]) / 3)
    return fsum(values)


def signed_integral(xy, dz):
    v = np.column_stack((xy, dz))
    return integral(clip_sign(v, True)), -integral(clip_sign(v, False))


@dataclass
class Result:
    above: float
    below: float
    area: float
    omitted: float
    stats: dict
    mode: str
    messages: list[str]
    extrapolated: float
    extrapolated_percent: float
    modified_top: bool
    top_holes_omitted: float
    sources: dict

    @property
    def balance(self):
        return self.above - self.below

    def rows(self):
        return [("Objętość powyżej", self.above, "m³"), ("Objętość poniżej", self.below, "m³"),
                ("Bilans (powyżej - poniżej)", self.balance, "m³"),
                ("Pole 2D góry", self.stats["area2d"], "m²"), ("Pole 3D góry", self.stats["area3d"], "m²"),
                ("Rzędna min.", self.stats["zmin"], "m"), ("Rzędna max.", self.stats["zmax"], "m"),
                ("Pole objęte obliczeniami", self.area, "m²"), ("Pominięte pole góry", self.omitted, "m²"),
                ("Dziury góry poza modelem", self.top_holes_omitted, "m²"),
                ("Ekstrapolacja", self.extrapolated, "m²"), ("Udział ekstrapolacji", self.extrapolated_percent, "%")]


def calculate(analysis, accept_extrapolation=False, progress=lambda *_: None):
    if not analysis.can_calculate:
        raise GeometryError("Analiza nie dopuszcza obliczeń. Sprawdź komunikaty.")
    if analysis.extrapolation_area and not accept_extrapolation:
        raise GeometryError("Wymagana jawna zgoda na ekstrapolację brakującego obszaru.")
    top, bottom = analysis.top, analysis.bottom
    above, below, areas = [], [], []
    subtotals = []
    def flush():
        subtotals.append((fsum(above), fsum(below), fsum(areas)))
        above.clear()
        below.clear()
        areas.clear()
    if bottom is None:
        # Full source triangles, exact split by the zero contour of height-level.
        for i, face in enumerate(top.faces):
            t = top.points[face]
            a, b = signed_integral(t[:, :2], t[:, 2] - analysis.options.level)
            above.append(a)
            below.append(b)
            if i % 1000 == 0:
                flush()
                progress(i / len(top.faces), "Całkowanie względem rzędnej")
        area = top.stats["area2d"]
    else:
        references = [bottom] + ([analysis.extrapolation] if analysis.extrapolation is not None else [])
        total = len(top.faces) * len(references)
        # Bounded batches prevent materializing every pair on very large TINs.
        for layer, ref in enumerate(references):
            for start in range(0, len(top.faces), 512):
                src, dst = ref.tree.query(top.polygons[start:start + 512], predicate="intersects")
                for local, j in zip(src, dst):
                    i = start + int(local)
                    overlap = top.polygons[i].intersection(ref.polygons[j])
                    for p in parts(overlap):
                        if p.area <= 1e-14:
                            continue
                        xy = np.array(p.exterior.coords)[:-1]
                        dz = plane(top, i, xy) - plane(ref, j, xy)
                        a, b = signed_integral(xy, dz)
                        above.append(a)
                        below.append(b)
                        areas.append(p.area)
                progress((layer * len(top.faces) + min(start + 512, len(top.faces))) / total,
                         "Przecięcia trójkątów i całkowanie")
                flush()
        area = fsum(s[2] for s in subtotals)
    flush()
    omitted = max(0, top.stats["area2d"] - area)
    messages = list(analysis.messages)
    if bottom is None:
        messages.append(f"Odniesienie poziome: {analysis.options.level:.6f} m.")
    if omitted > max(1e-8, top.stats["area2d"] * 1e-10):
        messages.append(f"⚠ WYNIK CZĘŚCIOWY: poza obliczeniami {omitted:.2f} m² istniejącej góry.")
    if analysis.source_top_holes and not analysis.options.fill_top:
        messages.append(f"⚠ Dziury góry ({analysis.source_top_holes:.2f} m²) nie należą do obliczonego modelu. Wynik nie opisuje pełnego obszaru obwiedni.")
    if top.modified:
        messages.append("⚠ Pola i skrajne rzędne dotyczą góry po wypełnieniu dziur.")
    if analysis.extrapolation is not None:
        messages.extend(analysis.extrapolation.notes)
    progress(1, "Obliczenia zakończone")
    return Result(fsum(s[0] for s in subtotals), fsum(s[1] for s in subtotals), area, omitted, top.stats, analysis.options.mode, messages,
                  analysis.extrapolation_area, analysis.extrapolation_area / top.footprint.area * 100,
                  top.modified, analysis.source_top_holes if not analysis.options.fill_top else 0,
                  {"góra": f"{top.source} | {top.name}", "dół": f"{bottom.source} | {bottom.name}" if bottom else "rzędna"})
