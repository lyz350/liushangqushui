# Repository Guidelines

## Project Structure

This repository contains the parametric model and presentation deliverables for 流觞曲水 V2. Edit shared site parameters and geometry in `liushang_core.py`. Pavilion and site details live in `pavilion_detail.py`, `pavilion_roof.py`, `site_details.py`, `pump_room.py`, and `lectern_detail.py`. The root also holds generators, `test_*.py` suites, Rhino and Grasshopper models, and PNG figures. Find DXF sheets and previews in `cad/`, A1 boards and the presentation in `boards/`, Grasshopper captures in `gh_captures/`, and iteration exports in `_out/`.

## Development and Build Commands

Run commands from the repository root. In a Python 3 environment, install dependencies with `python -m pip install pytest numpy matplotlib rhino3dm ezdxf pillow python-pptx`.

- `python liushang_simulation.py` generates plan, section, and comparison figures.
- `python export_rhino_3dm.py` and `python detailed_3d_model.py` export the base and detailed Rhino models. `python export_cad_dxf.py` refreshes DXF sheets and previews.
- `powershell -File run_gh_build.ps1 -Capture` uses Rhino 8 to rebuild `.gh` and `.ghx`, write `gh_build_report.json`, and capture the canvas. Pass `-Rhino` with the executable path if needed.
- `python compose_a1_boards.py v1` writes a draft under `boards/_iter/`. Use `final` for the official A1 export and `python build_report_ppt.py` for the presentation. See [DELIVERABLES_V2.md](DELIVERABLES_V2.md) for the full rebuild sequence.

## Coding and Design Conventions

Use four-space indentation, `snake_case` for Python functions and modules, and `PascalCase` for classes. Reuse `SiteParameters` for shared dimensions. Model geometry uses metres from the southwest site origin. Convert to millimetres at the DXF boundary. Keep `rhino8_import_align_and_capture.py` compatible with IronPython 2.7. Label elevations and visitor counts based on design assumptions as such, and preserve placeholders for pending field observations. See [DESIGN_V2_流觞曲水.md](DESIGN_V2_流觞曲水.md) for the elevation basis.

## Testing

Run `python -m pytest -q` before submitting. For a focused artifact check, run `python -m pytest -q test_deliverables_v2.py test_gh_native_definition.py`. Place regressions in the matching root `test_*.py` module. Check affected DXF, Rhino, and `.ghx` artifacts after geometry changes. After a native Grasshopper rebuild, verify `success` and `compare_with_core` in `gh_build_report.json`. Report any skipped Rhino checks.

## Commits and Pull Requests

Follow the scoped subjects in Git history, such as `fix(stair,tests): ...` or `build(gh): ...`. Keep commits focused. In PRs, explain the design change, list regenerated outputs and test results, reference related issues or review tasks when available, and attach previews for visual changes.
