# UT Evaluator offline pilot

**Draft engineering output. Do not use this pilot to release equipment or set field inspection dates without independent verification.**

1. On Windows x64, add the separately provisioned embedded runtime to a local copy before opening **Start Evaluator Offline.bat**. The repository does not ship the runtime. The launcher requests no admin rights and does not download anything. Keep the command window open and use http://127.0.0.1:8765/ in your browser. This bundle has not been executed on clean managed Windows.
2. The launcher creates a separate pilot project under your user profile. It does not open or overwrite your original Evaluator project. Import a copy of a workbook into the pilot; no inspection workbook or licensed PDF is bundled.
3. In **Workbook library**, select the workbook. Open one dated UT sheet, or expand **Find readings or compare two sheets**, scan, and choose both dated campaigns.
4. In **Reading coverage and exceptions**, review the source cells. Select physically continuous points in the grid, document the evidence, and click **Confirm selected history**. Use individual corrections when continuity is uncertain. A positive material guess or attached report is not physical continuity evidence.
5. Set the documented component, code/edition, design conditions and material. Review all source-backed auto-fill and anything held for review; do not fill arbitrary values to clear a warning.
6. Run **Calculate ready locations**. The Excel output includes Calculations, Calculation trace, and Reading coverage. Rows with insufficient evidence stay visible but do not get affected calculations.
7. If a reference look-up explicitly asks for your licensed source files, keep them in the separately secured local sources folder used by your organization. Do not place the reports or licensed references in GitHub or share the pilot bundle publicly.

The next release gate is a clean, disconnected launch on the actual managed Windows image and review of one straight-pipe benchmark against the applicable project requirements. Other equipment paths are not certified by those tests.
