# UT Evaluator: logic pilot

This launcher uses a project separate from your existing Evaluator project. This build includes the app, checked-in reference data and regression tests, not licensed PDFs or actual inspection workbooks. Keep all engineering results **DRAFT / NOT VALIDATED**.

## Run

On your Mac or Linux, run `./Run Logic Pilot.command` (from Terminal if necessary), with Python 3.12+ and the dependencies in `pyproject.toml` already available. To reuse the original project's configured environment without touching it, set `EVALUATOR_PYTHON` to the full path of its `.venv/bin/python` before launching. The launcher never installs anything. This step intentionally does not require the Windows installer.

The app opens at http://127.0.0.1:8765/. If the old app is open, stop it first or pass `--port 8766`. The pilot creates **UT Evaluator Logic Pilot** in your home folder; it does not overwrite your original project. You can set `UT_EVALUATOR_PILOT_PROJECT` to another new, writable folder.

## Review a workbook

1. Import an Excel workbook. Open a dated UT sheet, or select **Find readings or compare two sheets** and scan for measured campaigns. For an unsupported table, use **Map an unsupported table manually** with the actual columns, row range, dates and units.
2. Select the continuous physical points in the grid. In **Reading coverage and exceptions**, enter the source evidence and **Confirm selected history**. Earlier-only and unresolved readings remain visible.
3. Set the documented code, edition, geometry/material and design inputs. A missing weld basis does not silently become E = 1. Enter a reviewed governing structural minimum, or enter the applicability evidence before using an Annex D example. Select the applicable inspection policy before relying on a draft date or interval.
4. Calculate ready locations. Review why any result is withheld. Excel includes **Calculations**, **Calculation trace**, and **Reading coverage**. Keep this pilot separate until one straight-pipe workbook case has been independently benchmarked.

## Follow-up logic changes

- To compare two files, import both. Choose the current workbook, open **Find readings or compare inspection campaigns**, select the previous workbook and scan. Choose the dates and compare. A workbook with one clearly dated millimetre UT campaign is supported. Valid dated millimetre readings already paired on one workbook row are used automatically in the UT workspace. For a proposed pair across rows, sheets, or workbooks, confirm physical continuity before using the rate. Manual pair assignment requires a reference and chronological dates.
- A B31.3 straight-pipe location keeps the measured rate separate from its adopted rate. A higher entered rate can be used only when reviewed with a dedicated reference; a lower entry does not displace a positive measured rate. The reference is included in the Calculation trace.
- The first historical straight-pipe arithmetic benchmark reproduced observed rate, pressure thickness, governing wall, current-wall pressure, forecast pressure, remaining life and next date for an explicitly staged worksheet scenario. It does not approve the line's governing code, material/weld records, support assumptions, inspection policy or an operating limit.


## Simplified calculation screens

Pick the code once for a sheet or selected rows, confirm its applicability, and fill in material, design pressure and structural minimum. The location editor shows defaults and sources separately and keeps edition, service boundary, dimensions, temperature, factors and policy under **Defaults and overrides**. If an essential factor is not supported by the supplied evidence, enter the documented value instead of accepting a guess.

The main workflow retains fitting identities but does not calculate a fitting-specific MAWP. Where supported, B31.3 straight-pipe screening results are separate from MAWP and can show a draft screening date, not an approved fitting inspection date. Specialty assemblies such as Sleeve-T remain outside this calculation route.

## Review Inputs default sources

Review Inputs shows imported dimensions, applicable library factors and any labeled assumed temperature next to the essential inputs. A literal material grade is taken only from a recognized material column on the same UT row; formula values, conflicting columns and other worksheets do not supply that grade. It stays linked to the source, rather than being saved as a manual override. Missing material, design pressure and structural minimum remain explicit. A prior confirmed basis on the same sheet and in the same intake mode can prefill a new comparison, but requires one confirmation for the newly selected scope. Changing a confirmed edition requires reconfirmation; reopening a confirmed row does not.

For routine non-RBI UT under API 570, choose the documented service class in **Code basis**, for the current sheet or selected locations. Class 1 has a 5-year cap; Classes 2 and 3 have a 10-year cap. The draft interval also respects half the governing remaining life. Tighter saved batch caps or remaining-life fractions apply to straight pipe and fitting screens; batch inputs cannot extend the class limit. Class 4 requires the owner-operator's plan. No unclassified Row 7 fallback is used in the main grid. Fitting dates remain separate straight-pipe screening outputs, not approved inspection dates or fitting ratings.
