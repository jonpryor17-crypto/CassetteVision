import shutil
from pathlib import Path
import open3d as o3d

CAD_EXTENSIONS = {".stp", ".step", ".igs", ".iges"}
MESH_EXTENSIONS = {".obj", ".ply", ".off", ".gltf", ".glb"}
SUPPORTED_EXTENSIONS = {".stl"} | CAD_EXTENSIONS | MESH_EXTENSIONS


def convert_to_stl(input_path: Path, output_stl_path: Path) -> None:
    """Converts any supported 3D file into a binary .stl file."""
    ext = input_path.suffix.lower()

    if ext == ".stl":
        shutil.copyfile(input_path, output_stl_path)

    elif ext in MESH_EXTENSIONS:
        mesh = o3d.io.read_triangle_mesh(str(input_path))
        if mesh.is_empty() or not mesh.has_triangles():
            raise ValueError(f"'{input_path.name}' contains no valid triangle mesh.")
        mesh.compute_vertex_normals()
        o3d.io.write_triangle_mesh(str(output_stl_path), mesh, write_ascii=False)

    elif ext in CAD_EXTENSIONS:
        import cadquery as cq

        model = (
            cq.importers.importIges(str(input_path))
            if ext in {".igs", ".iges"}
            else cq.importers.importStep(str(input_path))
        )
        # 0.05 mm linear tolerance is 10x finer than TOLERANCE_MM (0.50 mm)
        cq.exporters.export(
            model,
            str(output_stl_path),
            exportType="STL",
            tolerance=0.05,
            angularTolerance=0.1,
        )
    else:
        raise ValueError(f"Unsupported file format: '{ext}'")

    check_mesh = o3d.io.read_triangle_mesh(str(output_stl_path))
    if check_mesh.is_empty() or not check_mesh.has_triangles():
        raise ValueError("Converted STL contains no valid triangles.")