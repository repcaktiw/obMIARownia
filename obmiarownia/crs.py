"""Offline horizontal CRS plausibility, never a transformation of the model.

Policies (not EPSG validity limits): 0.25 degree soft area margin, 80% of a
deterministic sample required for a candidate. See docs/CRS.md for limitations.
"""
from copy import copy
from dataclasses import dataclass
from functools import lru_cache
import json
import re
import numpy as np
from pyproj import CRS, Transformer, network

network.set_network_enabled(False)
SUPPORTED = {f'EPSG:{code}': f'PL-2000 pas {zone} — EPSG:{code}'
             for code,zone in zip(range(2176,2180),range(5,9))}
SUPPORTED['EPSG:2180'] = 'PL-1992 — EPSG:2180'
SOFT_MARGIN_DEGREES = .25
MIN_SAMPLE_SUPPORT = .8
SAMPLE_LIMIT = 2048
CHUNK_SIZE = 65536
AXES = {'NE': 'N E H (X=północ, Y=wschód)', 'EN': 'E N H (pierwsza=wschód)'}
# Stable on-disk LandXML identifier shared with existing SaiyanPile exports.
# This is a data-format identifier, not the application brand.
FEATURE_CODE = 'SaiyanPileSpatialReference'


@dataclass(frozen=True)
class Declaration:
    code: str | None = None
    records: tuple[str, ...] = ()
    codes: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


def parse_metadata(records):
    """Only exact authority identifiers or valid equivalent WKT are declarations.

    Labels containing substrings like '2000', '2180' or 'EPSG:2180 copy' do
    not identify a CRS. All original attributes/text are retained verbatim.
    """
    network.set_network_enabled(False)
    codes, warnings = set(), []
    for record in records:
        value = json.loads(record)
        tokens = [(key.lower(),text) for key,text in value.get('attributes',{}).items()]
        if value.get('text','').strip():
            tokens.append(('text',value['text']))
        for key,text in tokens:
            text = text.strip()
            if key not in ('epsg','epsgcode','name','ogcwktcode','ogcwkt','wkt','text'):
                continue
            numeric = re.fullmatch(r'\d+',text) if key in ('epsg','epsgcode') else None
            authority = re.fullmatch(r'EPSG\s*:\s*(\d+)',text,re.I)
            urn = re.fullmatch(r'urn:ogc:def:crs:EPSG:(?:[^:]*):(\d+)',text,re.I)
            url = re.fullmatch(r'https?://www\.opengis\.net/def/crs/EPSG/[^/]+/(\d+)',text,re.I)
            match = authority or urn or url
            if numeric or match:
                codes.add('EPSG:'+(numeric.group(0) if numeric else match.group(1)))
            elif re.match(r'(?:PROJCS|PROJCRS|BOUNDCRS|COMPOUNDCRS|GEOGCS|GEOGCRS)\s*\[',text,re.I):
                try:
                    definition = CRS.from_wkt(text)
                    epsg = definition.to_epsg(min_confidence=100)
                    # WKT1 loses native axis/conversion information. Compare
                    # against the local definition in the SAME dialect, not a
                    # name match or just a nested AUTHORITY identifier.
                    matches=[]
                    for supported in SUPPORTED:
                        reference=CRS.from_user_input(supported)
                        equal=definition.equals(reference,ignore_axis_order=True)
                        if re.match(r'PROJCS\s*\[',text,re.I):
                            equal |= definition.equals(CRS.from_wkt(reference.to_wkt('WKT1_GDAL')),ignore_axis_order=True)
                        if equal:
                            matches.append(supported)
                    root_id=definition.to_json_dict().get('id',{})
                    claimed=f'EPSG:{root_id.get("code")}' if root_id.get('authority')=='EPSG' else None
                    if len(matches)==1 and (claimed is None or claimed==matches[0]):
                        codes.add(matches[0])
                    elif epsg is not None and f'EPSG:{epsg}' not in SUPPORTED:
                        codes.add(f'EPSG:{epsg}')
                    else:
                        raise ValueError('WKT nie identyfikuje jednoznacznie EPSG')
                except (ValueError,RuntimeError):
                    warnings.append('Nie udało się jednoznacznie rozpoznać definicji WKT.')
            elif key in ('epsg','epsgcode'):
                warnings.append('Nieprawidłowy jawny identyfikator EPSG w metadanych.')
    if len(codes)>1:
        warnings.append('Sprzeczne identyfikatory CRS w metadanych: '+', '.join(sorted(codes))+'.')
    if any(code not in SUPPORTED for code in codes):
        warnings.append('Metadane wskazują układ spoza pięciu obsługiwanych CRS.')
    code = next(iter(codes)) if len(codes)==1 and not warnings else None
    if records and not codes and not warnings:
        warnings.append('Metadane są opisowe lub niejednoznaczne; nie przypisano EPSG.')
    return Declaration(code,tuple(records),tuple(sorted(codes)),tuple(dict.fromkeys(warnings)))


@lru_cache(maxsize=5)
def definition(code):
    network.set_network_enabled(False)
    crs=CRS.from_user_input(code)
    # Inverse conversion within the native datum avoids grids/datum assumptions.
    inverse=Transformer.from_crs(crs,crs.geodetic_crs,always_xy=True)
    forward=Transformer.from_crs(crs.geodetic_crs,crs,always_xy=True)
    west,south,east,north=crs.area_of_use.bounds
    m=SOFT_MARGIN_DEGREES
    envelope=forward.transform_bounds(west-m,south-m,east+m,north+m,densify_pts=21)
    return crs,inverse,envelope


def sample_coordinates(points):
    """Bounded allocations; scan full XY range, retaining actual extreme points."""
    low=np.full(2,np.inf); high=np.full(2,-np.inf)
    extreme=np.zeros((2,2),dtype=np.int64)
    for start in range(0,len(points),CHUNK_SIZE):
        block=points[start:start+CHUNK_SIZE,:2]
        for axis in (0,1):
            lo=int(np.argmin(block[:,axis])); hi=int(np.argmax(block[:,axis]))
            if block[lo,axis]<low[axis]:
                low[axis]=block[lo,axis]; extreme[0,axis]=start+lo
            if block[hi,axis]>high[axis]:
                high[axis]=block[hi,axis]; extreme[1,axis]=start+hi
    indices=np.unique(np.r_[np.linspace(0,len(points)-1,min(len(points),SAMPLE_LIMIT),dtype=np.int64),extreme.ravel()])
    return points[indices,:2],low,high


@dataclass(frozen=True)
class Candidate:
    code: str
    axis_order: str
    sample_count: int
    inside: int
    near_boundary: int
    outside: int
    longitude_range: tuple[float,float]
    latitude_range: tuple[float,float]

    @property
    def explanation(self):
        zone = int(self.code.split(':')[1])-2171 if self.code!='EPSG:2180' else None
        prefix = f'Pełna współrzędna E zawiera prefiks pasa {zone}; ' if zone else 'Obie współrzędne mieszczą się w obwiedni wyprowadzonej z definicji PL-1992; '
        return (prefix+f'odwrotne rzutowanie PROJ: {self.inside} punktów próby w obszarze stosowania, '
                f'{self.near_boundary} przy granicy, {self.outside} poza nim. '
                f'λ {self.longitude_range[0]:.5f}…{self.longitude_range[1]:.5f}°, '
                f'φ {self.latitude_range[0]:.5f}…{self.latitude_range[1]:.5f}° (datum CRS).')


@dataclass
class Diagnosis:
    declared: str | None
    user: str | None
    axis_order: str
    axis_basis: str
    candidates: list[Candidate]
    status: str
    warnings: list[str]
    raw_metadata: tuple[str,...]
    span: tuple[float,float]
    sample_count: int

    def lines(self):
        lines=[self.status, f'Układ zadeklarowany: {self.declared or "brak jednoznacznej deklaracji"}',
               f'Układ wskazany przez użytkownika: {self.user or "nie wskazano"}',
               f'Interpretacja zapisu: {AXES[self.axis_order]}; podstawa: {self.axis_basis}.',
               'Wewnętrznie zawsze E N H. Bez automatycznej transformacji XY/H.',
               f'Rozpiętość wewnętrznych E/N: {self.span[0]:.3f} / {self.span[1]:.3f} m; próba {self.sample_count} punktów.']
        if not self.candidates:
            lines.append('Propozycje: nie rozpoznano.')
        for candidate in self.candidates:
            lines += [f'Sugestia: {candidate.code}, zapis {candidate.axis_order}.',candidate.explanation]
        lines += self.warnings
        if self.raw_metadata:
            lines += ['Oryginalna treść metadanych CRS:',*self.raw_metadata]
        lines.append('Szacowanie nie potwierdza CRS. Próba i prostokąt obszaru stosowania nie sprawdzają każdego punktu ani dokładnej granicy kraju. Bufor 0,25° jest tolerancją diagnostyczną.')
        return lines


def diagnose(mesh):
    network.set_network_enabled(False)
    metadata=mesh.crs_metadata or Declaration(mesh.crs)
    sample,low,high=sample_coordinates(mesh.points)
    candidates=[]; warnings=list(metadata.warnings)
    metric=mesh.unit in (None,'meter','metre','m')
    if mesh.unit is None:
        warnings.append('Brak jednostki w metadanych: do diagnostyki przyjęto metry, bez przeliczenia wartości.')
    if not metric:
        warnings.append('Sugestie CRS wyłączono: jednostki wejściowe nie są metrami. Współrzędnych nie przeliczono.')
    for order in ('NE','EN') if metric else ():
        xy=sample if order==mesh.axis_order else sample[:,::-1]
        for code in SUPPORTED:
            crs,inverse,envelope=definition(code)
            west,south,east,north=crs.area_of_use.bounds
            e,n=xy[:,0],xy[:,1]
            x0,y0,x1,y1=envelope
            pre=(e>=x0)&(e<=x1)&(n>=y0)&(n<=y1)
            if code!='EPSG:2180':
                zone=int(code.split(':')[1])-2171
                pre &= (np.floor(e/1e6)==zone)
            # Outlying points are checked after inverse projection too.
            if np.mean(pre)<MIN_SAMPLE_SUPPORT:
                continue
            lon,lat=inverse.transform(e,n)
            lon,lat=np.asarray(lon),np.asarray(lat)
            inside=np.isfinite(lon)&np.isfinite(lat)&(lon>=west)&(lon<=east)&(lat>=south)&(lat<=north)
            m=SOFT_MARGIN_DEGREES
            soft=np.isfinite(lon)&np.isfinite(lat)&(lon>=west-m)&(lon<=east+m)&(lat>=south-m)&(lat<=north+m)&pre
            if np.mean(soft)<MIN_SAMPLE_SUPPORT:
                continue
            plausible=soft
            candidates.append(Candidate(code,order,len(sample),int(inside.sum()),int((soft&~inside).sum()),int((~soft).sum()),
                                        (float(lon[plausible].min()),float(lon[plausible].max())),
                                        (float(lat[plausible].min()),float(lat[plausible].max()))))
    selected=[c for c in candidates if c.axis_order==mesh.axis_order]
    codes={c.code for c in selected}
    ambiguous_axes=len({c.axis_order for c in candidates})>1 and mesh.axis_basis not in ('user','file')
    conflict=metric and bool(metadata.code and metadata.code not in codes)
    if conflict:
        status='Niezgodność deklaracji i współrzędnych'
        warnings.append('Deklaracja nie pasuje do wybranej interpretacji osi; nie zmieniono współrzędnych.')
    elif len(codes)>1 or ambiguous_axes or len(metadata.codes)>1:
        status='Niejednoznaczny — kilka możliwości'
    elif metadata.code and not metric:
        status='Nie oceniono — jednostki inne niż metry'
    elif metadata.code:
        status='Zadeklarowany — wartości wyglądają wiarygodnie'
    elif candidates:
        status='Prawdopodobny — wymaga potwierdzenia'
    else:
        status='Nie rozpoznano'
    if ambiguous_axes:
        warnings.append('Niejednoznaczna kolejność osi: obie interpretacje dają wiarygodne położenia. Wybierz interpretację ręcznie.')
    if candidates and not selected:
        warnings.append('Sugestia wymaga innej kolejności osi. Model nie został automatycznie zmieniony.')
    if any(c.outside for c in candidates):
        warnings.append('W próbie lub punktach skrajnych występują wartości odstające; sugestia nie opisuje wszystkich danych.')
    if any(c.near_boundary for c in candidates):
        warnings.append('Część próby leży przy granicy obszaru stosowania; bufor nie stanowi rozszerzenia ważności CRS.')
    if mesh.user_crs:
        warnings.append('Ręczny wybór jest deklaracją użytkownika, a nie potwierdzeniem poprawności danych.')
        if mesh.user_crs not in codes:
            warnings.append('Wybór użytkownika jest sprzeczny z sugestiami dla wybranej kolejności osi.')
        if metadata.code and mesh.user_crs!=metadata.code:
            warnings.append('Wybór użytkownika różni się od deklaracji pliku.')
    return Diagnosis(metadata.code,mesh.user_crs,mesh.axis_order,mesh.axis_basis,candidates,status,warnings,
                     metadata.records,tuple(map(float,high-low)),len(sample))


def with_interpretation(mesh, user_crs=None, axis_order=None):
    """Explicit choices only. CRS selection shares geometry; axis change copies XY."""
    if user_crs is not None and user_crs not in SUPPORTED:
        raise ValueError('Nieobsługiwany ręczny wybór CRS.')
    order=axis_order or mesh.axis_order
    if order not in AXES:
        raise ValueError('Nieobsługiwana kolejność osi.')
    if order!=mesh.axis_order:
        from .model import Mesh
        return Mesh(mesh.name,mesh.points[:,[1,0,2]],mesh.faces,mesh.unit,mesh.crs,mesh.source,
                    list(mesh.notes),mesh.modified,mesh.crs_metadata,user_crs,order,'user')
    chosen=copy(mesh)
    chosen.user_crs=user_crs
    if axis_order is not None:
        chosen.axis_basis='user'
    return chosen


def compare(top,bottom):
    lines=[]
    lines.append(f'CRS: Wybory użytkownika: góra {top.user or "nie wskazano"}, dół {bottom.user or "nie wskazano"}.')
    if top.declared and bottom.declared:
        if top.declared!=bottom.declared:
            lines.append(f'CRS: Różne deklaracje plików: góra {top.declared}, dół {bottom.declared}.')
    else:
        lines.append('CRS: Układy zadeklarowane nie są ustalone dla obu modeli. Brak informacji nie oznacza rozpoznanej różnicy układów.')
    a,b=top.user or top.declared,bottom.user or bottom.declared
    if a and b:
        lines.append(f'CRS: Porównanie deklaracji/wyborów: {a} / {b}. '+('Różne układy — sprawdź dane.' if a!=b else 'Zgodne oznaczenia nie potwierdzają poprawności danych.'))
    sa={c.code for c in top.candidates if c.axis_order==top.axis_order}
    sb={c.code for c in bottom.candidates if c.axis_order==bottom.axis_order}
    if sa and sb and sa.isdisjoint(sb):
        lines.append('CRS: Sugestie góry i dołu są różne; pozostają niepotwierdzonymi hipotezami.')
    lines.append('CRS: Rzeczywiste pokrycie XY jest sprawdzane osobno. Nakładające się XY nie dowodzą zgodności układu wysokościowego. Bez transformacji XY i wysokości.')
    return lines
