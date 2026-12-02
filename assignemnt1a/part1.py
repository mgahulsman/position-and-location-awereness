#%%
import math
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from filter import extract_lists, nmea_to_degrees
import matplotlib.pyplot as plt

from part5_visualization import plot_latlon_points, plot_rectangle
from projection import proj_transform

NMEA_PATH = Path(__file__).parent / "RTK_measurements" / "part 1 bouwpub close.nmea"


def latlon_to_rd(latlon):
    # WGS84 (EPSG:4326) -> RD New (EPSG:28992), so the fit is done in metres
    rd = proj_transform([(lat, lon, 0.0) for lat, lon in latlon], source="EPSG:4326", target="EPSG:28992")
    return np.array([(x, y) for x, y, _ in rd])


def distance_to_rectangle(points, cx, cy, width, height, angle):
    # signed distance of every point to the rectangle outline:
    # > 0 outside the rectangle, < 0 inside
    c, s = math.cos(angle), math.sin(angle)
    dx, dy = points[:, 0] - cx, points[:, 1] - cy
    u = dx * c + dy * s     # along the width
    v = -dx * s + dy * c    # along the height
    du = np.abs(u) - width / 2
    dv = np.abs(v) - height / 2
    outside = np.hypot(np.maximum(du, 0), np.maximum(dv, 0))
    inside = np.minimum(np.maximum(du, dv), 0)
    return outside + inside


def fit_rectangle(points):
    # Finds the rectangle (centre, width, height, rotation) whose outline has the
    # smallest RMSE to the points. The distance of a point is its distance to the
    # closest side of the rectangle. The fit is started from the bounding box at
    # several angles, so it doesn't get stuck in a local minimum.
    points = np.asarray(points, dtype=float)

    def residuals(params):
        return distance_to_rectangle(points, *params)

    best = None
    for angle in np.radians(np.arange(0, 90, 5)):
        c, s = math.cos(angle), math.sin(angle)
        u = points[:, 0] * c + points[:, 1] * s
        v = -points[:, 0] * s + points[:, 1] * c
        um, vm = (u.min() + u.max()) / 2, (v.min() + v.max()) / 2
        start = [um * c - vm * s, um * s + vm * c, np.ptp(u), np.ptp(v), angle]
        result = least_squares(residuals, start)
        if best is None or result.cost < best.cost:
            best = result

    cx, cy, width, height, angle = (float(v) for v in best.x)
    width, height = abs(width), abs(height)
    if width < height:  # width is always the long side
        width, height, angle = height, width, angle + math.pi / 2
    angle = angle % math.pi

    rmse = math.sqrt(np.mean(residuals((cx, cy, width, height, angle)) ** 2))
    return {
        "center": (cx, cy),
        "width": width,
        "height": height,
        "angle": math.degrees(angle),  # angle of the long side, counter clockwise from the x axis (east)
        "rmse": rmse,
        "corners": rectangle_corners(cx, cy, width, height, angle),
    }


def rectangle_corners(cx, cy, width, height, angle):
    # the four corners of a rectangle, angle in radians
    c, s = math.cos(angle), math.sin(angle)
    return [(cx + a * width / 2 * c - b * height / 2 * s, cy + a * width / 2 * s + b * height / 2 * c)
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def rectangle_area_perimeter(rect):
    width, height = rect["width"], rect["height"]
    return width * height, 2 * (width + height)


def shrink_rectangle(rect, offset=2.0):
    # moves every side of the rectangle `offset` metres inwards, the centre and
    # rotation stay the same, so the width and height both get 2 * offset smaller
    width = rect["width"] - 2 * offset
    height = rect["height"] - 2 * offset
    if width <= 0 or height <= 0:
        raise ValueError(f"rectangle is too small to shrink by {offset} m")
    cx, cy = rect["center"]
    return {
        **rect,
        "width": width,
        "height": height,
        "corners": rectangle_corners(cx, cy, width, height, math.radians(rect["angle"])),
    }


if __name__ == "__main__":
    _, fixes, _ = extract_lists(NMEA_PATH)
    latlon = [(nmea_to_degrees(f.lat), nmea_to_degrees(f.lon)) for f in fixes]

    # the points were measured around the building, so the building is the
    # fitted rectangle with 2 m taken off every side
    rect = shrink_rectangle(fit_rectangle(latlon_to_rd(latlon)), offset=2.0)
    print(f"centre: x={rect['center'][0]:.3f} y={rect['center'][1]:.3f} (RD)")
    print(f"size: {rect['width']:.3f} x {rect['height']:.3f} m")
    print(f"rotation: {rect['angle']:.2f} degrees")
    area, perimeter = rectangle_area_perimeter(rect)
    print(f"area: {area:.3f} m2")
    print(f"perimeter: {perimeter:.3f} m")
    print(f"RMSE of the fit: {rect['rmse']:.3f} m")

    ax = plot_latlon_points(latlon, title=NMEA_PATH.stem, show=False)
    plot_rectangle(ax, rect["corners"],
                   label=f"building (fit - 2 m) {rect['width']:.1f} x {rect['height']:.1f} m")
    plt.show()
