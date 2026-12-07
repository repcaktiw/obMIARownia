"""Report regression: physical results, archive-only export and real file content."""
from dataclasses import replace
from datetime import date
from unittest.mock import Mock, patch

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from obmiarownia.earthworks_process import run_earthworks
from obmiarownia.earthworks_report import build_report, HEADERS, TITLE
from obmiarownia.earthworks_report_export import export_pdf, export_xlsx, NUMBER_FORMAT, CHAINAGE_FORMAT
from obmiarownia.earthworks_snapshot import snapshot_from_run, SnapshotContext, BoundaryProvenance, FileReference, SourceSelection
from obmiarownia.project_file import save_project, load_project
from obmiarownia.report import number
from obmiarownia.cross_section_ui import format_chainage
from test_earthworks_snapshot import axis, boxes, no_calculations_or_sources
from test_earthworks_process import straight_axis, rectangles


def physical_run(tmp_path, *, height=1.23456789012345):
    return run_earthworks(axis(tmp_path), boxes([(-1,11,0,10)], lambda n:height),
                          boxes([(-1,11,0,10)]), 0,10,5)


def test_effective_results_precision_date_and_rounded_sum(tmp_path):
    run = physical_run(tmp_path, height=.000149)
    report = build_report(run)
    assert report.generated_on == date.today()
    assert report.section_range == '0+000.00 – 0+010.00'
    assert report.rows[0].distance is None
    assert report.rows[0].cut_area == 0
    assert report.rows[0].fill_volume is None
    assert report.rows[1].fill_area == run.table.rows[1].fill_area
    assert report.rows[1].mean_fill_area == run.table.rows[1].interval.mean_fill_area
    assert report.total_fill_volume == run.table.total_fill_volume
    assert sum(round(row.fill_volume, 2) for row in report.rows[1:]) != round(report.total_fill_volume, 2)


def test_missing_measurement_is_engine_zero_with_both_intervals(tmp_path):
    run = run_earthworks(straight_axis(tmp_path),
        rectangles([(-1,1,0,10,1),(49,51,0,10,2)]), rectangles([(-1,51,0,10,0)]),0,50,25)
    report = build_report(run)
    assert report.rows[1].fill_area == report.rows[1].cut_area == 0
    assert [r.fill_volume for r in report.rows] == [None,125,250]
    assert report.total_fill_volume == 375


def test_unresolved_section_is_blank_no_joining_or_invented_totals(tmp_path):
    run = run_earthworks(straight_axis(tmp_path), rectangles([(-1,51,0,10,1)]),
        rectangles([(-1,1,0,10,0),(49,51,0,10,0)]),0,50,25)
    assert run.table is None
    report = build_report(run)
    assert report.rows[1].values == (25, None, None, None, None, None, None, None)
    assert report.rows[0].fill_area == report.rows[2].fill_area == 10
    assert all(r.distance is None and r.fill_volume is None for r in report.rows)
    assert report.total_cut_volume is report.total_fill_volume is None
    path = tmp_path/'incomplete.xlsx'
    export_xlsx(report,path)
    ws = load_workbook(path).active
    assert [ws.cell(14,c).value for c in range(2,9)] == [None]*7
    assert ws['G16'].value == ws['H16'].value == '—'
    pdf = tmp_path/'incomplete.pdf'
    export_pdf(report,pdf)
    text = ''.join(p.extract_text() for p in PdfReader(pdf).pages)
    assert '0+025.00' in text and 'SUMA' in text and '—' in text


@pytest.mark.parametrize('kind', ['disconnected', 'extension'])
def test_gap_and_extension_keep_engine_results_without_diagnostics(tmp_path,kind):
    measurement = rectangles([(-1,51,-3,-1,3),(-1,51,1,3,3)]) if kind == 'disconnected' else rectangles([(-1,51,-3,3,3)])
    reference = rectangles([(-1,51,-3,3,0)]) if kind == 'disconnected' else rectangles([(-1,51,-2,2,0)])
    run = run_earthworks(straight_axis(tmp_path),measurement,reference,0,50,25)
    report = build_report(run)
    assert report.total_fill_volume == run.table.total_fill_volume == (600 if kind == 'disconnected' else 900)
    path = tmp_path/'report.pdf'
    export_pdf(report,path)
    text = ''.join(p.extract_text() for p in PdfReader(path).pages).lower()
    assert 'ekstrapol' not in text and 'luka' not in text and 'diagnost' not in text


def test_both_exports_from_obmiar_without_xml_or_engine(tmp_path,monkeypatch):
    run = physical_run(tmp_path)
    context = SnapshotContext(BoundaryProvenance(0,'api'),BoundaryProvenance(10,'api'),
        (FileReference('axis','oś_Żółć.xml'),FileReference('m','pomiar_Łódź.xml'),FileReference('r','teren.xml')),
        (SourceSelection('axis','axis',run.axis.info.index,run.axis.info.name),
         SourceSelection('measurement','m',0,run.measurement_model.name),
         SourceSelection('reference','r',0,run.reference_model.name)))
    snap = snapshot_from_run(run,context=context)
    expected = build_report(snap)
    project = tmp_path/'test.obmiar'
    save_project(project,snap)
    (tmp_path/'axis.xml').unlink()
    no_calculations_or_sources(monkeypatch)
    loaded = load_project(project).snapshot
    assert build_report(loaded) == expected
    assert 'oś_Żółć.xml' in expected.axis and 'pomiar_Łódź.xml' in expected.measurement
    export_pdf(expected,tmp_path/'saved.pdf')
    export_xlsx(expected,tmp_path/'saved.xlsx')
    text = ''.join(p.extract_text() for p in PdfReader(tmp_path/'saved.pdf').pages)
    assert 'oś_Żółć.xml' in text and 'pomiar_Łódź.xml' in text


def test_xlsx_numeric_values_formats_layout_and_literal_source_names(tmp_path):
    report = replace(build_report(physical_run(tmp_path)), axis='=ŁÓDŹ+1', generated_on=date(2026,12,7))
    path = tmp_path/'report.xlsx'
    export_xlsx(report,path)
    wb = load_workbook(path)
    ws = wb.active
    assert ws['G1'].value.date() == report.generated_on
    assert ws['A7'].data_type == 's' and ws['A7'].value == 'Oś: =ŁÓDŹ+1'
    for row_index,row in enumerate(report.rows,13):
        for column,value in enumerate(row.values,1):
            cell = ws.cell(row_index,column)
            if value is None:
                assert cell.value is None
            else:
                assert cell.data_type == 'n' and cell.value == pytest.approx(value,rel=1e-15)
            assert cell.number_format == (CHAINAGE_FORMAT if column == 1 else NUMBER_FORMAT)
    assert ws['G16'].value == report.total_cut_volume == 0
    assert ws['H16'].value == pytest.approx(report.total_fill_volume,rel=1e-15)
    assert ws['C10'].data_type == ws['G10'].data_type == 'n'
    assert ws['C12'].fill.fgColor.rgb.endswith('F7EAE6')
    assert ws['D12'].fill.fgColor.rgb.endswith('E4F4F1')
    assert ws.freeze_panes == 'C13' and ws.print_title_rows == '$12:$12'
    assert ws.page_setup.orientation == 'landscape' and ws.page_setup.fitToWidth == 1
    assert ws.page_setup.fitToHeight == 0 and ws.column_dimensions['C'].width >= 20
    assert not any(c.data_type == 'f' for row in ws for c in row)
    wb.close()


def test_pdf_many_pages_repeated_headers_unicode_values_and_page_numbers(tmp_path):
    # Real engine run, not duplicated report rows: 301 stations and 300 intervals.
    run = run_earthworks(straight_axis(tmp_path,300),rectangles([(-1,301,0,10,1.23456789)]),
                         rectangles([(-1,301,0,10,0)]),0,300,1,sampling_policy=None)
    report = replace(build_report(run),axis='Żółć Łódź – oś <A&B>')
    path = tmp_path/'long.pdf'
    export_pdf(report,path)
    pages = PdfReader(path).pages
    assert len(pages) > 3
    text = ''.join(p.extract_text() for p in pages)
    assert TITLE in text and report.axis in text and 'm²' in text and 'm³' in text
    for index,page in enumerate(pages,1):
        content = page.extract_text()
        assert f'Strona {index}' in content
        assert 'Pikietaż' in content and 'Śr. wykop' in content and 'Śr. nasyp' in content
        assert float(page.mediabox.width) > float(page.mediabox.height)
    for row in report.rows:
        assert text.count(format_chainage(row.station)) >= 1
    assert number(report.total_fill_volume) in text and 'SUMA' in pages[-1].extract_text()
    assert number(report.rows[1].fill_volume) in text


@pytest.mark.parametrize('exporter,suffix',[(export_pdf,'pdf'),(export_xlsx,'xlsx')])
def test_cancel_safe_publication_overwrite_and_failure(tmp_path,monkeypatch,exporter,suffix):
    report = build_report(physical_run(tmp_path))
    path = tmp_path/f'existing.{suffix}'
    path.write_bytes(b'keep')
    with pytest.raises(FileExistsError):exporter(report,path)
    assert path.read_bytes() == b'keep'
    with patch('obmiarownia.earthworks_report_export.os.replace',side_effect=PermissionError('locked')):
        with pytest.raises(PermissionError):exporter(report,path,overwrite=True)
    assert path.read_bytes() == b'keep'
    assert not list(tmp_path.glob('.earthworks-*'))
    exporter(report,path,overwrite=True)
    assert path.read_bytes() != b'keep'


def test_no_results_and_unmatched_table(tmp_path):
    with pytest.raises(ValueError,match='Brak wyników'):build_report(None)
    run = physical_run(tmp_path)
    with pytest.raises(ValueError,match='nie odpowiada'):
        build_report(replace(run,sections=run.sections[:-1]))


def test_missing_metadata_and_negative_station_display_preserve_raw_numbers(tmp_path):
    snap = snapshot_from_run(physical_run(tmp_path))
    snap = replace(snap,inputs=replace(snap.inputs,files=(),selections=()),
        axis=replace(snap.axis,info=replace(snap.axis.info,name='',source='')),
        measurement=replace(snap.measurement,name='',source=''),
        reference=replace(snap.reference,name='',source=''))
    report = build_report(snap)
    assert report.axis == report.measurement == report.reference == '—'
    report = replace(report,rows=tuple(replace(report.rows[0],station=s) for s in (-.0049,-1025.123,1234.125,999.9999)))
    path = tmp_path/'stations.xlsx'
    export_xlsx(report,path)
    ws = load_workbook(path).active
    assert ws['A13'].value == -.0049 and '−' not in ws['A13'].number_format
    assert ws['A14'].value == -1025.123 and ws['A14'].number_format == CHAINAGE_FORMAT
    assert ws['A15'].value == 1234.125 and ws['A16'].value == 999.9999


def test_gui_cancellation_errors_and_worker_export(tmp_path):
    from obmiarownia.cross_section_gui import CrossSectionPanel
    panel = Mock()
    panel.app.busy = False
    panel.ui_state.run = None
    CrossSectionPanel.export_report(panel,'PDF')
    panel.failed.assert_called_once()
    panel.app.start_job.assert_not_called()
    panel.reset_mock()
    panel.ui_state.run = physical_run(tmp_path)
    with patch('obmiarownia.cross_section_gui.filedialog.asksaveasfilename',return_value=''):
        CrossSectionPanel.export_report(panel,'PDF')
    panel.app.start_job.assert_not_called()
    for kind in ('PDF','XLSX'):
        destination = tmp_path/('gui.'+kind.lower())
        CrossSectionPanel.export_report(panel,kind,destination)
        args,kw = panel.app.start_job.call_args
        assert kw['on_error'] == panel.failed
        args[2](args[1]())
        assert destination.is_file()
    panel.app.busy = True
    panel.app.start_job.reset_mock()
    CrossSectionPanel.export_report(panel,'PDF')
    panel.app.start_job.assert_not_called()
