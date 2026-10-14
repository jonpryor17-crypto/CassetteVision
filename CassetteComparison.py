import argparse
from pathlib import Path

import numpy as np
import open3d as o3d
import pyvista as pv

TOLERANCE_MM = 0.50
MAX_FAIL_PERCENT = 5.0
BASE_Z_THRESHOLD = 60.0
CRITICAL_Z_THRESHOLD = 65.0
VOXEL_SIZE = 10.0
NUM_SAMPLE_POINTS = 60000

def load_and_sample_mesh(filepath, num_points=NUM_SAMPLE_POINTS):
    mesh = o3d.io.read_triangle_mesh(filepath)
    if mesh.is_empty() or not mesh.has_triangles():
        raise ValueError(f"Could not load a triangle mesh from '{filepath}'.")
    mesh.compute_vertex_normals()
    pcd = mesh.sample_points_uniformly(number_of_points=num_points)
    pcd.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=20.0, max_nn=30))
    return mesh, pcd

def align_scan_to_master(scan_pcd, master_pcd, base_cutoff=BASE_Z_THRESHOLD):
    master_points = np.asarray(master_pcd.points)
    master_base = master_pcd.select_by_index(np.where(master_points[:, 2] <= base_cutoff)[0])
    if len(master_base.points) < 3:
        raise ValueError("The master STL has too few sampled points on its bottom rails.")

    # Global registration needs the whole master shape; comparing the entire scan
    # against only the master base prevents reliable feature matching.
    master_down = master_pcd.voxel_down_sample(VOXEL_SIZE)
    scan_down = scan_pcd.voxel_down_sample(VOXEL_SIZE)

    master_down.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=VOXEL_SIZE * 2, max_nn=30))
    scan_down.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=VOXEL_SIZE * 2, max_nn=30))

    feature_radius = VOXEL_SIZE * 5
    master_fpfh = o3d.pipelines.registration.compute_fpfh_feature(
        master_down,
        o3d.geometry.KDTreeSearchParamHybrid(radius=feature_radius, max_nn=100),
    )
    scan_fpfh = o3d.pipelines.registration.compute_fpfh_feature(
        scan_down,
        o3d.geometry.KDTreeSearchParamHybrid(radius=feature_radius, max_nn=100),
    )

    ransac_result = o3d.pipelines.registration.registration_ransac_based_on_feature_matching(
        scan_down, master_down, scan_fpfh, master_fpfh, mutual_filter=True,
        max_correspondence_distance=VOXEL_SIZE * 1.5,
        estimation_method=o3d.pipelines.registration.TransformationEstimationPointToPoint(False),
        ransac_n=3,
        checkers=[
            o3d.pipelines.registration.CorrespondenceCheckerBasedOnEdgeLength(0.9),
            o3d.pipelines.registration.CorrespondenceCheckerBasedOnDistance(VOXEL_SIZE * 1.5)
        ],
        criteria=o3d.pipelines.registration.RANSACConvergenceCriteria(100000, 0.999)
    )

    # Refine registration with only the bottom-rail points; upper locators must not
    # pull the alignment toward their own deviations.
    coarse_scan = o3d.geometry.PointCloud(scan_pcd)
    coarse_scan.transform(ransac_result.transformation)
    coarse_points = np.asarray(coarse_scan.points)
    coarse_base = coarse_scan.select_by_index(
        np.where(coarse_points[:, 2] <= base_cutoff + 15.0)[0]
    )
    if len(coarse_base.points) < 3:
        raise ValueError("Could not identify enough scan points on the bottom rails after global alignment.")
    coarse_base.estimate_normals(
        o3d.geometry.KDTreeSearchParamHybrid(radius=VOXEL_SIZE * 2, max_nn=30)
    )

    icp_result = o3d.pipelines.registration.registration_icp(
        coarse_base, master_base, max_correspondence_distance=10.0,
        estimation_method=o3d.pipelines.registration.TransformationEstimationPointToPlane()
    )
    aligned_scan = o3d.geometry.PointCloud(scan_pcd)
    aligned_scan.transform(icp_result.transformation @ ransac_result.transformation)
    return aligned_scan, icp_result.transformation @ ransac_result.transformation

def isolate_critical_points(pcd, base_cutoff=CRITICAL_Z_THRESHOLD):
    points = np.asarray(pcd.points)
    critical = pcd.select_by_index(np.where(points[:, 2] > base_cutoff)[0])
    if len(critical.points) == 0:
        raise ValueError("No critical-region points remain above the configured Z threshold.")
    return critical

def mesh_to_pyvista(mesh):
    vertices = np.asarray(mesh.vertices)
    triangles = np.asarray(mesh.triangles)
    faces = np.column_stack(
        (np.full(len(triangles), 3, dtype=np.int64), triangles)
    ).ravel()
    return pv.PolyData(vertices, faces)

def evaluate_tolerance(scan_critical, master_critical, master_mesh, scan_mesh):
    scan_points = np.asarray(scan_critical.points)
    master_points = np.asarray(master_critical.points)
    if len(scan_points) == 0 or len(master_points) == 0:
        raise ValueError("Cannot evaluate tolerance with an empty critical region.")

    def mesh_distances(mesh, points):
        scene = o3d.t.geometry.RaycastingScene()
        scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(mesh))
        return scene.compute_distance(
            o3d.core.Tensor(points, dtype=o3d.core.Dtype.Float32)
        ).numpy()

    # Measure both directions against actual triangles. This avoids sampling-gap
    # error and catches missing as well as displaced critical geometry.
    scan_distances = mesh_distances(master_mesh, scan_points)
    master_distances = mesh_distances(scan_mesh, master_points)
    all_distances = np.concatenate((scan_distances, master_distances))
    failing_points = np.sum(all_distances > TOLERANCE_MM)
    fail_percentage = (failing_points / len(all_distances)) * 100.0

    return {
        "distances": scan_distances,
        "max_deviation": float(np.max(all_distances)),
        "mean_deviation": float(np.mean(all_distances)),
        "fail_percentage": fail_percentage,
        "failing_points": int(failing_points),
        "total_points": len(all_distances),
        "status": "PASS" if fail_percentage <= MAX_FAIL_PERCENT else "FAIL"
    }

def render_ui(master_mesh, scan_critical_pcd, distances, results):
    pv.set_plot_theme("document")
    plotter = pv.Plotter(window_size=[1400, 850], title="Cassette Vision QA")
    plotter.add_mesh(mesh_to_pyvista(master_mesh), color="#D0D0D0", opacity=0.35, label="Master (CAD)")

    cloud_pv = pv.PolyData(np.asarray(scan_critical_pcd.points))
    cloud_pv["Deviation (mm)"] = distances

    plotter.add_mesh(cloud_pv, scalars="Deviation (mm)", cmap="RdYlGn_r", clim=[0.0, TOLERANCE_MM * 1.5], point_size=7.0, render_points_as_spheres=True)

    status_color = "#008800" if results["status"] == "PASS" else "#CC0000"
    hud_text = (f"STATUS: {results['status']}\n"
                f"Max Dev: {results['max_deviation']:.3f} mm\n"
                f"Out-of-Spec: {results['fail_percentage']:.2f}%\n"
                f"Limit: {TOLERANCE_MM} mm")

    plotter.add_text(hud_text, position="upper_left", font_size=12, color=status_color)
    plotter.show()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare a cassette scan STL with the master STL.")
    parser.add_argument(
        "scan",
        nargs="?",
        default="test_cassette_pass.stl",
        help="STL scan to evaluate (default: test_cassette_pass.stl)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        help="Optional Open3D random seed for reproducible development/test runs.",
    )
    args = parser.parse_args()

    if args.seed is not None:
        o3d.utility.random.seed(args.seed)

    master_path = Path("master_cassette.stl")
    if not master_path.is_file():
        raise FileNotFoundError(f"Master STL not found: {master_path.resolve()}")
    if not Path(args.scan).is_file():
        raise FileNotFoundError(f"Scan STL not found: {Path(args.scan).resolve()}")

    master_mesh, master_pcd = load_and_sample_mesh(str(master_path))
    scan_mesh, scan_pcd = load_and_sample_mesh(args.scan)

    aligned_scan, transform = align_scan_to_master(scan_pcd, master_pcd)
    scan_mesh.transform(transform)
    master_critical = isolate_critical_points(master_pcd)
    scan_critical = isolate_critical_points(aligned_scan)

    results = evaluate_tolerance(scan_critical, master_critical, master_mesh, scan_mesh)
    render_ui(master_mesh, scan_critical, results["distances"], results)
