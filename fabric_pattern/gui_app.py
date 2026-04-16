"""Tkinter UI: live preview canvases and SVG export."""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError as e:
    print("Tkinter is not available in this Python build.", file=sys.stderr)
    print(str(e), file=sys.stderr)
    sys.exit(1)

from .geometry import (
    SVG_MARGIN_CM,
    annular_sector_polygons_cm,
    content_radius_rings_only_cm,
    content_radius_slices_only_cm,
    iter_electrode_slices,
    ring_center_radii,
    strip_footprint_polygon_cm,
    strip_long_edge_segments,
)
from .params import FIELD_SPEC, Params, params_from_strings, validate
from .state import load_params, save_params
from .pdf_export import export_cut_pdfs
from .svg_export import build_svg_fabric_rings, build_svg_fabric_slices

LAYER_NAMES = (
    "fabric_rings",
    "fabric_slices",
    "all_layers",
)

CANVAS_SIZE = 520
REDRAW_MS = 100
SIDEBAR_MIN = 340

PREVIEW_STROKE = "#ff0000"
PREVIEW_BG = "#ffffff"
PREVIEW_FILL_PIZZA = "#dbeafe"
PREVIEW_FILL_RING = "#dcfce7"


def _cm_to_canvas(x: float, y: float, cx: float, cy: float, s: float) -> tuple[float, float]:
    return (cx + x * s, cy + y * s)


def draw_preview(canvas: tk.Canvas, p: Params, layer: str) -> None:
    """Same scale as SVG. Preview: blue wedge minus strips & hub; exports stay stroke-only."""
    canvas.delete("all")
    cx = cy = CANVAS_SIZE / 2
    canvas.create_rectangle(0, 0, CANVAS_SIZE, CANVAS_SIZE, fill=PREVIEW_BG, outline="#d4d4d4")
    canvas.create_line(0, cy, CANVAS_SIZE, cy, fill="#f0f0f0")
    canvas.create_line(cx, 0, cx, CANVAS_SIZE, fill="#f0f0f0")

    if layer == "fabric_rings":
        half = content_radius_rings_only_cm(p) + SVG_MARGIN_CM
    elif layer == "fabric_slices":
        half = content_radius_slices_only_cm(p) + SVG_MARGIN_CM
    else:
        half = max(content_radius_rings_only_cm(p), content_radius_slices_only_cm(p)) + SVG_MARGIN_CM

    scale = (CANVAS_SIZE / 2) * 0.92 / half

    if layer in ("fabric_rings", "all_layers"):
        annuli: list[tuple[float, float]] = []
        for rc in ring_center_radii(p):
            r_in = max(0.0, rc - p.ring_width / 2.0)
            r_out = rc + p.ring_width / 2.0
            if r_in > 0:
                annuli.append((r_in, r_out))
        for r_in, r_out in sorted(annuli, key=lambda t: -t[1]):
            ri, ro = r_in * scale, r_out * scale
            canvas.create_oval(cx - ro, cy - ro, cx + ro, cy + ro, fill=PREVIEW_FILL_RING, outline="")
            canvas.create_oval(cx - ri, cy - ri, cx + ri, cy + ri, fill=PREVIEW_BG, outline="")

    if layer in ("fabric_slices", "all_layers"):
        px0, py0 = _cm_to_canvas(0.0, 0.0, cx, cy, scale)
        for r0, r1, cdeg, span in iter_electrode_slices(p):
            outer, _ = annular_sector_polygons_cm(r0, r1, cdeg, span)
            poly: list[float] = [px0, py0]
            for x, y in outer:
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                poly.extend([px, py])
            poly.extend([px0, py0])
            canvas.create_polygon(poly, fill=PREVIEW_FILL_PIZZA, outline="")
        for i in range(p.sector_count):
            hole: list[float] = []
            for x, y in strip_footprint_polygon_cm(i, p):
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                hole.extend([px, py])
            canvas.create_polygon(hole, fill=PREVIEW_BG, outline="")
        hub_px = (p.strip_width / 2.0) * scale
        canvas.create_oval(
            cx - hub_px,
            cy - hub_px,
            cx + hub_px,
            cy + hub_px,
            fill=PREVIEW_BG,
            outline="",
        )

    if layer in ("fabric_slices", "all_layers"):
        for r0, r1, cdeg, span in iter_electrode_slices(p):
            outer, _ = annular_sector_polygons_cm(r0, r1, cdeg, span)
            flat: list[float] = []
            for x, y in outer:
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                flat.extend([px, py])
            if len(flat) >= 4:
                canvas.create_line(*flat, fill=PREVIEW_STROKE, width=1)
        for i in range(p.sector_count):
            for (x0, y0), (x1, y1) in strip_long_edge_segments(i, p):
                ax, ay = _cm_to_canvas(x0, y0, cx, cy, scale)
                bx, by = _cm_to_canvas(x1, y1, cx, cy, scale)
                canvas.create_line(ax, ay, bx, by, fill=PREVIEW_STROKE, width=1)

    if layer in ("fabric_rings", "all_layers"):
        for rc in ring_center_radii(p):
            r_in = max(0.0, rc - p.ring_width / 2.0)
            r_out = rc + p.ring_width / 2.0
            if r_in > 0:
                ri = r_in * scale
                ro = r_out * scale
                canvas.create_oval(cx - ri, cy - ri, cx + ri, cy + ri, outline=PREVIEW_STROKE, width=1)
                canvas.create_oval(cx - ro, cy - ro, cx + ro, cy + ro, outline=PREVIEW_STROKE, width=1)


class FabricPatternApp(ttk.Frame):
    def __init__(self, master: tk.Tk) -> None:
        super().__init__(master, padding=(10, 10, 10, 6))
        self.master = master
        self.pack(fill=tk.BOTH, expand=True)
        self._after_id: str | None = None
        self._vars: dict[str, tk.StringVar] = {}
        self._status_var = tk.StringVar(value="")
        self._initial_params = load_params()

        self.grid_columnconfigure(0, minsize=SIDEBAR_MIN)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ttk.Frame(self)
        sidebar.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 10))
        ttk.Label(sidebar, text="Parameters", font=("TkDefaultFont", 11, "bold")).pack(anchor=tk.W, pady=(0, 6))
        form = ttk.Frame(sidebar)
        form.pack(fill=tk.X)

        for row, (key, label, _kind) in enumerate(FIELD_SPEC):
            v = tk.StringVar(value=str(getattr(self._initial_params, key)))
            self._vars[key] = v
            v.trace_add("write", self._schedule_redraw)
            ttk.Label(form, text=label).grid(row=row, column=0, sticky=tk.W, padx=(0, 6), pady=3)
            ttk.Entry(form, textvariable=v, width=14).grid(row=row, column=1, sticky=tk.EW, pady=3)
        form.columnconfigure(1, weight=1)

        ttk.Label(
            sidebar,
            textvariable=self._status_var,
            wraplength=SIDEBAR_MIN - 12,
            foreground="#525252",
            font=("TkDefaultFont", 9),
        ).pack(anchor=tk.W, pady=(12, 0))

        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky=tk.NSEW)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)

        notebook = ttk.Notebook(right)
        notebook.grid(row=0, column=0, sticky=tk.NSEW)
        self._canvases: dict[str, tk.Canvas] = {}
        for name in LAYER_NAMES:
            f = ttk.Frame(notebook, padding=6)
            f.grid_columnconfigure(0, weight=1)
            f.grid_rowconfigure(0, weight=1)
            c = tk.Canvas(
                f,
                width=CANVAS_SIZE,
                height=CANVAS_SIZE,
                bg="#ffffff",
                highlightthickness=1,
                highlightbackground="#d4d4d4",
            )
            c.grid(row=0, column=0, sticky=tk.NSEW)
            self._canvases[name] = c
            notebook.add(f, text=name)

        bottom = ttk.Frame(self, padding=(0, 10, 0, 0))
        bottom.grid(row=1, column=0, columnspan=2, sticky=tk.EW)
        ttk.Button(bottom, text="Save SVG", command=self._on_save).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(bottom, text="Export PDF", command=self._on_export_pdf).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(bottom, text="Export all → Downloads", command=self._on_export_all_downloads).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(bottom, text="Quit", command=self._quit).pack(side=tk.LEFT)

        self._do_redraw()

    def _quit(self) -> None:
        self.master.destroy()

    def _schedule_redraw(self, *_args: object) -> None:
        p = self._try_params()
        if p is not None:
            save_params(p)
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(REDRAW_MS, self._do_redraw)

    def _try_params(self) -> Params | None:
        try:
            values = {key: self._vars[key].get() for key, _l, _k in FIELD_SPEC}
            p = params_from_strings(values)
        except ValueError:
            return None
        if validate(p) is not None:
            return None
        return p

    def _do_redraw(self) -> None:
        self._after_id = None
        p = self._try_params()
        if p is None:
            for c in self._canvases.values():
                c.delete("all")
                c.create_text(
                    CANVAS_SIZE // 2,
                    CANVAS_SIZE // 2,
                    text="Enter valid parameters.\nPreviews update automatically.",
                    fill="#737373",
                    justify=tk.CENTER,
                )
            self._status_var.set("Invalid or incomplete input.")
            return

        for name in LAYER_NAMES:
            draw_preview(self._canvases[name], p, name)
        self._status_var.set(
            "Cut outlines: red stroke only, 1 cm margin, 1 SVG unit = 1 cm. "
            "Preview: blue electrode pizza minus strips/hub (not in SVG/PDF). "
            "Export all → Downloads: 4 files to ~/Downloads (overwrites same names)."
        )

    def _on_save(self) -> None:
        p = self._try_params()
        if p is None:
            messagebox.showerror("Cannot save", "Fix inputs until previews are valid.")
            return

        out_dir = filedialog.askdirectory(title="Choose folder for layer SVG files")
        if not out_dir:
            return
        folder = Path(out_dir)
        files = {
            "fabric_rings.svg": build_svg_fabric_rings(p),
            "fabric_slices.svg": build_svg_fabric_slices(p),
        }
        try:
            for name, svg in files.items():
                (folder / name).write_text(svg, encoding="utf-8")
        except OSError as e:
            messagebox.showerror("Save failed", str(e))
            return
        messagebox.showinfo("Saved", f"Wrote {len(files)} SVG files to:\n{folder.resolve()}")

    def _on_export_pdf(self) -> None:
        p = self._try_params()
        if p is None:
            messagebox.showerror("Cannot export", "Fix inputs until previews are valid.")
            return
        out_dir = filedialog.askdirectory(title="Choose folder for PDF files")
        if not out_dir:
            return
        folder = Path(out_dir)
        try:
            export_cut_pdfs(p, folder)
        except Exception as e:
            messagebox.showerror("Export PDF failed", str(e))
            return
        messagebox.showinfo(
            "Exported",
            f"Wrote fabric_rings.pdf and fabric_slices.pdf to:\n{folder.resolve()}",
        )

    def _on_export_all_downloads(self) -> None:
        p = self._try_params()
        if p is None:
            messagebox.showerror("Cannot export", "Fix inputs until previews are valid.")
            return
        folder = Path.home() / "Downloads"
        folder.mkdir(parents=True, exist_ok=True)
        svgs = {
            "fabric_rings.svg": build_svg_fabric_rings(p),
            "fabric_slices.svg": build_svg_fabric_slices(p),
        }
        try:
            for name, svg in svgs.items():
                (folder / name).write_text(svg, encoding="utf-8")
            export_cut_pdfs(p, folder)
        except Exception as e:
            messagebox.showerror("Export failed", str(e))
            return
        self._status_var.set(f"Exported 4 files to {folder.resolve()}")
        messagebox.showinfo(
            "Exported",
            f"Wrote 4 files (fabric_rings.svg, fabric_slices.svg, "
            f"fabric_rings.pdf, fabric_slices.pdf) to:\n{folder.resolve()}",
        )


def main() -> None:
    root = tk.Tk()
    root.title("Fabric Pattern Generator")
    root.minsize(1120, 700)
    FabricPatternApp(root)
    root.mainloop()
