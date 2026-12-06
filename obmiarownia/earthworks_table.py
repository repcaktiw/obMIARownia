"""Earthworks table from supplied areas; no TIN or profile calculations.

Stations and interval distances are in m, areas in m² and volumes in m³.
Each interval belongs to its END section row; the first row has no interval.
Missing measurements explicitly contribute zero areas, with diagnostics on
the section and both adjoining intervals. Balance is fill minus cut.
"""
from collections.abc import Iterable
from dataclasses import dataclass
from math import fsum, isfinite


MISSING_MEASUREMENT = 'missing_measurement'


class EarthworksTableError(ValueError):
    """Invalid supplied section areas, order or unrepresentable result."""


@dataclass(frozen=True)
class SectionDiagnostic:
    code: str
    message: str


@dataclass(frozen=True)
class SectionAreas:
    """Supplied station [m], cut/fill areas [m²] and measurement status.

    ``measurement_missing`` is explicit, never inferred from zero areas or
    diagnostic text. If true, effective areas are zero; supplied values are
    still validated and preserved in the resulting row's ``source``.
    """
    station: float
    cut_area: float
    fill_area: float
    diagnostics: tuple[SectionDiagnostic, ...] = ()
    measurement_missing: bool = False


@dataclass(frozen=True)
class SectionDiagnosticRef:
    """An interval diagnostic with its originating section (zero-based index)."""
    section_index: int
    station: float
    diagnostic: SectionDiagnostic


@dataclass(frozen=True)
class EarthworksInterval:
    station_start: float
    station_end: float
    distance: float
    mean_cut_area: float
    mean_fill_area: float
    cut_volume: float
    fill_volume: float
    diagnostics: tuple[SectionDiagnosticRef, ...]


@dataclass(frozen=True)
class EarthworksRow:
    source: SectionAreas
    station: float
    cut_area: float
    fill_area: float
    measurement_missing: bool
    diagnostics: tuple[SectionDiagnostic, ...]
    interval: EarthworksInterval | None


@dataclass(frozen=True)
class EarthworksTable:
    rows: tuple[EarthworksRow, ...]
    total_cut_volume: float
    total_fill_volume: float

    @property
    def balance(self) -> float:
        """Fill minus cut [m³]: positive means predominance of fill."""
        return self.total_fill_volume - self.total_cut_volume

    @property
    def balance_decision_required(self) -> None:
        """Compatibility with the initial table API; sign is now established."""
        return None


def _finite(value, label):
    if isinstance(value, bool):
        raise EarthworksTableError(f'{label}: wymagana liczba, nie wartość logiczna.')
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise EarthworksTableError(f'{label}: wymagana skończona liczba.') from exc
    if not isfinite(number):
        raise EarthworksTableError(f'{label}: wymagana skończona liczba.')
    return number


def _section(section, index):
    label = f'Przekrój {index + 1}'
    if not isinstance(section, SectionAreas):
        raise EarthworksTableError(f'{label}: wymagany obiekt SectionAreas.')
    station = _finite(section.station, f'{label}, pikieta [m]')
    cut = _finite(section.cut_area, f'{label}, pole wykopu [m²]')
    fill = _finite(section.fill_area, f'{label}, pole nasypu [m²]')
    if cut < 0 or fill < 0:
        raise EarthworksTableError(f'{label}: pola muszą być nieujemne.')
    if type(section.measurement_missing) is not bool:
        raise EarthworksTableError(f'{label}: measurement_missing musi być wartością logiczną.')
    if not isinstance(section.diagnostics, tuple) or any(
        not isinstance(item, SectionDiagnostic)
        or not isinstance(item.code, str) or not item.code.strip()
        or not isinstance(item.message, str) or not item.message.strip()
        for item in section.diagnostics
    ):
        raise EarthworksTableError(f'{label}: diagnostyka wymaga krotki SectionDiagnostic z kodem i treścią.')
    diagnostics = section.diagnostics
    if section.measurement_missing:
        cut = fill = 0.0
        if not any(item.code == MISSING_MEASUREMENT for item in diagnostics):
            diagnostics += (SectionDiagnostic(
                MISSING_MEASUREMENT,
                'Całkowity brak pomiaru: przyjęto pola wykopu i nasypu równe 0 m².',
            ),)
    return station, cut, fill, diagnostics


def _total(values, label):
    try:
        return _finite(fsum(values), label)
    except OverflowError as exc:
        raise EarthworksTableError(f'{label}: przekroczono zakres liczbowy float64.') from exc


def _mean(first, second):
    total = first + second
    # Both inputs are nonnegative. Preserve tiny areas while avoiding overflow
    # of their sum when the mean itself remains representable.
    return total / 2 if isfinite(total) else first / 2 + second / 2


def build_earthworks_table(sections: Iterable[SectionAreas]) -> EarthworksTable:
    """Calculate an ordered, nonempty table using the average-end-area method.

    Input must have strictly increasing finite stations and finite nonnegative
    areas. Nothing is sorted, merged or rounded. No station tolerance is used.
    The first row's ``interval`` is None, including for a singleton table.
    Missing measurements contribute zero, without skipping adjacent intervals.
    All endpoint diagnostics are linked to each adjoining interval.
    Computation uses float64 and rejects nonfinite intermediate/final results.
    """
    try:
        sections = iter(sections)
    except TypeError as exc:
        raise EarthworksTableError('Wymagany uporządkowany zbiór SectionAreas.') from exc
    rows = []
    for index, source in enumerate(sections):
        station, cut, fill, diagnostics = _section(source, index)
        interval = None
        if rows:
            previous = rows[-1]
            distance = _finite(station - previous.station, f'Odcinek {index}, odległość [m]')
            if distance <= 0:
                raise EarthworksTableError(
                    f'Przekrój {index + 1}: pikiety muszą być ściśle rosnące; '
                    'długość odcinka musi być dodatnia.')
            mean_cut = _mean(previous.cut_area, cut)
            mean_fill = _mean(previous.fill_area, fill)
            cut_volume = _finite(mean_cut * distance, f'Odcinek {index}, wykop [m³]')
            fill_volume = _finite(mean_fill * distance, f'Odcinek {index}, nasyp [m³]')
            refs = tuple(
                SectionDiagnosticRef(section_index, row_station, diagnostic)
                for section_index, row_station, notices in (
                    (index - 1, previous.station, previous.diagnostics),
                    (index, station, diagnostics),
                )
                for diagnostic in notices
            )
            interval = EarthworksInterval(previous.station, station, distance,
                                         mean_cut, mean_fill, cut_volume, fill_volume, refs)
        rows.append(EarthworksRow(source, station, cut, fill,
                                 source.measurement_missing, diagnostics, interval))
    if not rows:
        raise EarthworksTableError('Wymagany co najmniej jeden przekrój.')
    return EarthworksTable(
        tuple(rows),
        _total((row.interval.cut_volume for row in rows[1:]), 'Suma wykopu [m³]'),
        _total((row.interval.fill_volume for row in rows[1:]), 'Suma nasypu [m³]'),
    )
