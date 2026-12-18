import React, { useEffect, useRef, useState } from "react";
import { continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

function createEarthTextures() {
  const w = 1024;
  const h = 512;
  const dayCanvas = document.createElement("canvas");
  dayCanvas.width = w;
  dayCanvas.height = h;
  const dctx = dayCanvas.getContext("2d")!;
  dctx.fillStyle = "#071d49";
  dctx.fillRect(0, 0, w, h);

  const nightCanvas = document.createElement("canvas");
  nightCanvas.width = w;
  nightCanvas.height = h;
  const nctx = nightCanvas.getContext("2d")!;
  nctx.fillStyle = "#000000";
  nctx.fillRect(0, 0, w, h);

  // Deterministic procedural continents + city clusters
  let seed = 42;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) % 4294967296;
    return seed / 4294967296;
  };
  for (let i = 0; i < 110; i++) {
    const cx = rand() * w;
    const cy = 60 + rand() * (h - 120);
    const rx = 25 + rand() * 75;
    const ry = 18 + rand() * 55;
    dctx.fillStyle = rand() > 0.4 ? "#234d2c" : "#3a5f38";
    dctx.beginPath();
    dctx.ellipse(cx, cy, rx, ry, rand() * Math.PI, 0, Math.PI * 2);
    dctx.fill();

    for (let c = 0; c < 18; c++) {
      const lx = cx + (rand() - 0.5) * rx * 1.4;
      const ly = cy + (rand() - 0.5) * ry * 1.4;
      nctx.fillStyle = `rgba(255, 190, 80, ${0.4 + rand() * 0.6})`;
      nctx.fillRect(lx, ly, 2.2, 2.2);
    }
  }
  const dayTex = new THREE.CanvasTexture(dayCanvas);
  const nightTex = new THREE.CanvasTexture(nightCanvas);
  return { dayTex, nightTex };
}

export const GpsHybridScene: React.FC = () => {
  const frame = useCurrentFrame();
  const { durationInFrames, width, height } = useVideoConfig();
  const mountRef = useRef<HTMLDivElement>(null);
  const [readyHandle] = useState(() => delayRender("Load Blender GPS Satellite GLB"));
  const stateRef = useRef<{
    renderer: THREE.WebGLRenderer;
    scene: THREE.Scene;
    camera: THREE.PerspectiveCamera;
    earth: THREE.Mesh;
    pivots: THREE.Group[];
    clockCore: THREE.Mesh;
    beam: THREE.Mesh;
    jams: THREE.Mesh[];
  } | null>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "high-performance" });
    renderer.setSize(width, height);
    renderer.setPixelRatio(1);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x02040a);

    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 2.2, 11.5);

    // Starfield
    const starGeo = new THREE.BufferGeometry();
    const starCount = 1600;
    const starPos = new Float32Array(starCount * 3);
    for (let i = 0; i < starCount; i++) {
      const r = 25 + (i % 20);
      const theta = ((i * 137.5) * Math.PI) / 180;
      const phi = Math.acos(1 - (2 * ((i % 97) + 0.5)) / 97);
      starPos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      starPos[i * 3 + 1] = r * Math.cos(phi);
      starPos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
    }
    starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({ color: 0xe6f0ff, size: 0.12 }));
    scene.add(stars);

    // Sunlight + Rim
    const sun = new THREE.DirectionalLight(0xfff6e5, 3.6);
    sun.position.set(8, 3, 5);
    scene.add(sun);
    const rim = new THREE.PointLight(0x3898ff, 12, 30);
    rim.position.set(-7, -3, -5);
    scene.add(rim);
    scene.add(new THREE.AmbientLight(0x101c33, 0.8));

    // Earth + Night Lights + Fresnel Atmosphere
    const { dayTex, nightTex } = createEarthTextures();
    const earth = new THREE.Mesh(
      new THREE.SphereGeometry(2.3, 64, 48),
      new THREE.MeshStandardMaterial({
        map: dayTex,
        emissiveMap: nightTex,
        emissive: new THREE.Color(0xffb84d),
        emissiveIntensity: 1.4,
        roughness: 0.65,
        metalness: 0.1,
      })
    );
    scene.add(earth);

    const atmo = new THREE.Mesh(
      new THREE.SphereGeometry(2.44, 64, 48),
      new THREE.ShaderMaterial({
        transparent: true,
        blending: THREE.AdditiveBlending,
        side: THREE.BackSide,
        vertexShader: `varying vec3 vNormal; void main() { vNormal = normalize(normalMatrix * normal); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
        fragmentShader: `varying vec3 vNormal; void main() { float i = pow(0.68 - dot(vNormal, vec3(0, 0, 1.0)), 3.2); gl_FragColor = vec4(0.18, 0.62, 1.0, 1.0) * i * 1.6; }`,
      })
    );
    scene.add(atmo);

    // Atomic Clock Core (Beat 2)
    const clockCore = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.16, 2),
      new THREE.MeshBasicMaterial({ color: 0xb84dff })
    );
    clockCore.visible = false;

    // Signal Beam (Beat 3)
    const beam = new THREE.Mesh(
      new THREE.ConeGeometry(0.65, 3.2, 32, 1, true),
      new THREE.MeshBasicMaterial({ color: 0x00e5ff, transparent: true, opacity: 0.35, side: THREE.DoubleSide })
    );
    beam.position.set(0, 2.2, 1.8);
    beam.rotation.x = Math.PI * 0.72;
    beam.visible = false;
    scene.add(beam);

    // Ground Jamming Waves (Beat 4)
    const jams: THREE.Mesh[] = [];
    for (let j = 0; j < 3; j++) {
      const jam = new THREE.Mesh(
        new THREE.TorusGeometry(1.0, 0.04, 12, 64),
        new THREE.MeshBasicMaterial({ color: 0xff1e38 })
      );
      jam.position.set(0, 2.32, 0);
      jam.rotation.x = Math.PI / 2;
      jam.visible = false;
      scene.add(jam);
      jams.push(jam);
    }

    const pivots: THREE.Group[] = [];
    const configs = [
      { tiltX: 0.45, tiltZ: 0.2, radius: 4.2 },
      { tiltX: -0.52, tiltZ: 0.35, radius: 4.6 },
      { tiltX: 0.25, tiltZ: -0.55, radius: 4.4 },
    ];

    const loader = new GLTFLoader();
    loader.load(
      staticFile("models/gps_satellite.glb"),
      (gltf) => {
        configs.forEach((cfg, idx) => {
          const pivot = new THREE.Group();
          pivot.rotation.set(cfg.tiltX, idx * 2.1, cfg.tiltZ);

          const ring = new THREE.Mesh(
            new THREE.TorusGeometry(cfg.radius, 0.015, 8, 96),
            new THREE.MeshBasicMaterial({ color: 0x00c8ff, transparent: true, opacity: 0.7 })
          );
          ring.rotation.x = Math.PI / 2;
          pivot.add(ring);

          const sat = gltf.scene.clone(true);
          sat.position.set(cfg.radius, 0, 0);
          sat.scale.setScalar(1.05);
          if (idx === 0) {
            clockCore.position.set(cfg.radius, 0.38, 0);
            pivot.add(clockCore);
          }
          pivot.add(sat);
          scene.add(pivot);
          pivots.push(pivot);
        });

        stateRef.current = { renderer, scene, camera, earth, pivots, clockCore, beam, jams };
        continueRender(readyHandle);
      },
      undefined,
      () => {
        stateRef.current = { renderer, scene, camera, earth, pivots, clockCore, beam, jams };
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
    st.earth.rotation.y = t * Math.PI * 2.0;
    st.pivots.forEach((p, idx) => {
      p.rotation.y = idx * 2.1 + t * Math.PI * (4.0 + idx * 0.5);
    });

    // 4-Beat Camera & Effects
    if (t < 0.25) {
      const k = t / 0.25;
      st.camera.position.set(Math.sin(k * 0.8) * 3.5, 2.0 + k * 1.2, 11.8 - k * 1.2);
      st.clockCore.visible = false;
      st.beam.visible = false;
      st.jams.forEach((j) => (j.visible = false));
    } else if (t < 0.5) {
      const k = (t - 0.25) / 0.25;
      st.camera.position.set(4.5 - k * 2.5, 2.8 + k * 0.8, 7.6);
      st.clockCore.visible = true;
      const pulse = 1.0 + 0.45 * Math.abs(Math.sin(frame * 0.35));
      st.clockCore.scale.setScalar(pulse);
      st.beam.visible = false;
      st.jams.forEach((j) => (j.visible = false));
    } else if (t < 0.75) {
      const k = (t - 0.5) / 0.25;
      st.camera.position.set(3.2 - k * 6.0, 2.6, 8.8);
      st.clockCore.visible = false;
      st.beam.visible = true;
      st.jams.forEach((j) => (j.visible = false));
    } else {
      const k = (t - 0.75) / 0.25;
      st.camera.position.set(-k * 3.5, 5.4, 9.2);
      st.clockCore.visible = false;
      st.beam.visible = false;
      st.jams.forEach((j, idx) => {
        j.visible = true;
        const phase = ((frame * 0.04 + idx * 0.33) % 1);
        j.scale.setScalar(0.2 + phase * 3.6);
      });
    }
    st.camera.lookAt(0, 0, 0);
    st.renderer.render(st.scene, st.camera);
  }, [frame, durationInFrames]);

  return <div ref={mountRef} style={{ width: "100%", height: "100%" }} />;
};
