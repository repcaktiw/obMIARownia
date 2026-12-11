from dataclasses import dataclass, field
from functools import cached_property
import numpy as np
import shapely


class GeometryError(ValueError):
    """Dane nie pozwalają na wiarygodne obliczenie."""


@dataclass
class Mesh:
    name: str
    points: np.ndarray  # E, N, H; float64
    faces: np.ndarray  # int64, source connectivity
    unit: str | None = None
    crs: str | None = None
    source: str = ""
    notes: list[str] = field(default_factory=list)
    modified: bool = False
    crs_metadata: object = None  # Declaration; kept separate from user choice
    user_crs: str | None = None
    axis_order: str = 'NE'  # order of the input triplet; internal points are E,N,H
    axis_basis: str = 'standard'  # default LandXML convention, file extension, or user

    def __post_init__(self):
        self.points = np.asarray(self.points, dtype=np.float64).reshape(-1, 3)
        self.faces = np.asarray(self.faces, dtype=np.int64).reshape(-1, 3)
        if not len(self.faces) or not len(self.points):
            raise GeometryError("Pusta powierzchnia: brak punktów lub trójkątów TIN.")
        if not np.isfinite(self.points).all():
            raise GeometryError("Współrzędne zawierają NaN lub nieskończoność.")
        if self.faces.min() < 0 or self.faces.max() >= len(self.points):
            raise GeometryError("Trójkąt odwołuje się do nieistniejącego punktu.")
        # Bound temporary allocations for million-face models; same XY rule.
        for start in range(0,len(self.faces),65536):
            t = self.points[self.faces[start:start+65536], :2]
            u,v = t[:,1]-t[:,0],t[:,2]-t[:,0]
            if np.any(np.abs(u[:,0]*v[:,1]-u[:,1]*v[:,0]) <= 1e-12):
                raise GeometryError("Zdegenerowany trójkąt w XY. Popraw plik przed obliczeniami.")
        # Arrays are immutable: cached geometry and analysis cannot silently go stale.
        self.points.setflags(write=False)
        self.faces.setflags(write=False)

    @cached_property
    def polygons(self):
        return shapely.polygons(self.points[self.faces, :2])

    @cached_property
    def tree(self):
        return shapely.STRtree(self.polygons)

    @cached_property
    def gradients(self):
        t = self.points[self.faces]
        return np.linalg.solve(t[:, 1:, :2] - t[:, :1, :2],
                               (t[:, 1:, 2] - t[:, :1, 2])[..., None])[..., 0]

    @cached_property
    def footprint(self):
        return shapely.union_all(self.polygons)

    @cached_property
    def stats(self):
        t = self.points[self.faces]
        cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        z = self.points[np.unique(self.faces), 2]
        return dict(points=len(self.points), triangles=len(self.faces),
                    area2d=float(np.abs(cross[:, 2]).sum() / 2),
                    area3d=float(np.linalg.norm(cross, axis=1).sum() / 2),
                    zmin=float(z.min()), zmax=float(z.max()))


def parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    return [p for g in geometry.geoms for p in parts(g)] if hasattr(geometry, "geoms") else []


def holes(mesh):
    return [shapely.Polygon(ring) for p in parts(mesh.footprint) for ring in p.interiors]


def validate(mesh):
    messages = list(mesh.notes)
    area = mesh.stats["area2d"]
    if area - mesh.footprint.area > max(1e-8, area * 1e-10):
        raise GeometryError("Trójkąty nakładają się w XY (lub są powielone). Wynik byłby wielokrotnie liczony.")
    # Matching XY with distinct heights is not a single-valued terrain.
    used = mesh.points[np.unique(mesh.faces)]
    xy, inverse = np.unique(used[:, :2], axis=0, return_inverse=True)
    lo = np.full(len(xy), np.inf)
    hi = np.full(len(xy), -np.inf)
    np.minimum.at(lo, inverse, used[:, 2])
    np.maximum.at(hi, inverse, used[:, 2])
    if np.any(hi - lo > 1e-7):
        raise GeometryError("Punkty o tych samych XY mają różne wysokości. Model nie jest jednoznacznym TIN.")
    if not shapely.coverage_is_valid(mesh.polygons):
        # T-junctions can be valid 2.5D terrain if both sides agree in height.
        for start in range(0, len(mesh.faces), 512):
            src, dst = mesh.tree.query(mesh.polygons[start:start+512], predicate='intersects')
            for local,j in zip(src,dst):
                i = start + int(local)
                if i >= j:
                    continue
                seam = mesh.polygons[i].intersection(mesh.polygons[j])
                xy_seam = shapely.get_coordinates(seam)
                if not len(xy_seam):
                    continue
                a,b = mesh.points[mesh.faces[i,0]],mesh.points[mesh.faces[j,0]]
                za = (xy_seam-a[:2]) @ mesh.gradients[i] + a[2]
                zb = (xy_seam-b[:2]) @ mesh.gradients[j] + b[2]
                if np.any(np.abs(za-zb) > 1e-6):
                    raise GeometryError('Niezgodne wysokości na styku trójkątów (nieciągła powierzchnia). Napraw TIN.')
        messages.append('⚠ Krawędzie mają dodatkowe węzły na stykach (T). Sprawdzono zgodność wysokości do 0,000001 m; obrys i dziury wyznaczono z unii XY.')
    if len(parts(mesh.footprint)) > 1:
        messages.append("⚠ Model ma rozłączne części. Przerwy otwarte do zewnętrza nie są rozpoznawane jako dziury.")
    n = len(holes(mesh))
    if n:
        messages.append(f"⚠ Wykryto {n} zamkniętych dziur; pole {sum(p.area for p in holes(mesh)):.2f} m². Bez zgody pozostaną pominięte.")
    unused = len(mesh.points) - len(np.unique(mesh.faces))
    if unused:
        messages.append(f"ℹ Nieużywane punkty: {unused}. Nie wpływają na pola i skrajne rzędne.")
    if mesh.unit not in ("meter", "metre", "m"):
        messages.append(f"⚠ Jednostka: {mesh.unit or 'nieznana'}. Wartości są traktowane jako metry, bez przeliczenia.")
    return messages
