import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
console.log("NEW STLViewer.js FILE LOADED TESTING!!!");
export class STLViewer {
    constructor(container, options = {}) {
        console.log("NEW STLViewer CONSTRUCTOR RUNNING");
        this.container = container;
        this.currentMesh = null;

        // Scene
        this.scene = new THREE.Scene();
        this.scene.background = options.backgroundColor !== undefined
          ? new THREE.Color(options.backgroundColor)
          : null;

        // Camera
        const width = container.clientWidth || 300;
        const height = container.clientHeight || 300;

        this.camera = new THREE.PerspectiveCamera(
            45, width / height, 0.1, 10000
        );

        // Setting Z as vertical axis to match the python code
        this.camera.up.set(0, 0, 1);
        this.camera.position.set(155, -170, 120);

        // Renderer
        this.renderer = new THREE.WebGLRenderer({
            antialias: true,
            alpha: true
        });

        this.renderer.setPixelRatio(
            Math.min(window.devicePixelRatio, 2)
        );

        this.renderer.setSize(width, height);
        this.renderer.setClearColor(0x000000, 0);

        this.renderer.domElement.style.width = '100%';
        this.renderer.domElement.style.height = '100%';
        this.renderer.domElement.style.display = 'block';
        this.renderer.domElement.style.touchAction = 'none';

        this.container.appendChild(this.renderer.domElement);

        // Camera controls
        this.controls = new OrbitControls(
            this.camera,
            this.renderer.domElement
        );

        this.controls.enableDamping = true;
        this.controls.dampingFactor = 0.09;

        // Groups
        this.modelGroup = new THREE.Group();
        this.inspectionGroup = new THREE.Group();

        this.scene.add(this.modelGroup);
        this.scene.add(this.inspectionGroup);

        // Lighting
        this._setupLights();

        // Grid
        this.gridHelper = this.addXYGrid(
            2000,
            100,
            0x334c65,
            0x24364a
        );

        // Resize handling
        this.resizeObserver = new ResizeObserver(() => {
            this.resize();
        });

        this.resizeObserver.observe(this.container);

        // Animation loop
        this._animate = this._animate.bind(this);
        this.animationFrameId = requestAnimationFrame(this._animate);
    }

    _setupLights() {
        this.scene.add(
            new THREE.AmbientLight(0xffffff, 1.5)
        );

        const directionalLight = new THREE.DirectionalLight(
            0xffffff, 2
        );

        directionalLight.position.set(50, 100, 80);
        this.scene.add(directionalLight);
    }

    addXYGrid(
        size = 2000,
        divisions = 100,
        colorCenter = 0x334c65,
        colorGrid = 0x24364a
    ) {
    const grid = new THREE.GridHelper(
        size,
        divisions,
        colorCenter,
        colorGrid
    );

    // Rotate the default XZ grid onto the XY plane.
    grid.rotation.x = Math.PI / 2;

    // Place the grid slightly below the cassette's base.
    grid.position.z = -7;

    this.scene.add(grid);

    return grid;
}

    /**
     * Loads an STL file directly from a browser upload.
     * Original geometry coordinates are preserved.
     */
    async loadFile(file, meshOptions = {}) {
        if (!file) throw new Error('No STL file provided.');

        const data = await file.arrayBuffer();
        const geometry = new STLLoader().parse(data);

        geometry.computeVertexNormals();

        const material = new THREE.MeshStandardMaterial({
            color: meshOptions.color ?? 0x4d8db0,
            metalness: meshOptions.metalness ?? 0.3,
            roughness: meshOptions.roughness ?? 0.6,
            transparent: meshOptions.transparent ?? true,
            opacity: meshOptions.opacity ?? 0.6
        });

        const mesh = new THREE.Mesh(geometry, material);

        this.clearModel();

        this.currentMesh = mesh;
        this.modelGroup.add(mesh);

        this.fitCameraToObject(this.modelGroup);

        return mesh;
    }

    /**
     * Loads an STL file from a URL.
     */
    loadModel(url, meshOptions = {}) {
        const loader = new STLLoader();

        return new Promise((resolve, reject) => {
            loader.load(
                url,
                (geometry) => {
                    geometry.computeVertexNormals();

                    const material = new THREE.MeshStandardMaterial({
                        color: meshOptions.color ?? 0x00bcd4,
                        roughness: 0.4,
                        metalness: 0.2
                    });

                    const mesh = new THREE.Mesh(geometry, material);

                    this.clearModel();

                    this.currentMesh = mesh;
                    this.modelGroup.add(mesh);

                    this.fitCameraToObject(this.modelGroup);

                    resolve(mesh);
                },
                undefined,
                reject
            );
        });
    }

    /**
 * Applies the alignment matrix returned by the Python backend.
 */
applyAlignmentMatrix(matrixData) {
    if (!this.currentMesh || !matrixData) return;

    const values = Array.isArray(matrixData[0])
        ? matrixData.flat()
        : Array.from(matrixData);

    if (values.length !== 16 || !values.every(Number.isFinite)) {
        throw new Error('Invalid alignment matrix. Expected 16 finite numbers.');
    }

    const matrix = new THREE.Matrix4();
    matrix.set(...values);

    this.currentMesh.applyMatrix4(matrix);
    this.currentMesh.updateMatrixWorld(true);
}

    /**
 * Resets the scanned model's local transformation.
 */
resetModelTransform() {
    if (!this.currentMesh) return;

    this.currentMesh.position.set(0, 0, 0);
    this.currentMesh.rotation.set(0, 0, 0);
    this.currentMesh.scale.set(1, 1, 1);

    this.currentMesh.updateMatrix();
    this.currentMesh.updateMatrixWorld(true);
}

    /**
     * Displays inspection points from the Python API heatmap.
     */
    addInspectionPoints(points, options = {}) {
        this.clearInspectionPoints();

        const passColor = options.passColor ?? 0x46e1a8;
        const failColor = options.failColor ?? 0xff636a;
        const radius = options.radius ?? 3.5;

        const geometry = new THREE.SphereGeometry(radius, 12, 10);

        const passMaterial = new THREE.MeshStandardMaterial({
            color: passColor,
            emissive: passColor,
            emissiveIntensity: 0.25
        });

        const failMaterial = new THREE.MeshStandardMaterial({
            color: failColor,
            emissive: failColor,
            emissiveIntensity: 0.25
        });

        points.forEach(point => {
            const dot = new THREE.Mesh(
                geometry,
                point.pass ? passMaterial : failMaterial
            );

            dot.position.set(point.x, point.y, point.z);

            this.inspectionGroup.add(dot);
        });
    }

    /**
     * Removes inspection heatmap points.
     */
    clearInspectionPoints() {
        this._disposeGroup(this.inspectionGroup);
    }

    /**
     * Removes the current model and inspection points.
     */
    clearModel() {
        this._disposeGroup(this.modelGroup);
        this.clearInspectionPoints();

        this.currentMesh = null;
    }

    /**
 * Disposes of all objects inside a group.
 * Handles shared geometries and materials without disposing them repeatedly.
 */
_disposeGroup(group) {
    const geometries = new Set();
    const materials = new Set();

    group.traverse(object => {
        if (object.geometry) {
            geometries.add(object.geometry);
        }

        if (object.material) {
            const objectMaterials = Array.isArray(object.material)
                ? object.material
                : [object.material];

            objectMaterials.forEach(material => {
                materials.add(material);
            });
        }
    });

    // Remove all children from the group
    while (group.children.length > 0) {
        group.remove(group.children[0]);
    }

    // Dispose each unique resource exactly once
    geometries.forEach(geometry => geometry.dispose());
    materials.forEach(material => material.dispose());
}

    /**
     * Automatically positions the camera around an object.
     */
    fitCameraToObject(object = this.modelGroup) {
        const box = new THREE.Box3().setFromObject(object);

        if (box.isEmpty()) return;

        const size = box.getSize(new THREE.Vector3());
        const center = box.getCenter(new THREE.Vector3());

        // Center ground grid under cassette
        if (this.gridHelper) {
            this.gridHelper.position.set(center.x, center.y, -7);
        }

        const maxDim = Math.max(size.x, size.y, size.z);

        const verticalFov = THREE.MathUtils.degToRad(
            this.camera.fov
        );

        const horizontalFov = 2 * Math.atan(
            Math.tan(verticalFov / 2) * this.camera.aspect
        );

        const limitingFov = Math.min(verticalFov, horizontalFov);

        const distance = (
            maxDim / (2 * Math.tan(limitingFov / 2))
        ) * 1.5;

        const direction = new THREE.Vector3(1, -1.2, 0.8).normalize();

        this.camera.position.copy(
            center.clone().add(direction.multiplyScalar(distance))
        );

        this.camera.near = Math.max(0.01, distance / 1000);
        this.camera.far = Math.max(10000, distance * 10);

        this.camera.updateProjectionMatrix();

        this.controls.target.copy(center);
        this.controls.update();
    }

    /**
     * Resets the camera to frame the current model and heatmap.
     */
    resetView() {
        this.fitCameraToObject(this.modelGroup);
    }

    /**
     * Dynamically resizes the renderer.
     */
    resize() {
        const width = this.container.clientWidth;
        const height = this.container.clientHeight;

        if (!width || !height) return;

        this.camera.aspect = width / height;
        this.camera.updateProjectionMatrix();

        this.renderer.setSize(width, height);
    }

    _animate() {
        this.animationFrameId = requestAnimationFrame(this._animate);

        this.controls.update();

        this.renderer.render(this.scene, this.camera);
    }

    /**
     * Cleans up the viewer.
     */
    destroy() {
        cancelAnimationFrame(this.animationFrameId);

        this.resizeObserver.disconnect();
        this.controls.dispose();

        this.clearModel();

        this.scene.traverse(object => {
            if (object.isGridHelper) {
                object.geometry.dispose();
                object.material.dispose();
            }
        });

        this.renderer.dispose();

        if (this.container.contains(this.renderer.domElement)) {
            this.container.removeChild(this.renderer.domElement);
        }
    }
}