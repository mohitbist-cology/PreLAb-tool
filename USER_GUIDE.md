# User Guide — PreLab Toolkit v1.0.0

## Typical End-to-End Study Workflow

1. **Create a Research Project (`Research Projects`)**
   - Enter the study title, objectives, PI, researcher, institution, IAEC reference (if approved; leave blank if pending), species/strain, and study dates.
   - Define experimental groups (e.g., Vehicle Control, Disease Model, Low Dose, High Dose).

2. **Calculate & Justify Sample Size (`Sample Size & Power`)**
   - Choose calculation mode (*A Priori*, *Power*, or *Sensitivity*) and statistical test.
   - Use **Effect Size Helper** to derive Cohen's *d*, *dz*, or *f* from expected means and SDs.
   - Review the power curve, alternative design comparison table, assumptions, and limitations.
   - Enter your **Primary Outcome** and verified **Effect Size Source** to generate an editable **IAEC/IACUC Justification Draft**.
   - Click **Save Calculation** (check *Transfer target n to project groups* to sync across the platform).

3. **Enroll Animals (`Subject Manager`)**
   - Download the Excel or CSV template, populate animal IDs and baseline weights, and click **Bulk Import**, or register animals manually.
   - Update daily body weights with **Wt** — group dosing worksheets automatically recalculate.
   - Log daily checks, adverse observations, dropouts, mortality, or humane endpoints with **Obs**.

4. **Randomize & Blind (`Randomization & Blinding`)**
   - Select **Weight-Stratified**, **Sex-Stratified**, **Block**, or **Simple** randomization.
   - Record a reproducible **Seed** and set a **Master Key Password** (store safely outside the system).
   - Print **Cage Cards PDF** (strictly blinded codes) and download the **Encrypted Key** JSON backup.
   - Only a **PI** can decrypt the master decode key via **Authorized Unblind**, which requires both the password and a written reason logged in the Audit Trail.

5. **Plan & Validate Formulations (`Dose Calculator`)**
   - Use the Quick Calculator for single-animal checks or the **$C_1V_1 = C_2V_2$ Dilution Calculator** for stock preparation.
   - Create **Group Dose Plans** linked to experimental groups. Verify no red **`NOT APPROVED FOR ADMINISTRATION`** volume warnings appear.
   - Export print-ready **PDF** or **Excel** daily dosing worksheets.

6. **Run Behavioral Observations (`Behavioral Arena`)**
   - Select an assay (OFT, EPM, FST, TST, LDB, Y-Maze, NOR, Rotarod, or create a **Custom Assay**).
   - Select the animal (blinded codes are displayed).
   - Use large touch buttons or keyboard shortcuts (`Space` = Start/Pause, `1–5` = trigger states/counters).
   - If the browser refreshes accidentally, your unsaved session is automatically recovered.
   - Save the session and export **CSV Long**, **CSV Wide**, or **Excel (both sheets)**.

7. **Audit & Export (`Reports & Exports`, `Audit Trail`)**
   - Download consolidated study PDF reports, animals/body weights CSV, JSON study backups, and audit trail CSV exports.
