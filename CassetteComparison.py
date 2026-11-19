import os
import json
import re
from datetime import datetime, timezone
import tempfile
from pathlib import Path
import numpy as np
import open3d as o3d
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

import asyncio
from fastapi.responses import FileResponse, Response
from converter import convert_to_stl, SUPPORTED_EXTENSIONS

# --- CONFIGURATION PARAMETERS ---
TOLERANCE_MM = 0.50
MAX_FAIL_PERCENT = 5.0
BASE_Z_THRESHOLD = 60.0
CRITICAL_Z_THRESHOLD = 65.0
VOXEL_SIZE = 10.0
NUM_SAMPLE_POINTS = 60000

app = FastAPI(title="Cassette Vision API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
MASTERS_DIR = BASE_DIR / "masters"
MASTERS_DIR.mkdir(exist_ok=True)
CATALOG_PATH = MASTERS_DIR / "catalog.json"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # prototype safety limit


def read_catalog():
    if not CATALOG_PATH.exists():
        return []
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        raise HTTPException(status_code=500, detail="Master catalog is unreadable")


def write_catalog(items):
    temp = CATALOG_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(items, indent=2), encoding="utf-8")
    temp.replace(CATALOG_PATH)


def validate_id(master_id):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", master_id):
        raise HTTPException(status_code=400, detail="Invalid master ID")


async def save_upload_as_stl(file: UploadFile, target_stl_path: Path) -> None:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")

    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported format '{ext}'. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
        )

    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File must be nonempty and smaller than 50 MB")

    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as raw_tmp:
        raw_tmp.write(data)
        raw_path = Path(raw_tmp.name)

    try:
        await asyncio.to_thread(convert_to_stl, raw_path, target_stl_path)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to convert '{file.filename}': {exc}") from exc
    finally:
        raw_path.unlink(missing_ok=True)

@app.post("/api/convert")
async def convert_preview_api(file: UploadFile = File(...)):
    """Converts any supported 3D upload to STL bytes for browser preview."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".stl") as tmp:
        out_path = Path(tmp.name)
    try:
        await save_upload_as_stl(file, out_path)
        return Response(content=out_path.read_bytes(), media_type="model/stl")
    finally:
        out_path.unlink(missing_ok=True)

@app.get("/api/health")
def health():
    return {"status": "ok", "masters": len(read_catalog())}


@app.get("/api/masters")
def list_masters():
    return read_catalog()


@app.delete("/api/masters/{master_id}")
def delete_master(master_id: str):
    validate_id(master_id)
    items = read_catalog()
    if not any(item["id"] == master_id for item in items):
        raise HTTPException(status_code=404, detail="Master not found")
    (MASTERS_DIR / f"{master_id}.stl").unlink(missing_ok=True)
    write_catalog([item for item in items if item["id"] != master_id])
    return {"status": "success"}


@app.get("/")
def index():
    return FileResponse(BASE_DIR / "index.html")


@app.get("/STLViewer.js")
def viewer_script():
    return FileResponse(BASE_DIR / "STLViewer.js", media_type="text/javascript")


app.mount("/examples", StaticFiles(directory=str(BASE_DIR / "examples")), name="examples")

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
    
    master_down = master_pcd.voxel_down_sample(VOXEL_SIZE)
    scan_down = scan_pcd.voxel_down_sample(VOXEL_SIZE)
    master_down.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=VOXEL_SIZE * 2, max_nn=30))
    scan_down.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=VOXEL_SIZE * 2, max_nn=30))

    feature_radius = VOXEL_SIZE * 5
    master_fpfh = o3d.pipelines.registration.compute_fpfh_feature(master_down, o3d.geometry.KDTreeSearchParamHybrid(radius=feature_radius, max_nn=100))
    scan_fpfh = o3d.pipelines.registration.compute_fpfh_feature(scan_down, o3d.geometry.KDTreeSearchParamHybrid(radius=feature_radius, max_nn=100))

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

    coarse_scan = o3d.geometry.PointCloud(scan_pcd)
    coarse_scan.transform(ransac_result.transformation)
    coarse_points = np.asarray(coarse_scan.points)
    coarse_base = coarse_scan.select_by_index(np.where(coarse_points[:, 2] <= base_cutoff + 15.0)[0])
    coarse_base.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=VOXEL_SIZE * 2, max_nn=30))

    icp_result = o3d.pipelines.registration.registration_icp(
        coarse_base, master_base, max_correspondence_distance=10.0,
        estimation_method=o3d.pipelines.registration.TransformationEstimationPointToPlane()
    )
    
    transform_matrix = icp_result.transformation @ ransac_result.transformation
    aligned_scan = o3d.geometry.PointCloud(scan_pcd)
    aligned_scan.transform(transform_matrix)
    return aligned_scan, transform_matrix

def isolate_critical_points(pcd, base_cutoff=CRITICAL_Z_THRESHOLD):
    points = np.asarray(pcd.points)
    return pcd.select_by_index(np.where(points[:, 2] > base_cutoff)[0])

def mesh_distances(mesh, points):
    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(mesh))
    return scene.compute_distance(o3d.core.Tensor(points, dtype=o3d.core.Dtype.Float32)).numpy()

@app.post("/api/upload_master")
async def upload_master_api(master_id: str = Form(...), file: UploadFile = File(...),
                            name: str = Form(""), part: str = Form("")):
    """Save a reference STL and its metadata together."""
    validate_id(master_id)
    if any(i["id"] == master_id for i in read_catalog()):
        raise HTTPException(status_code=409, detail="Master ID already exists")
    path = MASTERS_DIR / f"{master_id}.stl"
    await save_upload_as_stl(file, path)
    try:
        mesh = o3d.io.read_triangle_mesh(str(path))
        if mesh.is_empty() or not mesh.has_triangles():
            raise HTTPException(status_code=422, detail="STL does not contain a valid triangle mesh")
        item = {"id": master_id, "name": name.strip()[:120] or file.filename,
                "part": part.strip()[:80] or "Unspecified",
                "created": datetime.now(timezone.utc).isoformat()}
        catalog = read_catalog()
        catalog.append(item)
        write_catalog(catalog)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return {"status": "success", "master_id": master_id, "master": item}

@app.post("/api/inspect")
async def inspect_api(master_id: str = Form(...), file: UploadFile = File(...)):
    """Receives a scan, looks up the requested master, and returns the tolerance heatmap."""
    validate_id(master_id)
    master_path = MASTERS_DIR / f"{master_id}.stl"
    if not master_path.is_file():
        raise HTTPException(status_code=404, detail="Selected master is not on the server. Upload it first.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".stl") as tmp:
        scan_path = tmp.name

    
        

    try:
        await save_upload_as_stl(file, Path(scan_path))
        master_mesh, master_pcd = load_and_sample_mesh(str(master_path))
        scan_mesh, scan_pcd = load_and_sample_mesh(scan_path)

        if len(np.asarray(master_pcd.points)[np.asarray(master_pcd.points)[:, 2] <= BASE_Z_THRESHOLD]) < 3:
            raise ValueError("Master has no base points below configured Z threshold")
        aligned_scan, transform = align_scan_to_master(scan_pcd, master_pcd)
        scan_mesh.transform(transform)

        master_critical = isolate_critical_points(master_pcd)
        scan_critical = isolate_critical_points(aligned_scan)

        #Check to make sure the point clouds aren't empty
        if len(master_critical.points) == 0 or len(scan_critical.points) == 0:
            raise ValueError("No critical inspection points found. Check the Z thresholds and STL orientation.")
        
        scan_points = np.asarray(scan_critical.points)
        master_points = np.asarray(master_critical.points)

        scan_distances = mesh_distances(master_mesh, scan_points)
        master_distances = mesh_distances(scan_mesh, master_points)
        all_distances = np.concatenate((scan_distances, master_distances))
        
        failing_points = int(np.sum(all_distances > TOLERANCE_MM))
        fail_percentage = (failing_points / len(all_distances)) * 100.0
        status = "PASS" if fail_percentage <= MAX_FAIL_PERCENT else "FAIL"

        visual_cloud = scan_critical.voxel_down_sample(5.0)
        visual_pts = np.asarray(visual_cloud.points)
        visual_dists = mesh_distances(master_mesh, visual_pts)

        heatmap = [{"x": float(pt[0]), "y": float(pt[1]), "z": float(pt[2]), "deviation": float(visual_dists[i]), "pass": float(visual_dists[i]) <= TOLERANCE_MM} for i, pt in enumerate(visual_pts)]

        return {
            "status": status,
            "max_deviation": float(np.max(all_distances)),
            "mean_deviation": float(np.mean(all_distances)),
            "fail_percentage": fail_percentage,
            "heatmap": heatmap,
            "alignment_matrix": transform.flatten().tolist() # Exporting the 4x4 matrix for Three.js
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        os.remove(scan_path)