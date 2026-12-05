"""Full-TIN orthographic rendering; no triangle sampling or retriangulation.

Project vertices once with NumPy and paint original faces back to front in Agg.
Using a 2D collection avoids mplot3d's per-face 3D projection overhead. Depth
sorting is the same painter approach as Poly3DCollection, not a z-buffer.
"""
from io import BytesIO
import threading
import numpy as np
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import Normalize
from matplotlib.ticker import FuncFormatter
from matplotlib import colormaps
from matplotlib.collections import PolyCollection

RENDER_LOCK = threading.Lock()
ISOMETRIC_ELEVATION = np.degrees(np.arctan(1 / np.sqrt(2)))
WIRE_FRAME_FACE_LIMIT = 8000  # affects edge strokes only, never face coverage


def project(points, angle):
    """Rigid orthographic projection: screen X/Y and depth towards the viewer."""
    azimuth = np.radians(angle % 360)
    elevation = np.radians(ISOMETRIC_ELEVATION)
    sa, ca = np.sin(azimuth), np.cos(azimuth)
    se, ce = np.sin(elevation), np.cos(elevation)
    basis = np.array([[-sa, ca, 0], [-se*ca, -se*sa, ce], [ce*ca, ce*sa, se]])
    # Local origin preserves precision with Polish projected coordinates.
    return (points - points[0]) @ basis.T


def render(mesh, angle=45, dark=False, *, report=False, height=5.2):
    with RENDER_LOCK:
        bg = "#111820" if dark else "#FFFFFF"
        fg = "#EDF3F5" if dark else "#172832"
        fig = Figure(figsize=(8, height), dpi=180 if report else 140, facecolor=bg)
        FigureCanvasAgg(fig)
        ax = fig.add_subplot(111)
        ax.set_facecolor(bg)
        count = len(mesh.faces)
        projected = project(mesh.points, angle)
        order = np.argsort(projected[mesh.faces, 2].mean(axis=1), kind='stable')
        zmin,zmax = mesh.stats['zmin'],mesh.stats['zmax']
        flat = zmax == zmin
        norm = Normalize(zmin-.5,zmax+.5) if flat else Normalize(zmin,zmax)
        heights = mesh.points[mesh.faces, 2].mean(axis=1)
        colors = colormaps['viridis'](norm(heights[order]))
        coll = PolyCollection(projected[mesh.faces[order], :2], facecolors=colors,
                              edgecolors=(.1,.2,.2,.20) if not report and count < WIRE_FRAME_FACE_LIMIT else 'none',
                              linewidths=.18, antialiaseds=False)
        ax.add_collection(coll)
        # Ignore unused points when fitting the model in the image. Real holes,
        # disconnected components and concavities remain absent from the faces.
        used = projected[np.unique(mesh.faces), :2]
        low, high = used.min(axis=0), used.max(axis=0)
        margin = np.maximum(high - low, .01) * .04
        ax.set_xlim(low[0]-margin[0], high[0]+margin[0])
        ax.set_ylim(low[1]-margin[1], high[1]+margin[1])
        ax.set_aspect('equal', adjustable='box')
        ax.set_axis_off()
        scalar = matplotlib.cm.ScalarMappable(norm=norm, cmap='viridis')
        colorbar = fig.colorbar(scalar, ax=ax, shrink=.65, pad=.02, fraction=.035)
        colorbar.set_label('Rzędna [m]', color=fg, fontsize=12 if report else 10)
        colorbar.set_ticks([zmin] if flat else np.linspace(zmin,zmax,6))
        colorbar.ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:,.2f}'.replace(',', ' ').replace('.', ',')))
        colorbar.ax.tick_params(colors=fg, labelsize=11 if report else 9)
        fig.subplots_adjust(left=0, right=.88, top=1, bottom=.08)
        buffer = BytesIO()
        fig.savefig(buffer, format='png', facecolor=bg,
                    **({'bbox_inches': 'tight', 'pad_inches': .04} if report else {}))
        fig.clear()
        return buffer.getvalue()
