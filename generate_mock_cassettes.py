import numpy as np
import open3d as o3d

def make_box(dx, dy, dz, tx, ty, tz):
    box = o3d.geometry.TriangleMesh.create_box(width=dx, height=dy, depth=dz)
    box.translate(np.array([tx, ty, tz], dtype=np.float64))
    return box

def build_cassette_geometry(clamp1_offset=(0.0, 0.0, 0.0), clamp2_offset=(0.0, 0.0, 0.0)):
    components = []
    components.append(make_box(1703.0, 50.0, 50.0, 0.0, 0.0, 0.0))
    components.append(make_box(1703.0, 50.0, 50.0, 0.0, 294.0, 0.0))
    components.append(make_box(50.0, 244.0, 40.0, 0.0, 50.0, 0.0))
    components.append(make_box(50.0, 244.0, 40.0, 500.0, 50.0, 0.0))
    components.append(make_box(50.0, 244.0, 40.0, 1100.0, 50.0, 0.0))
    components.append(make_box(50.0, 244.0, 40.0, 1653.0, 50.0, 0.0))
    
    c1_x, c1_y, c1_z = clamp1_offset
    components.append(make_box(120.0, 80.0, 20.0, 250.0 + c1_x, 30.0 + c1_y, 50.0 + c1_z))
    components.append(make_box(40.0, 40.0, 150.0, 290.0 + c1_x, 50.0 + c1_y, 70.0 + c1_z))
    
    c2_x, c2_y, c2_z = clamp2_offset
    components.append(make_box(140.0, 80.0, 20.0, 1300.0 + c2_x, 230.0 + c2_y, 50.0 + c2_z))
    components.append(make_box(40.0, 40.0, 248.0, 1350.0 + c2_x, 250.0 + c2_y, 70.0 + c2_z))

    full_mesh = o3d.geometry.TriangleMesh()
    for comp in components:
        full_mesh += comp
    full_mesh.compute_vertex_normals()
    return full_mesh

def simulate_scan(mesh, rot_z_deg=25.0, translation=(150.0, -80.0, 30.0), noise_sigma=0.03):
    scan = o3d.geometry.TriangleMesh(mesh)
    R = scan.get_rotation_matrix_from_xyz((np.radians(1.5), np.radians(-0.8), np.radians(rot_z_deg)))
    scan.rotate(R, center=(0, 0, 0))
    scan.translate(np.array(translation, dtype=np.float64))
    
    verts = np.asarray(scan.vertices)
    noise = np.random.normal(0.0, noise_sigma, verts.shape)
    scan.vertices = o3d.utility.Vector3dVector(verts + noise)
    scan.compute_vertex_normals()
    return scan

if __name__ == "__main__":
    o3d.io.write_triangle_mesh("master_cassette.stl", build_cassette_geometry(), write_ascii=False)
    
    pass_geo = build_cassette_geometry(clamp1_offset=(0.12, -0.08, 0.10), clamp2_offset=(-0.15, 0.05, -0.10))
    o3d.io.write_triangle_mesh("test_cassette_pass.stl", simulate_scan(pass_geo, 20.0, (120.0, -50.0, 20.0)), write_ascii=False)
    
    fail_geo = build_cassette_geometry(clamp1_offset=(0.05, 0.05, 0.0), clamp2_offset=(1.80, 0.0, 0.0))
    o3d.io.write_triangle_mesh("test_cassette_fail.stl", simulate_scan(fail_geo, -35.0, (-200.0, 100.0, -15.0)), write_ascii=False)