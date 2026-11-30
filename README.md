# UT Evaluator

The desktop app imports inspection workbooks, matches dated UT readings, and
runs code-scoped engineering checks. Saved results are **DRAFT / NOT VALIDATED**.

## Inspection workflow

1. Open **Workbook library**, import an XLSX or XLSM report, and select the UT
   comparison sheet. Valid previous/current readings on the same row are paired
   automatically; cross-row or cross-workbook matches require review.
2. In **Inspection grid → Code basis**, set the documented construction code
   for the sheet or selected locations. For routine non-RBI B31.3 piping,
   choose the documented **API 570 service class** to calculate a draft UT
   interval. This is separate from the B31.3 pressure method. No Row 7
   interval is assumed by default. Class 4 calls for an owner-operator plan.
3. Use **Batch inputs** for shared design inputs and review the traceable
   library defaults. Fittings retain their identity and are shown as
   straight-pipe screening only, not fitting ratings or approved dates.
   A Sleeve-T requires a separate approved assessment.
4. Click **Calculate ready locations**. The **Calculations** tab opens a
   read-only table with the saved results and reasons for withheld results.
   **Download Excel (.xlsx)** exports the same snapshot. The workbook has a
   frozen header and location column, filters, and numeric result cells.

Use **Code reference library** for checked-in calculation references and sample calculators,
or **Tank assessments** for the separate API 650 and API 653 workflow.

Run the Windows or macOS launcher, or run `python -m evaluator` with the
package installed. The default URL is [localhost:8765](http://127.0.0.1:8765/).
See [Local files and verification](docs/local_files.md) for the Desktop
collection, snapshot, source inventory and workbook coverage.

### Local annular reference lookup

For a Python installation, install the optional PDF reference reader with
`python -m pip install ".[pdf-reference]"` from the repository folder. In Tank
assessments, choose **Generate from verified local PDF** for the API 653 annular
ring. The app looks for matching code PDFs in `UT_EVALUATOR_CODES`, then
`UT_EVALUATOR_SOURCES/codes` if configured, or the checkout's `sources/codes`
and Windows user's `Desktop/Codes`. A manual reviewed lookup is available in
the portable app if the PDF reader is unavailable.

### Optional local ASME source index

Licensed PDFs and full source-page indexes are not bundled. If you have
authorized local copies, see `python tools/build_asme_catalog.py --help` for the index builder, then
set `UT_EVALUATOR_ASME_CATALOG` to the output path. Without it,
the app still runs and the checked-in calculation references remain available.

For expanded reference tables held in an authorized local data folder, set
`UT_EVALUATOR_REFERENCE_DATA` to that folder. The app looks there for
`material_stresses.json`, `pipe_dimensions.json`, `code_reference_values.json`,
and `tank_and_structural_references.json`, falling back to checked-in data
when a file is absent. The extended data is not published here.
