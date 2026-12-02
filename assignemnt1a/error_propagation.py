import csv
import math
from pathlib import Path

import numpy as np

from geometry import Point, Polygon
from projection import project_csv_to_rdnap, read_csv

CSV_PATH = Path(__file__).parent / "RTK_measurements" / "emma.csv"

VCV_PATH = Path(__file__).parent / "RTK_measurements" / "emma_vcv.csv"


def read_vcv(vcv_path):
    # covariance matrices of the measured points, from the QC 2 section of emma.pdf.
    # They are in ECEF (X, Y, Z), in m2: id -> (xx, xy, xz, yy, yz, zz)
    with open(vcv_path) as f:
        reader = csv.reader(f, delimiter=";")
        next(reader)
        return {row[0]: tuple(float(v) for v in row[1:7]) for row in reader if row}


def ecef_to_enu_covariance(vcv, lat, lon):
    # rotate the ECEF covariance to local east, north, up: C_enu = R C R^T
    # (checked: sqrt(var_e + var_n) and sqrt(var_u) give the "Hz prec (DRMS)"
    # and "VH prec" values in emma.pdf)
    xx, xy, xz, yy, yz, zz = vcv
    c = np.array([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]])
    phi, lam = math.radians(lat), math.radians(lon)
    r = np.array([
        [-math.sin(lam), math.cos(lam), 0],
        [-math.sin(phi) * math.cos(lam), -math.sin(phi) * math.sin(lam), math.cos(phi)],
        [math.cos(phi) * math.cos(lam), math.cos(phi) * math.sin(lam), math.sin(phi)],
    ])
    return r @ c @ r.T


def point_covariances(csv_path, vcv_path=VCV_PATH):
    # covariance (x, y, z) per point in RD. RD x/y are taken as east/north, the
    # rotation between them here (meridian convergence) is under 1 degree.
    vcv = read_vcv(vcv_path)
    names, coords = read_csv(csv_path)
    return [ecef_to_enu_covariance(vcv[name], lat, lon)
            for name, (lat, lon, _) in zip(names, coords)]


def area_error(points, covs):
    # A = 1/2 sum(x_i y_i+1 - x_i+1 y_i)  (same area as the triangulation)
    # dA/dx_i = (y_i+1 - y_i-1) / 2,  dA/dy_i = (x_i-1 - x_i+1) / 2
    # var(A) = sum J_i C_i J_i^T, the points are assumed independent
    n = len(points)
    var = 0.0
    for i in range(n):
        prev, nxt = points[i - 1], points[(i + 1) % n]
        j = np.array([(nxt.y - prev.y) / 2, (prev.x - nxt.x) / 2])
        var += j @ covs[i][:2, :2] @ j
    return math.sqrt(var)


def perimeter_error(points, covs):
    # P = sum |p_i+1 - p_i|, dP/dp_i = (unit vector of edge i-1) - (unit vector of edge i)
    n = len(points)
    var = 0.0
    for i in range(n):
        prev, p, nxt = points[i - 1], points[i], points[(i + 1) % n]
        u_in = np.array([p.x - prev.x, p.y - prev.y]) / prev.distance(p)
        u_out = np.array([nxt.x - p.x, nxt.y - p.y]) / p.distance(nxt)
        j = u_in - u_out
        var += j @ covs[i][:2, :2] @ j
    return math.sqrt(var)


def height_error(covs):
    # H = sum(z_i) / n  ->  var(H) = sum(var z_i) / n^2
    n = len(covs)
    return math.sqrt(sum(c[2, 2] for c in covs)) / n


def monte_carlo(points, covs, polygon_area, polygon_perimeter, runs=2000, seed=1):
    # check: add random errors to the points and look at the spread of the results
    # (area and perimeter functions are passed in to avoid a circular import with part5)
    rng = np.random.default_rng(seed)
    areas, perimeters, heights = [], [], []
    for _ in range(runs):
        noisy = []
        for p, c in zip(points, covs):
            dx, dy, dz = rng.multivariate_normal(np.zeros(3), c)
            noisy.append(Point(p.x + dx, p.y + dy, p.z + dz, p.name))
        polygon = Polygon(noisy)
        try:
            areas.append(polygon_area(polygon))
        except ValueError:
            continue  # the noise made the polygon cross itself
        perimeters.append(polygon_perimeter(polygon))
        heights.append(sum(p.z for p in noisy) / len(noisy))
    return np.std(areas), np.std(perimeters), np.std(heights), len(areas)


if __name__ == "__main__":
    from part5_christo import polygon_area, polygon_perimeter

    points = project_csv_to_rdnap(CSV_PATH)
    covs = point_covariances(CSV_PATH)
    polygon = Polygon(points)

    print("point   sx     sy     sz  (m)")
    for p, c in zip(points, covs):
        sx, sy, sz = np.sqrt(np.diag(c))
        print(f"{p.name:>5} {sx:.3f}  {sy:.3f}  {sz:.3f}")

    area = polygon_area(polygon)
    perimeter = polygon_perimeter(polygon)
    height = sum(p.z for p in points) / len(points)

    print(f"\narea:           {area:.3f} ± {area_error(points, covs):.3f} m2")
    print(f"perimeter:      {perimeter:.3f} ± {perimeter_error(points, covs):.3f} m")
    print(f"average height: {height:.3f} ± {height_error(covs):.3f} m NAP")

    s_area, s_perimeter, s_height, runs = monte_carlo(points, covs, polygon_area, polygon_perimeter)
    print(f"\nmonte carlo check ({runs} runs): area {s_area:.3f} m2, "
          f"perimeter {s_perimeter:.3f} m, height {s_height:.3f} m")
