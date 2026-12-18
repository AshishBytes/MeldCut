import React, { useEffect, useRef, useState } from "react";
import { continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

export const AirplaneFuelScene: React.FC = () => {
  const frame = useCurrentFrame();
  const { durationInFrames, width, height } = useVideoConfig();
  const mountRef = useRef<HTMLDivElement>(null);
  const [readyHandle] = useState(() => delayRender("Load Blender Airplane GLB"));
  const stateRef = useRef<{
    renderer: THREE.WebGLRenderer;
    scene: THREE.Scene;
    camera: THREE.PerspectiveCamera;
    planeGroup: THREE.Group;
    fuelTanks: THREE.Mesh[];
    cgRing: THREE.Mesh;
    liftArrows: THREE.ArrowHelper[];
    weightArrows: THREE.ArrowHelper[];
    grid: THREE.GridHelper;
  } | null>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "high-performance" });
    renderer.setSize(width, height);
    renderer.setPixelRatio(1);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x061326);
    scene.fog = new THREE.FogExp2(0x061326, 0.032);

    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(3.8, 2.2, 5.4);

    // High-altitude engineering grid
    const grid = new THREE.GridHelper(40, 40, 0x0ea5e9, 0x0c2d48);
    grid.position.y = -2.2;
    scene.add(grid);

    // Crisp aviation lighting
    const sun = new THREE.DirectionalLight(0xfff8ed, 3.2);
    sun.position.set(6, 10, 5);
    scene.add(sun);
    const rim = new THREE.DirectionalLight(0x38bdf8, 1.8);
    rim.position.set(-6, -2, -5);
    scene.add(rim);
    scene.add(new THREE.AmbientLight(0x93c5fd, 0.7));

    const planeGroup = new THREE.Group();
    scene.add(planeGroup);

    // Glowing Wing Fuel Tank X-ray boxes (inside left & right wings)
    const fuelTanks: THREE.Mesh[] = [];
    const tankMat = new THREE.MeshBasicMaterial({ color: 0x00f5d4, transparent: true, opacity: 0.72 });
    for (const sign of [1, -1]) {
      const tank = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.09, 0.34), tankMat.clone());
      tank.position.set(sign * 1.15, -0.04, -0.15);
      tank.rotation.y = sign * 0.36;
      planeGroup.add(tank);
      fuelTanks.push(tank);
    }

    // Center of Gravity glowing ring
    const cgRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.55, 0.03, 12, 48),
      new THREE.MeshBasicMaterial({ color: 0xfbbf24 })
    );
    cgRing.rotation.x = Math.PI / 2;
    cgRing.position.set(0, 0.05, -0.1);
    cgRing.visible = false;
    planeGroup.add(cgRing);

    // Lift (green upward) vs Fuel Weight (amber downward) arrows
    const liftArrows: THREE.ArrowHelper[] = [];
    const weightArrows: THREE.ArrowHelper[] = [];
    for (const x of [-1.6, -1.0, 1.0, 1.6]) {
      const lift = new THREE.ArrowHelper(new THREE.Vector3(0, 1, 0), new THREE.Vector3(x, 0.1, -0.2), 1.15, 0x22c55e, 0.28, 0.16);
      const weight = new THREE.ArrowHelper(new THREE.Vector3(0, -1, 0), new THREE.Vector3(x, -0.15, -0.2), 1.05, 0xf59e0b, 0.28, 0.16);
      lift.visible = false;
      weight.visible = false;
      planeGroup.add(lift);
      planeGroup.add(weight);
      liftArrows.push(lift);
      weightArrows.push(weight);
    }

    const loader = new GLTFLoader();
    loader.load(
      staticFile("models/airplane.glb"),
      (gltf) => {
        planeGroup.add(gltf.scene);
        stateRef.current = { renderer, scene, camera, planeGroup, fuelTanks, cgRing, liftArrows, weightArrows, grid };
        continueRender(readyHandle);
      },
      undefined,
      () => {
        stateRef.current = { renderer, scene, camera, planeGroup, fuelTanks, cgRing, liftArrows, weightArrows, grid };
        continueRender(readyHandle);
      }
    );

    return () => {
      renderer.dispose();
      container.innerHTML = "";
    };
  }, [width, height, readyHandle]);

  useEffect(() => {
    const st = stateRef.current;
    if (!st) return;
    const t = frame / Math.max(1, durationInFrames);

    // Forward flight grid motion + subtle banking
    st.grid.position.z = (frame * 0.18) % 1.0;
    st.planeGroup.position.y = Math.sin(frame * 0.08) * 0.08;
    st.planeGroup.rotation.z = Math.sin(t * Math.PI * 2) * 0.12;

    if (t < 0.25) {
      // Beat 1: Hero angle + pulsing wing fuel tanks
      const k = t / 0.25;
      st.camera.position.set(4.2 - k * 1.4, 2.0 + k * 0.6, 5.2 - k * 0.6);
      st.fuelTanks.forEach((ft) => ((ft.material as THREE.MeshBasicMaterial).opacity = 0.35 + 0.45 * Math.abs(Math.sin(frame * 0.2))));
      st.cgRing.visible = false;
      st.liftArrows.forEach((a) => (a.visible = false));
      st.weightArrows.forEach((a) => (a.visible = false));
    } else if (t < 0.5) {
      // Beat 2: Top-down Center of Gravity view
      const k = (t - 0.25) / 0.25;
      st.camera.position.set(1.2 - k * 1.2, 5.4, 2.4 - k * 0.8);
      st.fuelTanks.forEach((ft) => ((ft.material as THREE.MeshBasicMaterial).opacity = 0.85));
      st.cgRing.visible = true;
      st.cgRing.scale.setScalar(1.0 + 0.18 * Math.sin(frame * 0.25));
      st.liftArrows.forEach((a) => (a.visible = false));
      st.weightArrows.forEach((a) => (a.visible = false));
    } else if (t < 0.75) {
      // Beat 3: Front-quarter Lift vs Weight bending relief
      const k = (t - 0.5) / 0.25;
      st.camera.position.set(-2.2 + k * 4.4, 1.3, 5.0);
      st.fuelTanks.forEach((ft) => ((ft.material as THREE.MeshBasicMaterial).opacity = 0.75));
      st.cgRing.visible = false;
      st.liftArrows.forEach((a) => (a.visible = true));
      st.weightArrows.forEach((a) => (a.visible = true));
    } else {
      // Beat 4: Sleek hero orbit
      const k = (t - 0.75) / 0.25;
      const angle = k * Math.PI * 0.85;
      st.camera.position.set(Math.sin(angle) * 5.0, 1.8, Math.cos(angle) * 5.0);
      st.fuelTanks.forEach((ft) => ((ft.material as THREE.MeshBasicMaterial).opacity = 0.45));
      st.cgRing.visible = true;
      st.liftArrows.forEach((a) => (a.visible = false));
      st.weightArrows.forEach((a) => (a.visible = false));
    }

    st.camera.lookAt(0, 0, -0.2);
    st.renderer.render(st.scene, st.camera);
  }, [frame, durationInFrames]);

  return <div ref={mountRef} style={{ width: "100%", height: "100%" }} />;
};
