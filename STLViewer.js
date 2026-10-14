import * as THREE from 'https://esm.sh/three';
import { OrbitControls } from 'https://esm.sh/three/examples/jsm/controls/OrbitControls.js';
import { STLLoader } from 'https://esm.sh/three/examples/jsm/loaders/STLLoader.js';

export class STLViewer {
  /**
   * @param {HTMLElement} container - The DOM element where the 3D canvas will live.
   * @param {Object} options - Optional configuration settings.
   */
  constructor(container, options = {}) {
    this.container = container;
    this.currentMesh = null;

    // 1. Scene setup
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(options.backgroundColor || 0x1e1e1e);

    // 2. Camera setup
    const width = this.container.clientWidth || 300;
    const height = this.container.clientHeight || 300;
    this.camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 2000);
    this.camera.position.set(0, 50, 150);

    // 3. Renderer setup
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setSize(width, height);
    this.renderer.setPixelRatio(window.devicePixelRatio);
    this.container.appendChild(this.renderer.domElement);

    // 4. Controls (Rotate, Zoom, Pan)
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = false; // Damping controls if the 3D model follows the mouse exactly or not
    this.controls.dampingFactor = 0.05;

    // 5. Lighting
    this._setupLights();

    // 6. Handle container resize automatically
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(this.container);

    // 7. Start the animation loop
    this._animate = this._animate.bind(this);
    this.animationFrameId = requestAnimationFrame(this._animate);
  }

  _setupLights() {
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.6);
    this.scene.add(ambientLight);

    const dirLight1 = new THREE.DirectionalLight(0xffffff, 0.8);
    dirLight1.position.set(100, 100, 100);
    this.scene.add(dirLight1);

    const dirLight2 = new THREE.DirectionalLight(0xffffff, 0.4);
    dirLight2.position.set(-100, -50, -100);
    this.scene.add(dirLight2);
  }

  addXZGrid(size = 100, divisions = 50, colorCenter = 0x888888, colorGrid = 0x444444) {
    const grid = new THREE.GridHelper(size, divisions, colorCenter, colorGrid);
    
    this.scene.add(grid);
    return grid;
  }

  /**
   * Loads and displays an STL file from a URL/API endpoint.
   * @param {string} url - Endpoint or path to the STL file.
   * @param {Object} meshOptions - Optional color or material settings.
   */
  loadModel(url, meshOptions = {}) {
    const loader = new STLLoader();

    return new Promise((resolve, reject) => {
      loader.load(
        url,
        (geometry) => {
          // Remove previous model if one exists
          if (this.currentMesh) {
            this.scene.remove(this.currentMesh);
            this.currentMesh.geometry.dispose();
            this.currentMesh.material.dispose();
          }

          // Center and compute normals for proper lighting
          geometry.center();
          geometry.computeVertexNormals();

          const material = new THREE.MeshStandardMaterial({
            color: meshOptions.color || 0x00bcd4,
            roughness: 0.4,
            metalness: 0.2,
          });

          this.currentMesh = new THREE.Mesh(geometry, material);
          this.scene.add(this.currentMesh);

          // Auto-adjust camera so the model fits the viewport nicely
          this._fitCameraToMesh(this.currentMesh);

          resolve(this.currentMesh);
        },
        (xhr) => {
          // Optional: You can expose loading progress here
          // console.log((xhr.loaded / xhr.total) * 100 + '% loaded');
        },
        (error) => {
          console.error('Error loading STL:', error);
          reject(error);
        }
      );
    });
  }

  /**
   * Automatically frames the camera around the loaded model regardless of its size.
   */
  _fitCameraToMesh(mesh) {
    const box = new THREE.Box3().setFromObject(mesh);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());

    const maxDim = Math.max(size.x, size.y, size.z);
    const fov = this.camera.fov * (Math.PI / 180);
    let cameraZ = Math.abs(maxDim / 2 / Math.tan(fov / 2)) * 1.5;

    this.camera.position.set(center.x, center.y + maxDim * 0.2, center.z + cameraZ);
    this.camera.lookAt(center);

    this.controls.target.copy(center);
    this.controls.update();
  }

  /**
   * Dynamically resizes the canvas to match its container.
   */
  resize() {
    const width = this.container.clientWidth;
    const height = this.container.clientHeight;
    if (width === 0 || height === 0) return;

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
   * Cleanup method to prevent memory leaks if the UI removes or unmounts the window.
   */
  destroy() {
    cancelAnimationFrame(this.animationFrameId);
    this.resizeObserver.disconnect();
    this.controls.dispose();
    this.renderer.dispose();
    if (this.container.contains(this.renderer.domElement)) {
      this.container.removeChild(this.renderer.domElement);
    }
  }
}
