# pyRevit: usage and CPython scripting (Aedas)

**Audience:** Architects and BIM people who will click the ribbon, and anyone who will add a button  
**Tone:** Practical setup / first-use — not a product pitch  
**Related:** Top plugins deep dive and Revit MCP notes stay in Aedas_AI_Testing · Cursor skill [`.cursor/skills/pyrevit_script/SKILL.md`](../../.cursor/skills/pyrevit_script/SKILL.md) (agent playbook for generating buttons)

Official docs: [docs.pyrevitlabs.io](https://docs.pyrevitlabs.io/) · [pyRevit on GitHub](https://github.com/pyrevitlabs/pyRevit)

---

## Goal / non-goals

| Do | Don’t |
|----|--------|
| Install pyRevit and use the stock ribbon | Treat MCP `execute_revit_code` snippets as pyRevit |
| Load the **Aedas_RK** custom tab from `PYREVIT_EXTENSIONS_PATH` (default `D:\pyRevit_Extensions`) | Add the `.extension` folder itself in Settings |
| Write CPython 3 pushbuttons in this office’s house style | Copy IronPython `pyrevit.forms` samples under `#! python3` |
| Keep source in the repo, then sync with `sync_pyrevit_scripts.py` | Write only to the dest folder (or only to the repo) |
| Gate model writes with `revit.Transaction` | Copy pyrhino IronPython 2.7 bans (no f-strings, etc.) |

This file explains *why* and *how to use*. The Cursor skill is the agent playbook. Do not paste the skill here; invoke `/pyrevit_script` when you want a new button written.

---

# Part A — Use pyRevit

## 1. Mental model

pyRevit is a Revit add-in that **builds a ribbon from folders of Python scripts**. You click a button; pyRevit runs that folder’s `script.py` against the open document.

| Tool | What it is | When to use it |
|------|------------|----------------|
| **pyRevit** | In-Revit ribbon of scripts | Repeatable clicks: cleanup, patterns, family units, batch print |
| **Dynamo** | Visual graphs | Repeatable geometry/data graphs someone will maintain |
| **Revit MCP + Cursor** | Cursor talks to the live model | Ad-hoc questions and supervised one-off edits |
| **RevitPythonShell** | Interactive console (`__revit__`) | Scratch API probes, not office buttons |

MCP does not replace pyRevit’s in-ribbon buttons. pyRevit does not replace a conversational QA pass in Cursor.

---

## 2. Install

1. Get the official Windows installer from [docs.pyrevitlabs.io](https://docs.pyrevitlabs.io/) (Get Started → Install pyRevit) or the [GitHub releases](https://github.com/pyrevitlabs/pyRevit/releases).
2. Install, then open **Revit**.
3. Confirm a **pyRevit** tab on the ribbon.

If the tab is missing: pyRevit Settings (or the pyRevit CLI `attach`) must point at this Revit year. IT policy that blocks unsigned add-ins will also hide it — see the plugin deep dive “when to skip”.

Sandbox first. Do not trial Wipe or custom family tools on a live workshared delivery model.

---

## 3. Daily stock tools that matter here

This is not a catalog. Evaluation and pricing live in [Revit_Top_Plugins_Deep_Dive.md](Revit_Top_Plugins_Deep_Dive.md) (modeling #2, documentation #6).

| Tool | Job |
|------|-----|
| **Make Pattern** | Custom hatch / fill in-model (interiors, material studies) |
| **Wipe** | Aggressive CAD / annotation cleanup before coordination |
| **Selection memory & filters** | Power-user selection before a modeling pass |
| **Keynote Manager** | Keynote tables without the native UI grind (CN/EN sheets) |
| **Batch print / export** | PDF / sheet sets without native print tedium |

Use these from the **pyRevit** tab. Custom Aedas tools live on a different tab once the custom folder is loaded.

---

## 4. Aedas custom tab

After the custom folder is set (next section), look for **Aedas_RK → Automation**.

| Button | What it does |
|--------|----------------|
| **Family Units mm** | Open a family (`.rfa`). One click: length → mm, area → m², volume → m³. |
| **Family Round 5mm** | Open a family (`.rfa`). Snap every writable length parameter, every type, to the nearest 5 mm. Never rounds a non-zero length to 0. Skips formula / reporting / read-only params. |

Both refuse to run in a project document. Open the family editor first.

Repo copies (source of truth):

- [FamilyUnitsMm.pushbutton](Scripts/AedasTools.extension/Aedas_RK.tab/Automation.panel/FamilyUnitsMm.pushbutton/script.py)
- [FamilyRound5mm.pushbutton](Scripts/AedasTools.extension/Aedas_RK.tab/Automation.panel/FamilyRound5mm.pushbutton/script.py)

---

## 5. First-time custom folder

pyRevit does not load tools from this git repo by itself. The runtime tree lives on disk at the path in project-root `.env` key `PYREVIT_EXTENSIONS_PATH` (office default / fallback: `D:\pyRevit_Extensions`). That value is the **parent** of `AedasTools.extension`.

```mermaid
flowchart LR
  Repo["Repo AedasTools.extension"] -->|"sync_pyrevit_scripts.py"| Disk["PYREVIT_EXTENSIONS_PATH"]
  Disk --> pyRevit[pyRevit_loader]
  pyRevit --> Ribbon[Aedas_RK_tab]
```

1. Set `PYREVIT_EXTENSIONS_PATH` in `.env` (see [`.env.example`](../../.env.example)), or rely on the fallback.
2. Run `python scripts/sync_pyrevit_scripts.py` so the disk tree is:

```text
{PYREVIT_EXTENSIONS_PATH}\
  AedasTools.extension\
    Aedas_RK.tab\
      ...
```

3. In Revit: **pyRevit → Settings → Custom Extension Folders**.
4. Add the **resolved parent** (same as `PYREVIT_EXTENSIONS_PATH`) — not the `.extension` folder itself.
5. **Reload**. You should see **Aedas_RK**.

Adding `...\AedasTools.extension` in Settings is the usual miss. pyRevit then looks *inside* the extension for more `.extension` folders and finds none.

---

## 6. Reload vs re-click

| Change | What you do |
|--------|-------------|
| New `.pushbutton` folder (new button on the ribbon) | **pyRevit → Reload** |
| Edit an existing `script.py` | Re-click the button. No Reload. |
| Change `bundle.yaml` title / tooltip, or `icon.png` | Reload |
| First-time custom folder path | Reload (after adding the path) |

Do not restart Revit for a code edit.

---

# Part B — Python scripting

House style lives in `apps/revit/AedasTools.extension/` (`Aedas_RK.tab` / `Automation.panel`). New panels only if someone names one.

Cursor agents follow [`.cursor/skills/pyrevit_script/SKILL.md`](../../.cursor/skills/pyrevit_script/SKILL.md). This section is the human version of the same rules.

---

## 7. Folder anatomy

pyRevit discovers UI by **folder suffixes**, not by a project file.

```text
AedasTools.extension/
  Aedas_RK.tab/
    Automation.panel/
      FamilyUnitsMm.pushbutton/
        script.py          required
        bundle.yaml        title + tooltip
        icon.png           optional 32x32
      FamilyRound5mm.pushbutton/
        script.py
        bundle.yaml
        icon.png
```

| Suffix | Becomes |
|--------|---------|
| `.extension` | A loadable extension (scanned under Custom Extension Folders) |
| `.tab` | Ribbon tab name (`Aedas_RK`) |
| `.panel` | Panel on that tab (`Automation`) |
| `.pushbutton` | Clickable button; runs `script.py` |

`bundle.yaml` for Family Units mm:

```yaml
title: Family Units mm
tooltip: One click — family length to mm, area to m², volume to m³
```

**Two trees, same shape**

| Role | Path |
|------|------|
| Source of truth | `apps/revit/AedasTools.extension/...` |
| What Revit loads | `{PYREVIT_EXTENSIONS_PATH}\AedasTools.extension\...` (fallback parent `D:\pyRevit_Extensions`) |

Write in the repo. Sync with `python scripts/sync_pyrevit_scripts.py`. Do not drop a loose `foo.py` in `Scripts/`.

---

## 8. Two engines — this office uses one

pyRevit can run a button on **IronPython 2.7** or **CPython 3**. The first line of `script.py` picks the engine.

| First line of `script.py` | Engine | Notes |
|---------------------------|--------|--------|
| *(missing)* | IronPython 2.7 | Community default. `pyrevit.forms` works. Most GitHub samples. |
| `#! python3` | CPython 3 | **This office.** Space after `!`, lowercase `p`. |

A missing hashbang **silently** runs IronPython. The script “works” until you use an f-string, a type hint the old engine hates, or you assume CPython.

**CPython rules for this office**

- f-strings and type hints are OK.
- **Never** `from pyrevit.forms import ...`. That raises `PyRevitCPythonNotSupported`. Messages: `TaskDialog.Show`.
- pyRevit ships its own CPython. Extra pip packages (numpy, pandas) are a deployment trap. Office buttons stay **stdlib + Revit API + `pyrevit`**.
- Do not copy Rhino 7 / pyrhino constraints (no f-strings, `rs.GetReal`). That host is IronPython 2.7 in a different product.

---

## 9. Script skeleton

Every office button follows this shape. Family Round 5mm is the full example; this is the minimum.

```python
#! python3
# -*- coding: utf-8 -*-
"""One-line purpose. pyRevit CPython 3. Does not delete the selection."""
from __future__ import absolute_import, division, print_function

try:
    from pyrevit import revit, DB
    from Autodesk.Revit.UI import TaskDialog
    HAS_REVIT = True
except ImportError:
    HAS_REVIT = False
    revit = DB = TaskDialog = None

MM_TO_FT = 1.0 / 304.8


def _self_check():
    assert abs(1100.0 * MM_TO_FT - 3.6089) < 1e-3  # geometry math only; no Revit calls


def generate():
    HEIGHT_MM = 1100.0
    height_ft = HEIGHT_MM * MM_TO_FT
    selection = revit.get_selection()
    if not selection:
        TaskDialog.Show("Tool name", "Select element(s) first.")
        return
    with revit.Transaction("Tool name"):
        pass  # build / modify from height_ft


_self_check()
if HAS_REVIT:
    generate()
else:
    print("self-check passed")
```

**Why each piece exists**

| Piece | Why |
|-------|-----|
| `#! python3` | CPython. Without it you get IronPython. |
| `HAS_REVIT` try/except | `python path\to\script.py` can run `_self_check` on a normal CPython, outside Revit. |
| Gate on `HAS_REVIT`, not `if __name__` | pyRevit sets `__name__ == "__main__"` even inside Revit. |
| `_self_check()` | Pure Python math / parsing. No `revit.doc` calls. |
| `with revit.Transaction("Name"):` | Model writes. Read-only scripts skip this. |
| Named `*_MM` + `MM_TO_FT` | Revit API lengths are **feet**. Do not pass millimetres into `Set`. |

Family Units mm keeps `_forge_targets` / `generate` **inside** `if HAS_REVIT:` because those functions touch `DB.UnitTypeId` at definition time. Family Round 5mm can define `generate` at module level because it only uses `DB` when `HAS_REVIT` is already True at click time. Both patterns are fine; do not call Revit types in `_self_check`.

---

## 10. Units

Revit’s API stores length in **decimal feet**. A number you type as millimetres in the UI is not millimetres in Python.

```python
HEIGHT_MM = 1100.0
height_ft = HEIGHT_MM * MM_TO_FT   # MM_TO_FT = 1.0 / 304.8
```

- Put every length / width / height / thickness / spacing in a named `*_MM` (or degree) variable near the top of `generate`.
- No magic numbers in geometry code (`1500`, `0.05`, …).
- Derived sizes come from that named variable.
- Do not prompt with `pyrevit.forms` on CPython. Runtime number prompts are a separate IronPython / WPF case.

---

## 11. Host mixing (do not paste across)

| Host | How you get the document | Typical write |
|------|--------------------------|---------------|
| **pyRevit (this office)** | `from pyrevit import revit, DB` then `revit.doc`, `revit.get_selection()` | `with revit.Transaction("Name"):` |
| **RevitPythonShell** | `__revit__.ActiveUIDocument.Document` | Raw `DB.Transaction` + `Start` / `Commit` |
| **Revit MCP** | IronPython inside `execute_revit_code` | MCP tool — not a ribbon button |

A snippet that uses `__revit__` will fail in pyRevit. A snippet that uses `pyrevit.forms` will fail on our CPython buttons. Read the transaction, template path, and units before you paste.

---

## 12. Authoring loop with Cursor

1. In Agent chat, invoke **`/pyrevit_script`** and describe the button.
2. The agent writes under:

   `apps/revit/AedasTools.extension/Aedas_RK.tab/Automation.panel/<ToolName>.pushbutton/`

3. It runs `python path\to\script.py` so `_self_check` passes with `HAS_REVIT` False.
4. It syncs the whole extension tree via:

```powershell
python scripts/sync_pyrevit_scripts.py
```

   Dest is `{PYREVIT_EXTENSIONS_PATH}\AedasTools.extension\...` (fallback parent `D:\pyRevit_Extensions`).

5. **New** button → pyRevit **Reload**. **Existing** `script.py` edit → re-click.

Run the same sync command by hand if you are not using Cursor. Do not invent another `.tab` / `.panel` unless someone names it.

---

## 13. Worked example — Family Round 5mm

Read [FamilyRound5mm/script.py](Scripts/AedasTools.extension/Aedas_RK.tab/Automation.panel/FamilyRound5mm.pushbutton/script.py) while you follow this. You are in the **Family Editor** on an `.rfa`.

1. **Hashbang + `HAS_REVIT`.** Same as the skeleton. `_self_check` asserts rounding on feet values converted from mm — no document.

2. **Refuse the wrong document.**

```python
if not doc.IsFamilyDocument:
    TaskDialog.Show(TITLE, "Open a family (.rfa). ...")
    return
```

Family Units mm uses the same gate. These buttons are not project tools.

3. **Collect writable length parameters.** Skip formula-driven, reporting, and read-only. Length is `DB.SpecTypeId.Length`, storage `Double`.

4. **One transaction for all types.** Switch `FamilyManager.CurrentType`, snap each writable length with `round_to_5mm_ft`, `fm.Set`. Restore the original type in `finally`. Non-zero values never snap to 0.

5. **Report with `TaskDialog`.** Changed / already on 5 mm / skipped / failed. No `pyrevit.forms`, no output window required for this tool.

Family Units mm is the sibling: it maps imperial `UnitTypeId` leaves (`inches`, `squarefeet`, …) to mm / m² / m³, then `doc.SetUnits` inside a transaction. `_self_check` tests the string mapping only.

### Adding a third button (no new tool invented)

You do not need a new idea to learn the steps. To add `MyTool.pushbutton` next to the existing two:

1. Create `.../Automation.panel/MyTool.pushbutton/`.
2. Add `script.py` starting with `#! python3` and the skeleton above.
3. Add `bundle.yaml` with `title` and `tooltip`.
4. Run `python script.py` — expect `self-check passed`.
5. Run `python scripts/sync_pyrevit_scripts.py` and **Reload**.

Ask Cursor `/pyrevit_script` instead of doing that by hand.

---

## 14. Common mistakes

| Mistake | What happens | Fix |
|---------|--------------|-----|
| Loose `foo.py` in `Scripts/` | pyRevit never sees it | `<Name>.pushbutton/script.py` |
| Write only to the repo | Ribbon stays stale | Run `sync_pyrevit_scripts.py` |
| Write only to the dest folder | Git has no source | Write in the repo first |
| Hardcode dest instead of `.env` | Wrong machine path | Set `PYREVIT_EXTENSIONS_PATH` |
| Missing `#! python3` | Silent IronPython 2.7 | First line exactly `#! python3` |
| `from pyrevit.forms import ...` | `PyRevitCPythonNotSupported` | `TaskDialog.Show` |
| Magic number `1500` or treating API as mm | Geometry off by 304.8 | Named `*_MM` × `MM_TO_FT` |
| Model edit outside a Transaction | Revit exception | `with revit.Transaction("Name"):` |
| Custom folder = the `.extension` path | Tab never appears | Add `PYREVIT_EXTENSIONS_PATH` (parent) |
| Reload Revit after a `script.py` edit | Wasted restart | Re-click the button |
| Copy pyrhino “no f-strings” rules | Wrong host | CPython 3 is allowed here |
| Invent `Selection.panel` / another tab | Split house style | `Aedas_RK.tab` / `Automation.panel` |

---

## 15. Safety

- Trial on a sandbox `.rfa` / detached model. Worksharing: one writer, confirm before reload.
- Do **not** delete the selection unless the user asked for a delete tool.
- Read-only scripts skip the transaction. Writes always use one named transaction (Ctrl+Z is then one undo).
- Firm AI policy still applies if Cursor generates the script: the ribbon run is local; the chat may not be.

---

## Links

- [pyRevit docs](https://docs.pyrevitlabs.io/) — install, first command, API reference  
- [pyRevit GitHub](https://github.com/pyrevitlabs/pyRevit)  
- Top plugins deep dive and Revit MCP notes stay in Aedas_AI_Testing  
- [`.cursor/skills/pyrevit_script/SKILL.md`](../../.cursor/skills/pyrevit_script/SKILL.md) — generate a button in Agent  
