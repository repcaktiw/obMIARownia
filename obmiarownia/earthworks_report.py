"""Shared, immutable report data copied from results; no calculations or I/O.

An interval belongs to its END station. A missing table remains missing: we
never connect usable sections across an unresolved section or invent totals.
"""
from dataclasses import dataclass
from datetime import date
from pathlib import PureWindowsPath

from .cross_section_ui import format_chainage
from .earthworks_process import EarthworksRun
from .earthworks_snapshot import EarthworksSnapshot


MISSING = '—'
TITLE = 'RAPORT Z OBLICZEŃ ROBÓT ZIEMNYCH'
HEADERS = ('Pikietaż', 'Odległość\n[m]', 'Wykop w przekroju\n[m²]',
           'Nasyp w przekroju\n[m²]', 'Śr. wykop\n[m²]', 'Śr. nasyp\n[m²]',
           'Wykop\n[m³]', 'Nasyp\n[m³]')


@dataclass(frozen=True)
class ReportRow:
    station: float
    distance: float | None
    cut_area: float | None
    fill_area: float | None
    mean_cut_area: float | None
    mean_fill_area: float | None
    cut_volume: float | None
    fill_volume: float | None

    @property
    def values(self):
        return (self.station, self.distance, self.cut_area, self.fill_area,
                self.mean_cut_area, self.mean_fill_area, self.cut_volume, self.fill_volume)


@dataclass(frozen=True)
class EarthworksReport:
    generated_on: date
    section_range: str
    axis: str
    measurement: str
    reference: str
    rows: tuple[ReportRow, ...]
    total_cut_volume: float | None
    total_fill_volume: float | None


def _source_label(name, source):
    # Both Windows and POSIX paths, including Mesh's "file | surface" spelling.
    filename = PureWindowsPath((source or '').partition(' | ')[0]).name
    name = name.strip() if name else ''
    if filename and name and name != filename:
        return f'{filename} ({name})'
    return filename or name or MISSING


def build_report(result, *, generated_on=None):
    """Use effective engine areas/intervals, never rounded GUI table strings.

    Incomplete results can show available areas, with blank unavailable rows
    and no interval results/totals. measurement_missing is a REAL engine zero,
    not an exclusion. The current model has no whole-section exclusion flag.
    """
    if not isinstance(result, (EarthworksRun, EarthworksSnapshot)) or not result.sections:
        raise ValueError('Brak wyników przekrojów do raportu. Wykonaj obliczenia lub otwórz projekt.')
    snapshot = isinstance(result, EarthworksSnapshot)
    models = (result.axis.info, result.measurement if snapshot else result.measurement_model,
              result.reference if snapshot else result.reference_model)
    labels = dict(zip(('axis', 'measurement', 'reference'),
                      (_source_label(m.name, m.source) for m in models)))
    if snapshot:
        files = {f.file_id: f for f in result.inputs.files}
        for selection in result.inputs.selections:
            file = files.get(selection.file_id)
            if file:
                labels[selection.role] = _source_label(selection.element_name, file.original_name)
    table = result.table
    if table is not None and (len(table.rows) != len(result.sections) or any(
            r.station != s.station for r, s in zip(table.rows, result.sections))):
        raise ValueError('Tabela wyników nie odpowiada przekrojom. Nie można utworzyć raportu.')
    rows = []
    for index, section in enumerate(result.sections):
        effective = table.rows[index] if table else section.areas
        interval = table.rows[index].interval if table else None
        rows.append(ReportRow(section.station,
            interval.distance if interval else None,
            effective.cut_area if effective else None, effective.fill_area if effective else None,
            *(getattr(interval, key) if interval else None for key in
              ('mean_cut_area', 'mean_fill_area', 'cut_volume', 'fill_volume'))))
    return EarthworksReport(generated_on or date.today(),
        f'{format_chainage(result.settings.start)} – {format_chainage(result.settings.end)}',
        labels['axis'], labels['measurement'], labels['reference'], tuple(rows),
        table.total_cut_volume if table else None, table.total_fill_volume if table else None)
