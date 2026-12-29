"""Fusion 360-style 3D CAD viewport with interactive ViewCube (NumPy + QPainter).

Controls (Fusion 360 compatible + laptop/trackpad friendly):
- Shift + Middle drag / Left drag : Orbit around target
- Middle drag / Right drag        : Pan camera
- Mouse wheel                     : Smooth cursor-anchored zoom
- Double-click Middle button / F  : Fit all visible geometry (Home)
- Drag / Click ViewCube           : Orbit or animate to face / edge / corner view
"""

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

Point3D = Tuple[float, float, float]

# Preset CAD Z-up views: (yaw_deg, pitch_deg)
VIEW_PRESETS: Dict[str, Tuple[float, float]] = {
    "front": (0.0, 0.0),
    "back": (180.0, 0.0),
    "right": (90.0, 0.0),
    "left": (-90.0, 0.0),
    "top": (0.0, 90.0),
    "bottom": (0.0, -90.0),
    "iso": (45.0, 35.2644),
}

# Unit cube faces in CAD Z-up world coordinates.
# Each entry: (key, label, normal, u_axis, v_axis, 4 corner vertices CCW when viewed from outside)
_CUBE_FACES = [
    ("front", "前", (0, -1, 0), (1, 0, 0), (0, 0, 1),
     [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)]),
    ("back", "后", (0, 1, 0), (-1, 0, 0), (0, 0, 1),
     [(1, 1, -1), (-1, 1, -1), (-1, 1, 1), (1, 1, 1)]),
    ("right", "右", (1, 0, 0), (0, 1, 0), (0, 0, 1),
     [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]),
    ("left", "左", (-1, 0, 0), (0, -1, 0), (0, 0, 1),
     [(-1, 1, -1), (-1, -1, -1), (-1, -1, 1), (-1, 1, 1)]),
    ("top", "顶", (0, 0, 1), (1, 0, 0), (0, 1, 0),
     [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
    ("bottom", "底", (0, 0, -1), (1, 0, 0), (0, -1, 0),
     [(-1, 1, -1), (1, 1, -1), (1, -1, -1), (-1, -1, -1)]),
]


def _camera_basis(yaw_deg: float, pitch_deg: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute orthonormal (right, up, cam_dir) basis for Z-up turntable camera.

    Free of gimbal lock even at pitch = +/-90 deg (Top / Bottom views).
    """
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    cp = math.cos(pitch)
    sp = math.sin(pitch)
    cy = math.cos(yaw)
    sy = math.sin(yaw)

    cam_dir = np.array([cp * sy, -cp * cy, sp], dtype=np.float64)
    right = np.array([cy, sy, 0.0], dtype=np.float64)
    up = np.cross(cam_dir, right)
    # Normalize defensively for floating-point stability
    up /= np.linalg.norm(up)
    return right, up, cam_dir


def _shortest_angle_delta(src: float, dst: float) -> float:
    return (dst - src + 180.0) % 360.0 - 180.0


def _direction_to_yaw_pitch(vec: Sequence[float]) -> Tuple[float, float]:
    """Convert a target->camera world direction vector into (yaw_deg, pitch_deg)."""
    v = np.array(vec, dtype=np.float64)
    n = np.linalg.norm(v)
    if n < 1e-12:
        return VIEW_PRESETS["iso"]
    v /= n
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, float(v[2])))))
    if abs(v[0]) < 1e-9 and abs(v[1]) < 1e-9:
        yaw = 0.0
    else:
        yaw = math.degrees(math.atan2(float(v[0]), float(-v[1])))
    return yaw, pitch


def _nice_grid_step(span: float) -> float:
    if span <= 0.0:
        return 1.0
    raw = span / 10.0
    exp = math.floor(math.log10(raw))
    frac = raw / (10.0 ** exp)
    if frac <= 1.5:
        nice = 1.0
    elif frac <= 3.5:
        nice = 2.0
    elif frac <= 7.5:
        nice = 5.0
    else:
        nice = 10.0
    return nice * (10.0 ** exp)


class Viewport3DWidget(QWidget):
    """High-performance Fusion 360-style 3D CAD viewer for cable harness polylines."""

    branch_clicked = Signal(int)  # Emits branch index when left-clicked without drag

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 320)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        # Scene data
        self._branches: List[np.ndarray] = []  # Scaled display coordinates
        self._visible_mask: List[bool] = []
        self._active_idx: int = -1
        self._unit: str = "mm"
        self._show_grid: bool = True
        self._show_origin: bool = True
        self._show_nodes: bool = False
        self._perspective: bool = False
        self._drag_highlight: bool = False

        # Camera state (preserved across edits/highlights/layer toggles)
        self._yaw: float = VIEW_PRESETS["iso"][0]
        self._pitch: float = VIEW_PRESETS["iso"][1]
        self._target: np.ndarray = np.zeros(3, dtype=np.float64)
        self._scale: float = 2.0  # pixels per world unit
        self._has_user_view: bool = False

        # Mouse interaction state
        self._drag_mode: Optional[str] = None  # "orbit", "pan", "cube_orbit"
        self._last_pos = QPointF()
        self._press_pos = QPointF()
        self._drag_distance: float = 0.0

        # ViewCube overlay state
        self._cube_size: float = 112.0
        self._cube_margin: float = 18.0
        self._hovered_zone: Optional[Tuple[str, Tuple[int, int, int]]] = None
        self._hover_home_btn: bool = False

        # Cached projected ViewCube zones for exact hit testing
        self._cube_hit_zones: List[Tuple[QPolygonF, str, Tuple[int, int, int]]] = []
        # Cached projected branch polylines for click picking
        self._picked_polylines: List[Tuple[int, np.ndarray]] = []

        # Smooth camera animation timer
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._step_animation)
        self._anim_active = False
        self._anim_step = 0
        self._anim_steps = 12
        self._anim_start_yaw = 0.0
        self._anim_start_pitch = 0.0
        self._anim_start_target = np.zeros(3)
        self._anim_start_scale = 1.0
        self._anim_dst_yaw = 0.0
        self._anim_dst_pitch = 0.0
        self._anim_dst_target = np.zeros(3)
        self._anim_dst_scale = 1.0

    # ----------------------------------------------------------
    # Public API
    # ----------------------------------------------------------
    def set_scene(
        self,
        branches: Sequence[Sequence[Point3D]],
        scale: float = 1.0,
        unit: str = "mm",
        visible_mask: Optional[Sequence[bool]] = None,
        active_idx: int = -1,
        auto_fit: bool = False,
    ) -> None:
        """Update displayed branches without resetting camera unless `auto_fit` is True."""
        self._branches = [
            np.asarray(b, dtype=np.float64) * scale if len(b) else np.empty((0, 3))
            for b in branches
        ]
        if visible_mask is None:
            self._visible_mask = [True] * len(self._branches)
        else:
            self._visible_mask = list(visible_mask)
        self._active_idx = active_idx
        self._unit = unit

        if auto_fit or not self._has_user_view:
            self.fit_all(animate=False)
            self._has_user_view = len(self._branches) > 0
        self.update()

    def set_active_branch(self, idx: int) -> None:
        self._active_idx = idx
        self.update()

    def set_display_options(
        self,
        show_grid: Optional[bool] = None,
        show_origin: Optional[bool] = None,
        show_nodes: Optional[bool] = None,
        perspective: Optional[bool] = None,
    ) -> None:
        if show_grid is not None:
            self._show_grid = show_grid
        if show_origin is not None:
            self._show_origin = show_origin
        if show_nodes is not None:
            self._show_nodes = show_nodes
        if perspective is not None:
            self._perspective = perspective
        self.update()

    def set_drag_highlight(self, active: bool) -> None:
        if self._drag_highlight != active:
            self._drag_highlight = active
            self.update()

    def is_perspective(self) -> bool:
        return self._perspective

    def get_camera_state(self) -> Tuple[float, float, Point3D, float]:
        return (
            self._yaw,
            self._pitch,
            (float(self._target[0]), float(self._target[1]), float(self._target[2])),
            self._scale,
        )

    def _collect_visible_points(self, only_idx: Optional[int] = None) -> np.ndarray:
        chunks = []
        for i, arr in enumerate(self._branches):
            if arr.shape[0] == 0:
                continue
            if only_idx is not None:
                if i == only_idx:
                    chunks.append(arr)
            elif i < len(self._visible_mask) and self._visible_mask[i]:
                chunks.append(arr)
        if not chunks:
            return np.empty((0, 3), dtype=np.float64)
        return np.vstack(chunks)

    def _compute_fit(
        self, pts: np.ndarray, yaw: float, pitch: float
    ) -> Tuple[np.ndarray, float]:
        if pts.shape[0] == 0:
            return np.zeros(3, dtype=np.float64), 2.0

        right, up, cam_dir = _camera_basis(yaw, pitch)
        center_world = 0.5 * (pts.min(axis=0) + pts.max(axis=0))
        rel = pts - center_world

        u = rel @ right
        v = rel @ up
        d = rel @ cam_dir

        u_min, u_max = float(u.min()), float(u.max())
        v_min, v_max = float(v.min()), float(v.max())
        d_min, d_max = float(d.min()), float(d.max())

        u_mid = 0.5 * (u_min + u_max)
        v_mid = 0.5 * (v_min + v_max)
        d_mid = 0.5 * (d_min + d_max)
        target = center_world + right * u_mid + up * v_mid + cam_dir * d_mid

        span_u = u_max - u_min
        span_v = v_max - v_min
        span_d = d_max - d_min
        max_span = max(span_u, span_v, span_d, 1e-6)

        # Fallback padding for purely horizontal/vertical lines or single points.
        span_u = max(span_u, max_span * 0.05)
        span_v = max(span_v, max_span * 0.05)

        w = max(120, self.width() - 40)
        h = max(120, self.height() - 40)
        # Keep model comfortably framed (~78% of viewport) in every orientation.
        fill_ratio = 0.78 if not self._perspective else 0.72
        scale = min((w * fill_ratio) / span_u, (h * fill_ratio) / span_v)
        scale = max(1e-6, min(scale, 1e7))
        return target, scale

    def fit_all(self, animate: bool = True) -> None:
        pts = self._collect_visible_points()
        if pts.shape[0] == 0:
            pts = np.vstack([a for a in self._branches if a.shape[0] > 0]) if any(
                a.shape[0] > 0 for a in self._branches
            ) else np.empty((0, 3))
        target, scale = self._compute_fit(pts, self._yaw, self._pitch)
        if animate and self.isVisible():
            self._animate_to(self._yaw, self._pitch, target, scale)
        else:
            self._anim_timer.stop()
            self._anim_active = False
            self._target = target
            self._scale = scale
            self.update()

    def fit_branch(self, idx: int, animate: bool = True) -> None:
        pts = self._collect_visible_points(only_idx=idx)
        if pts.shape[0] == 0:
            return
        target, scale = self._compute_fit(pts, self._yaw, self._pitch)
        if animate and self.isVisible():
            self._animate_to(self._yaw, self._pitch, target, scale)
        else:
            self._target = target
            self._scale = scale
            self.update()

    def go_home(self, animate: bool = True) -> None:
        """Reset orientation to Isometric AND fit all visible geometry cleanly."""
        yaw, pitch = VIEW_PRESETS["iso"]
        pts = self._collect_visible_points()
        target, scale = self._compute_fit(pts, yaw, pitch)
        self._has_user_view = True
        if animate and self.isVisible():
            self._animate_to(yaw, pitch, target, scale)
        else:
            self._yaw, self._pitch = yaw, pitch
            self._target, self._scale = target, scale
            self.update()

    def set_view(self, view_name: str, fit: bool = True, animate: bool = True) -> None:
        """Smoothly switch to a named CAD view (front/back/left/right/top/bottom/iso)."""
        if view_name not in VIEW_PRESETS:
            return
        yaw, pitch = VIEW_PRESETS[view_name]
        self._set_orientation(yaw, pitch, fit=fit, animate=animate)

    def _set_orientation(
        self, yaw: float, pitch: float, fit: bool = True, animate: bool = True
    ) -> None:
        pitch = max(-90.0, min(90.0, pitch))
        if fit:
            pts = self._collect_visible_points()
            target, scale = self._compute_fit(pts, yaw, pitch)
        else:
            target, scale = self._target.copy(), self._scale
        self._has_user_view = True
        if animate and self.isVisible():
            self._animate_to(yaw, pitch, target, scale)
        else:
            self._yaw, self._pitch = yaw, pitch
            self._target, self._scale = target, scale
            self.update()

    def _animate_to(
        self, dst_yaw: float, dst_pitch: float, dst_target: np.ndarray, dst_scale: float
    ) -> None:
        self._anim_start_yaw = self._yaw
        self._anim_start_pitch = self._pitch
        self._anim_start_target = self._target.copy()
        self._anim_start_scale = max(1e-9, self._scale)

        self._anim_dst_yaw = self._yaw + _shortest_angle_delta(self._yaw, dst_yaw)
        self._anim_dst_pitch = dst_pitch
        self._anim_dst_target = dst_target.copy()
        self._anim_dst_scale = max(1e-9, dst_scale)

        self._anim_step = 0
        self._anim_active = True
        self._anim_timer.start()

    def _step_animation(self) -> None:
        self._anim_step += 1
        raw_t = min(1.0, self._anim_step / float(self._anim_steps))
        # Ease-out cubic for silky Fusion 360 snap feel.
        t = 1.0 - (1.0 - raw_t) ** 3

        self._yaw = self._anim_start_yaw + (self._anim_dst_yaw - self._anim_start_yaw) * t
        self._pitch = self._anim_start_pitch + (self._anim_dst_pitch - self._anim_start_pitch) * t
        self._target = self._anim_start_target + (self._anim_dst_target - self._anim_start_target) * t
        # Interpolate scale logarithmically so zoom feels visually linear.
        log_s0 = math.log(self._anim_start_scale)
        log_s1 = math.log(self._anim_dst_scale)
        self._scale = math.exp(log_s0 + (log_s1 - log_s0) * t)

        if raw_t >= 1.0:
            self._anim_timer.stop()
            self._anim_active = False
            self._yaw = (self._anim_dst_yaw + 180.0) % 360.0 - 180.0
        self.update()

    # ----------------------------------------------------------
    # Coordinate Projection
    # ----------------------------------------------------------
    def _project_points(self, pts: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Project Nx3 world points into screen (sx, sy, depth) arrays."""
        right, up, cam_dir = _camera_basis(self._yaw, self._pitch)
        rel = pts - self._target
        u = rel @ right
        v = rel @ up
        d = rel @ cam_dir  # Positive toward camera

        cx = self.width() * 0.5
        cy = self.height() * 0.5

        if self._perspective:
            # 35 deg vertical FOV matched to ortho scale at target plane.
            half_h = max(10.0, self.height() * 0.5)
            tan_half_fov = math.tan(math.radians(17.5))
            cam_dist = half_h / max(1e-9, self._scale * tan_half_fov)
            denom = np.maximum(cam_dist * 0.05, cam_dist - d)
            factor = cam_dist / denom
            sx = cx + u * self._scale * factor
            sy = cy - v * self._scale * factor
        else:
            sx = cx + u * self._scale
            sy = cy - v * self._scale
        return sx, sy, d

    # ----------------------------------------------------------
    # ViewCube Geometry & Hit Testing
    # ----------------------------------------------------------
    def _cube_center(self) -> Tuple[float, float]:
        r = self._cube_size * 0.5
        return (self.width() - self._cube_margin - r, self._cube_margin + r + 14.0)

    def _home_btn_rect(self) -> QRectF:
        cx, cy = self._cube_center()
        r = self._cube_size * 0.5
        return QRectF(cx - r - 2.0, cy - r - 22.0, 26.0, 22.0)

    def _project_cube_pt(self, pt: Sequence[float], cube_scale: float) -> Tuple[float, float, float]:
        right, up, cam_dir = _camera_basis(self._yaw, self._pitch)
        p = np.asarray(pt, dtype=np.float64)
        u = float(np.dot(p, right))
        v = float(np.dot(p, up))
        d = float(np.dot(p, cam_dir))
        cx, cy = self._cube_center()
        # Mild perspective on the ViewCube gives crisp 3D depth reading.
        pf = 1.0 / (1.0 - d * 0.14)
        return (cx + u * cube_scale * pf, cy - v * cube_scale * pf, d)

    def _hit_test_cube(self, pos: QPointF) -> Optional[Tuple[str, Tuple[int, int, int]]]:
        for poly, label, direction in reversed(self._cube_hit_zones):
            if poly.containsPoint(pos, Qt.OddEvenFill):
                return (label, direction)
        return None

    # ----------------------------------------------------------
    # Painting
    # ----------------------------------------------------------
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        # Clean CAD viewport background (subtle cool white gradient feel).
        painter.fillRect(self.rect(), QColor("#F8FAFC"))

        if self._show_grid:
            self._draw_grid(painter)

        if self._show_origin:
            self._draw_origin_axes(painter)

        self._draw_branches(painter)

        if not self._branches:
            self._draw_empty_hint(painter)

        self._draw_view_cube(painter)
        self._draw_hud(painter)

        if self._drag_highlight:
            pen = QPen(QColor("#2563EB"), 3.0, Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(QBrush(QColor(37, 99, 235, 18)))
            painter.drawRoundedRect(self.rect().adjusted(4, 4, -4, -4), 8, 8)
            painter.setPen(QColor("#1D4ED8"))
            painter.setFont(QFont("Microsoft YaHei", 13, QFont.Bold))
            painter.drawText(self.rect(), Qt.AlignCenter, "松开鼠标以导入 DXF / STEP 模型")
        painter.end()

    def _draw_grid(self, painter: QPainter) -> None:
        pts = self._collect_visible_points()
        if pts.shape[0] > 0:
            span = float(np.max(pts.max(axis=0) - pts.min(axis=0)))
            center_x = float(0.5 * (pts[:, 0].min() + pts[:, 0].max()))
            center_y = float(0.5 * (pts[:, 1].min() + pts[:, 1].max()))
            z_plane = float(pts[:, 2].min()) if pts[:, 2].min() < 0 else 0.0
        else:
            span = 100.0
            center_x, center_y, z_plane = 0.0, 0.0, 0.0

        step = _nice_grid_step(max(span, 1e-6))
        half_steps = 8
        gx0 = math.floor(center_x / step) * step
        gy0 = math.floor(center_y / step) * step

        lines = []
        for k in range(-half_steps, half_steps + 1):
            x = gx0 + k * step
            y = gy0 + k * step
            is_major = (k == 0) or (round(x / step) % 5 == 0)
            lines.append(((x, gy0 - half_steps * step, z_plane), (x, gy0 + half_steps * step, z_plane), is_major))
            lines.append(((gx0 - half_steps * step, y, z_plane), (gx0 + half_steps * step, y, z_plane), is_major))

        coords = np.array([p for a, b, _ in lines for p in (a, b)], dtype=np.float64)
        sx, sy, _ = self._project_points(coords)

        minor_pen = QPen(QColor("#E2E8F0"), 1.0)
        major_pen = QPen(QColor("#CBD5E1"), 1.2)
        for i, (_, _, is_major) in enumerate(lines):
            painter.setPen(major_pen if is_major else minor_pen)
            painter.drawLine(QPointF(sx[2 * i], sy[2 * i]), QPointF(sx[2 * i + 1], sy[2 * i + 1]))

    def _draw_origin_axes(self, painter: QPainter) -> None:
        pts = self._collect_visible_points()
        if pts.shape[0] > 0:
            max_extent = float(np.max(np.abs(pts)))
            span = float(np.max(pts.max(axis=0) - pts.min(axis=0)))
            axis_len = max(span * 0.16, max_extent * 0.12, 1e-5)
        else:
            axis_len = 25.0

        coords = np.array([
            [0.0, 0.0, 0.0],
            [axis_len, 0.0, 0.0],
            [0.0, axis_len, 0.0],
            [0.0, 0.0, axis_len],
            [axis_len * 1.16, 0.0, 0.0],
            [0.0, axis_len * 1.16, 0.0],
            [0.0, 0.0, axis_len * 1.16],
        ], dtype=np.float64)
        sx, sy, _ = self._project_points(coords)
        origin = QPointF(sx[0], sy[0])

        font = QFont("Microsoft YaHei", 9, QFont.Bold)
        painter.setFont(font)

        axes = [
            (1, 4, "X", QColor("#DC2626")),
            (2, 5, "Y", QColor("#16A34A")),
            (3, 6, "Z", QColor("#2563EB")),
        ]
        for end_i, lbl_i, label, color in axes:
            pen = QPen(color, 2.2)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawLine(origin, QPointF(sx[end_i], sy[end_i]))
            painter.drawText(
                QRectF(sx[lbl_i] - 10, sy[lbl_i] - 10, 20, 20),
                Qt.AlignCenter,
                label,
            )

    def _draw_branches(self, painter: QPainter) -> None:
        self._picked_polylines = []
        if not self._branches:
            return

        # Draw inactive branches first, then active branch cleanly on top.
        order = [i for i in range(len(self._branches)) if i != self._active_idx]
        if 0 <= self._active_idx < len(self._branches):
            order.append(self._active_idx)

        for i in order:
            if i < len(self._visible_mask) and not self._visible_mask[i]:
                continue
            pts = self._branches[i]
            if pts.shape[0] < 2:
                continue

            sx, sy, _ = self._project_points(pts)
            poly_arr = np.column_stack([sx, sy])
            self._picked_polylines.append((i, poly_arr))

            poly = QPolygonF([QPointF(float(x), float(y)) for x, y in zip(sx, sy)])

            if self._active_idx == -1:
                pen = QPen(QColor("#2563EB"), 2.4)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                node_color = QColor("#1E3A8A")
                node_r = 2.8
            elif self._active_idx == i:
                pen = QPen(QColor("#EF4444"), 3.6)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                node_color = QColor("#7F1D1D")
                node_r = 3.4
            else:
                pen = QPen(QColor(148, 163, 184, 150), 1.5, Qt.DashLine)
                node_color = QColor("#94A3B8")
                node_r = 2.0

            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPolyline(poly)

            if self._show_nodes:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(node_color))
                for x, y in zip(sx, sy):
                    painter.drawEllipse(QPointF(float(x), float(y)), node_r, node_r)

            # Active branch highlights start (green), end (red), and direction arrow.
            if self._active_idx == i:
                self._draw_direction_arrow(painter, sx, sy)
                painter.setPen(QPen(Qt.white, 1.5))
                painter.setBrush(QBrush(QColor("#16A34A")))  # Start = green
                painter.drawEllipse(QPointF(float(sx[0]), float(sy[0])), 5.5, 5.5)
                painter.setBrush(QBrush(QColor("#DC2626")))  # End = red
                painter.drawEllipse(QPointF(float(sx[-1]), float(sy[-1])), 5.5, 5.5)

    def _draw_direction_arrow(
        self, painter: QPainter, sx: np.ndarray, sy: np.ndarray
    ) -> None:
        if len(sx) < 2:
            return
        # Find projected midpoint along polyline length.
        dx = np.diff(sx)
        dy = np.diff(sy)
        seg_len = np.hypot(dx, dy)
        total = float(seg_len.sum())
        if total < 18.0:
            return
        half = total * 0.5
        acc = 0.0
        seg_i = 0
        for j, l in enumerate(seg_len):
            if acc + l >= half:
                seg_i = j
                break
            acc += l
        if seg_len[seg_i] < 1e-6:
            return
        t = (half - acc) / seg_len[seg_i]
        mx = float(sx[seg_i] + t * dx[seg_i])
        my = float(sy[seg_i] + t * dy[seg_i])
        ux = float(dx[seg_i] / seg_len[seg_i])
        uy = float(dy[seg_i] / seg_len[seg_i])
        nx, ny = -uy, ux

        size = 9.0
        tip = QPointF(mx + ux * size * 0.6, my + uy * size * 0.6)
        left_pt = QPointF(mx - ux * size * 0.6 + nx * size * 0.45, my - uy * size * 0.6 + ny * size * 0.45)
        right_pt = QPointF(mx - ux * size * 0.6 - nx * size * 0.45, my - uy * size * 0.6 - ny * size * 0.45)
        painter.setPen(QPen(Qt.white, 1.0))
        painter.setBrush(QBrush(QColor("#DC2626")))
        painter.drawPolygon(QPolygonF([tip, left_pt, right_pt]))

    def _draw_empty_hint(self, painter: QPainter) -> None:
        painter.setPen(QColor("#94A3B8"))
        font = QFont("Microsoft YaHei", 11)
        painter.setFont(font)
        painter.drawText(
            self.rect(),
            Qt.AlignCenter,
            "将 DXF / STEP 文件拖拽到此处，或点击左上角“导入 CAD 模型”",
        )

    def _draw_view_cube(self, painter: QPainter) -> None:
        self._cube_hit_zones = []
        cube_scale = self._cube_size * 0.255

        # Draw Home button above top-left of ViewCube.
        home_rect = self._home_btn_rect()
        painter.setPen(QPen(QColor("#94A3B8" if not self._hover_home_btn else "#2563EB"), 1.2))
        painter.setBrush(QBrush(QColor("#DBEAFE" if self._hover_home_btn else "#FFFFFF")))
        painter.drawRoundedRect(home_rect, 4, 4)
        painter.setPen(QColor("#1E3A8A" if self._hover_home_btn else "#475569"))
        painter.setFont(QFont("Segoe UI Symbol", 10, QFont.Bold))
        painter.drawText(home_rect, Qt.AlignCenter, "⌂")

        # Sort visible faces back-to-front using camera dot product.
        _, _, cam_dir = _camera_basis(self._yaw, self._pitch)
        visible_faces = []
        for key, label, normal, u_axis, v_axis, verts in _CUBE_FACES:
            dot_cam = float(np.dot(np.array(normal, dtype=np.float64), cam_dir))
            if dot_cam > -0.05:
                visible_faces.append((dot_cam, key, label, normal, u_axis, v_axis, verts))
        visible_faces.sort(key=lambda item: item[0])

        edge_band = 0.22
        u_splits = [-1.0, -1.0 + 2 * edge_band, 1.0 - 2 * edge_band, 1.0]
        v_splits = [-1.0, -1.0 + 2 * edge_band, 1.0 - 2 * edge_band, 1.0]

        for dot_cam, key, label, normal, u_axis, v_axis, verts in visible_faces:
            n_vec = np.array(normal, dtype=np.float64)
            u_vec = np.array(u_axis, dtype=np.float64)
            v_vec = np.array(v_axis, dtype=np.float64)

            # Base face shading simulates subtle top-light studio look like Fusion 360.
            shade = int(218 + 30 * max(0.0, dot_cam))
            base_color = QColor(shade, shade + 2, min(255, shade + 5))

            proj_corners = [self._project_cube_pt(v, cube_scale) for v in verts]
            face_poly = QPolygonF([QPointF(p[0], p[1]) for p in proj_corners])
            painter.setPen(QPen(QColor("#64748B"), 1.2))
            painter.setBrush(QBrush(base_color))
            painter.drawPolygon(face_poly)

            # Build 3x3 interactive hit zones (center face, 4 edges, 4 corners).
            for iu in range(3):
                for iv in range(3):
                    ua, ub = u_splits[iu], u_splits[iu + 1]
                    va, vb = v_splits[iv], v_splits[iv + 1]
                    zone_verts = [
                        n_vec + u_vec * ua + v_vec * va,
                        n_vec + u_vec * ub + v_vec * va,
                        n_vec + u_vec * ub + v_vec * vb,
                        n_vec + u_vec * ua + v_vec * vb,
                    ]
                    zone_proj = [self._project_cube_pt(zv, cube_scale) for zv in zone_verts]
                    zone_poly = QPolygonF([QPointF(p[0], p[1]) for p in zone_proj])

                    du = iu - 1
                    dv = iv - 1
                    dir_vec = n_vec + u_vec * du + v_vec * dv
                    dir_key = (int(round(dir_vec[0])), int(round(dir_vec[1])), int(round(dir_vec[2])))
                    if du == 0 and dv == 0:
                        zone_label = label
                    else:
                        zone_label = self._format_dir_label(dir_key)

                    self._cube_hit_zones.append((zone_poly, zone_label, dir_key))

                    if self._hovered_zone is not None and self._hovered_zone[1] == dir_key:
                        painter.setPen(QPen(QColor("#2563EB"), 1.0))
                        painter.setBrush(QBrush(QColor(59, 130, 246, 150)))
                        painter.drawPolygon(zone_poly)

            # Draw face label centered on the face.
            cx = sum(p[0] for p in proj_corners) * 0.25
            cy = sum(p[1] for p in proj_corners) * 0.25
            painter.setPen(QColor("#1E293B"))
            painter.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
            painter.drawText(QRectF(cx - 18, cy - 12, 36, 24), Qt.AlignCenter, label)

    @staticmethod
    def _format_dir_label(direction: Tuple[int, int, int]) -> str:
        x, y, z = direction
        parts = []
        if y < 0:
            parts.append("前")
        elif y > 0:
            parts.append("后")
        if x > 0:
            parts.append("右")
        elif x < 0:
            parts.append("左")
        if z > 0:
            parts.append("顶")
        elif z < 0:
            parts.append("底")
        return "-".join(parts) if parts else "等轴"

    def _draw_hud(self, painter: QPainter) -> None:
        font = QFont("Microsoft YaHei", 8)
        painter.setFont(font)
        fm = painter.fontMetrics()

        # Bottom-right view mode + stats badge (always drawn).
        visible_count = sum(1 for v in self._visible_mask if v)
        total_pts = sum(
            self._branches[i].shape[0]
            for i in range(len(self._branches))
            if i < len(self._visible_mask) and self._visible_mask[i]
        )
        mode_str = "透视" if self._perspective else "正交"
        stats_text = f"{mode_str}  |  {self._unit}  |  可见分支: {visible_count}/{len(self._branches)}  |  点数: {total_pts}"
        sw = fm.horizontalAdvance(stats_text)
        stat_rect = QRectF(self.width() - sw - 30, self.height() - 32, sw + 18, 22)
        painter.setPen(QPen(QColor("#E2E8F0"), 1.0))
        painter.setBrush(QBrush(QColor(255, 255, 255, 220)))
        painter.drawRoundedRect(stat_rect, 6, 6)
        painter.setPen(QColor("#64748B"))
        painter.drawText(stat_rect, Qt.AlignCenter, stats_text)

        # Bottom-left interaction legend pill (adapts cleanly on narrow windows, never overlaps).
        hint_full = "左键/Shift+中键: 旋转  |  中键/右键: 平移  |  滚轮: 缩放  |  双击中键/F: 全图"
        hint_short = "左键: 旋转  |  中/右键: 平移  |  滚轮: 缩放  |  F: 全图"
        available_w = stat_rect.left() - 24
        if fm.horizontalAdvance(hint_full) + 18 <= available_w:
            hint_text = hint_full
        elif fm.horizontalAdvance(hint_short) + 18 <= available_w:
            hint_text = hint_short
        else:
            return
        tw = fm.horizontalAdvance(hint_text)
        pill_rect = QRectF(12, self.height() - 32, tw + 18, 22)
        painter.setPen(QPen(QColor("#E2E8F0"), 1.0))
        painter.setBrush(QBrush(QColor(255, 255, 255, 220)))
        painter.drawRoundedRect(pill_rect, 6, 6)
        painter.setPen(QColor("#64748B"))
        painter.drawText(pill_rect, Qt.AlignCenter, hint_text)

    # ----------------------------------------------------------
    # Mouse & Keyboard Events (Fusion 360 Ergonomics)
    # ----------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.setFocus()
        pos = event.position()
        self._last_pos = pos
        self._press_pos = pos
        self._drag_distance = 0.0

        if event.button() == Qt.LeftButton:
            if self._home_btn_rect().contains(pos):
                self.go_home(animate=True)
                return
            if self._hit_test_cube(pos) is not None:
                self._drag_mode = "cube_orbit"
                self._anim_timer.stop()
                self._anim_active = False
                return
            self._drag_mode = "orbit"
            self._anim_timer.stop()
            self._anim_active = False
        elif event.button() == Qt.MiddleButton:
            self._anim_timer.stop()
            self._anim_active = False
            if event.modifiers() & Qt.ShiftModifier:
                self._drag_mode = "orbit"  # Exact Fusion 360: Shift + Middle = Orbit
            else:
                self._drag_mode = "pan"    # Exact Fusion 360: Middle = Pan
        elif event.button() == Qt.RightButton:
            self._anim_timer.stop()
            self._anim_active = False
            self._drag_mode = "pan"        # Trackpad-friendly pan fallback

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        dx = pos.x() - self._last_pos.x()
        dy = pos.y() - self._last_pos.y()
        self._last_pos = pos

        if self._drag_mode in ("orbit", "cube_orbit"):
            self._drag_distance += math.hypot(dx, dy)
            sens = 0.45
            self._yaw = (self._yaw - dx * sens + 180.0) % 360.0 - 180.0
            self._pitch = max(-90.0, min(90.0, self._pitch + dy * sens))
            self._has_user_view = True
            self.update()
            return

        if self._drag_mode == "pan":
            self._drag_distance += math.hypot(dx, dy)
            right, up, _ = _camera_basis(self._yaw, self._pitch)
            self._target = self._target - right * (dx / self._scale) + up * (dy / self._scale)
            self._has_user_view = True
            self.update()
            return

        # Hover tracking for ViewCube & Home button.
        home_hover = self._home_btn_rect().contains(pos)
        hit = None if home_hover else self._hit_test_cube(pos)
        if hit != self._hovered_zone or home_hover != self._hover_home_btn:
            self._hovered_zone = hit
            self._hover_home_btn = home_hover
            if home_hover:
                self.setToolTip("Home / 恢复等轴测并全图适配 (F)")
                self.setCursor(Qt.PointingHandCursor)
            elif hit is not None:
                self.setToolTip(f"点击切换至 {hit[0]} 视图，按住拖动可旋转")
                self.setCursor(Qt.PointingHandCursor)
            else:
                self.setToolTip("")
                self.setCursor(Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        was_mode = self._drag_mode
        drag_dist = self._drag_distance
        self._drag_mode = None

        if event.button() == Qt.LeftButton and drag_dist < 5.0:
            if was_mode == "cube_orbit":
                hit = self._hit_test_cube(pos)
                if hit is not None:
                    yaw, pitch = _direction_to_yaw_pitch(hit[1])
                    self._set_orientation(yaw, pitch, fit=True, animate=True)
                    return
            elif was_mode == "orbit":
                picked = self._pick_branch(pos)
                self.branch_clicked.emit(picked)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        # Classic Fusion 360 shortcut: double-click middle button fits all geometry!
        if event.button() == Qt.MiddleButton:
            self.fit_all(animate=True)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            return
        self._anim_timer.stop()
        self._anim_active = False

        zoom_factor = 1.15 ** (delta / 120.0)
        old_scale = self._scale
        new_scale = max(1e-6, min(old_scale * zoom_factor, 1e7))

        # Cursor-anchored zoom: keep 3D point under cursor pinned in place.
        pos = event.position()
        mx = pos.x()
        my = pos.y()
        cx = self.width() * 0.5
        cy = self.height() * 0.5
        du = mx - cx
        dv = -(my - cy)

        right, up, _ = _camera_basis(self._yaw, self._pitch)
        shift_u = du / old_scale - du / new_scale
        shift_v = dv / old_scale - dv / new_scale
        self._target = self._target + right * shift_u + up * shift_v
        self._scale = new_scale
        self._has_user_view = True
        self.update()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key_F:
            self.fit_all(animate=True)
        elif key == Qt.Key_H:
            self.go_home(animate=True)
        elif key == Qt.Key_1:
            self.set_view("front")
        elif key == Qt.Key_2:
            self.set_view("back")
        elif key == Qt.Key_3:
            self.set_view("right")
        elif key == Qt.Key_4:
            self.set_view("left")
        elif key == Qt.Key_5:
            self.set_display_options(perspective=not self._perspective)
        elif key == Qt.Key_7:
            self.set_view("top")
        elif key == Qt.Key_8:
            self.set_view("bottom")
        elif key == Qt.Key_0:
            self.set_view("iso")
        else:
            super().keyPressEvent(event)

    def _pick_branch(self, pos: QPointF, threshold_px: float = 8.0) -> int:
        px, py = pos.x(), pos.y()
        best_idx = -1
        best_dist = threshold_px
        for idx, poly in self._picked_polylines:
            if poly.shape[0] < 2:
                continue
            ax = poly[:-1, 0]
            ay = poly[:-1, 1]
            bx = poly[1:, 0]
            by = poly[1:, 1]
            vx = bx - ax
            vy = by - ay
            len_sq = vx * vx + vy * vy
            len_sq_safe = np.where(len_sq > 1e-12, len_sq, 1.0)
            t = ((px - ax) * vx + (py - ay) * vy) / len_sq_safe
            t = np.clip(t, 0.0, 1.0)
            cx = ax + t * vx
            cy = ay + t * vy
            dists = np.hypot(px - cx, py - cy)
            min_d = float(dists.min())
            if min_d < best_dist:
                best_dist = min_d
                best_idx = idx
        return best_idx
