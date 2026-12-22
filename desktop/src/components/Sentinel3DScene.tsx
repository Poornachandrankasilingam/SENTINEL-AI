import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import {
  CORE_STATES,
  ORBITAL_AGENTS_META,
  type CameraPreset,
  type CoreStateKey,
  type GraphicsQuality,
  type LightingMood
} from "../lib/sentinelCoreState";

interface Sentinel3DSceneProps {
  coreState: CoreStateKey;
  cameraPreset: { preset: CameraPreset; seq: number };
  autoRotate: boolean;
  headTrack: boolean;
  xrayMode: boolean;
  scanBeam: boolean;
  lightingMood: LightingMood;
  graphicsQuality: GraphicsQuality;
  reducedMotion: boolean;
  interactiveNodes: boolean;
  onSelectAgentCode?: (agentCode: string) => void;
}

function createProceduralEnvMap(renderer: THREE.WebGLRenderer): THREE.Texture {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envScene = new THREE.Scene();
  envScene.background = new THREE.Color(0x040b1a);

  const stripGeo = new THREE.PlaneGeometry(16, 4);
  const cyanStrip = new THREE.Mesh(
    stripGeo,
    new THREE.MeshBasicMaterial({ color: 0x00f0ff, side: THREE.DoubleSide })
  );
  cyanStrip.position.set(0, 7, 5);
  cyanStrip.lookAt(0, 0, 0);
  envScene.add(cyanStrip);

  const blueStrip = new THREE.Mesh(
    stripGeo,
    new THREE.MeshBasicMaterial({ color: 0x1a8cff, side: THREE.DoubleSide })
  );
  blueStrip.position.set(-8, 3, -4);
  blueStrip.lookAt(0, 0, 0);
  envScene.add(blueStrip);

  const whiteStrip = new THREE.Mesh(
    new THREE.PlaneGeometry(10, 2),
    new THREE.MeshBasicMaterial({ color: 0xe6f6ff, side: THREE.DoubleSide })
  );
  whiteStrip.position.set(8, 5, 2);
  whiteStrip.lookAt(0, 0, 0);
  envScene.add(whiteStrip);

  const rt = pmrem.fromScene(envScene, 0.04);
  pmrem.dispose();
  return rt.texture;
}

export function Sentinel3DScene({
  coreState,
  cameraPreset,
  autoRotate,
  headTrack,
  xrayMode,
  scanBeam,
  lightingMood,
  graphicsQuality,
  reducedMotion,
  interactiveNodes,
  onSelectAgentCode
}: Sentinel3DSceneProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [webglUnavailable, setWebglUnavailable] = useState(false);

  // Live refs read by animation loop without recreating Three.js scene
  const stateRef = useRef({
    coreState,
    autoRotate,
    headTrack,
    xrayMode,
    scanBeam,
    reducedMotion,
    interactiveNodes
  });
  stateRef.current = {
    coreState,
    autoRotate,
    headTrack,
    xrayMode,
    scanBeam,
    reducedMotion,
    interactiveNodes
  };

  const onSelectRef = useRef(onSelectAgentCode);
  onSelectRef.current = onSelectAgentCode;

  const sceneRefs = useRef<{
    camera?: THREE.PerspectiveCamera;
    controls?: OrbitControls;
    renderer?: THREE.WebGLRenderer;
    scene?: THREE.Scene;
    particlesMesh?: THREE.Points;
    armorMats: Array<THREE.MeshPhysicalMaterial | THREE.MeshStandardMaterial>;
    keyLight?: THREE.DirectionalLight;
    rimLight?: THREE.DirectionalLight;
    targetCamPos: THREE.Vector3 | null;
    targetControlsTarget: THREE.Vector3 | null;
  }>({
    armorMats: [],
    targetCamPos: null,
    targetControlsTarget: null
  });

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let animFrame = 0;
    let renderer: THREE.WebGLRenderer | undefined;
    let envTexture: THREE.Texture | undefined;

    try {
      const scene = new THREE.Scene();
      scene.fog = new THREE.FogExp2(0x020611, 0.048);

      const camera = new THREE.PerspectiveCamera(40, window.innerWidth / window.innerHeight, 0.1, 100);
      camera.position.set(0, 1.15, 5.8);

      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
      renderer.setSize(window.innerWidth, window.innerHeight);
      renderer.setPixelRatio(
        graphicsQuality === "low" ? 1 : graphicsQuality === "medium" ? 1.5 : Math.min(window.devicePixelRatio, 2)
      );
      renderer.setClearColor(0x020611, 1);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.2;
      container.innerHTML = "";
      container.appendChild(renderer.domElement);

      envTexture = createProceduralEnvMap(renderer);
      scene.environment = envTexture;

      const controls = new OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.06;
      controls.enablePan = false;
      controls.minDistance = 2.4;
      controls.maxDistance = 11;
      controls.maxPolarAngle = Math.PI / 1.9;
      controls.target.set(0, 0.55, 0);

      const hemiLight = new THREE.HemisphereLight(0x88ccff, 0x050b18, 0.9);
      scene.add(hemiLight);

      const keyLight = new THREE.DirectionalLight(0xeef8ff, 2.2);
      keyLight.position.set(3.5, 5.5, 4.5);
      scene.add(keyLight);

      const rimLight = new THREE.DirectionalLight(0x00e5ff, 2.6);
      rimLight.position.set(-4.5, 3, -3.5);
      scene.add(rimLight);

      const reactorPoint = new THREE.PointLight(0x00f0ff, 2.8, 7);
      reactorPoint.position.set(0, 0.58, 1.1);
      scene.add(reactorPoint);

      const armorTitanium = new THREE.MeshPhysicalMaterial({
        color: 0x101829,
        metalness: 0.92,
        roughness: 0.24,
        clearcoat: 0.85,
        clearcoatRoughness: 0.14
      });
      const armorSilver = new THREE.MeshStandardMaterial({
        color: 0x8ea3bd,
        metalness: 0.94,
        roughness: 0.2
      });
      const carbonSuit = new THREE.MeshStandardMaterial({
        color: 0x060a12,
        metalness: 0.45,
        roughness: 0.65
      });

      const visorMat = new THREE.MeshPhysicalMaterial({
        color: 0x02121d,
        emissive: 0x00f0ff,
        emissiveIntensity: 1.6,
        roughness: 0.08,
        metalness: 0.9,
        clearcoat: 1.0
      });
      const eyeMat = new THREE.MeshStandardMaterial({
        color: 0xffffff,
        emissive: 0x00f0ff,
        emissiveIntensity: 3.4
      });
      const reactorMat = new THREE.MeshStandardMaterial({
        color: 0x00f0ff,
        emissive: 0x00f0ff,
        emissiveIntensity: 3.0,
        roughness: 0.1
      });

      const armorParts: THREE.Mesh[] = [];
      const registerArmor = (mesh: THREE.Mesh, offset: THREE.Vector3) => {
        mesh.userData.basePos = mesh.position.clone();
        mesh.userData.explodeOffset = offset;
        armorParts.push(mesh);
        return mesh;
      };

      const sentinelGroup = new THREE.Group();
      sentinelGroup.position.y = 0.05;
      scene.add(sentinelGroup);

      const waistCore = new THREE.Mesh(new THREE.CylinderGeometry(0.38, 0.31, 0.72, 12), carbonSuit);
      waistCore.position.y = -0.34;
      sentinelGroup.add(waistCore);

      const waistRing = new THREE.Mesh(new THREE.TorusGeometry(0.39, 0.032, 8, 28), armorSilver);
      waistRing.rotation.x = Math.PI / 2;
      waistRing.position.y = -0.62;
      sentinelGroup.add(waistRing);

      for (let i = 0; i < 4; i++) {
        const plate = registerArmor(
          new THREE.Mesh(new THREE.BoxGeometry(0.56 - i * 0.05, 0.085, 0.42), armorSilver),
          new THREE.Vector3(0, -i * 0.03, 0.18)
        );
        plate.position.set(0, -0.06 - i * 0.14, 0.08);
        sentinelGroup.add(plate);
      }

      const chestCore = new THREE.Mesh(new THREE.CylinderGeometry(0.76, 0.48, 0.96, 12), carbonSuit);
      chestCore.position.y = 0.5;
      chestCore.scale.set(1.12, 1, 0.76);
      sentinelGroup.add(chestCore);

      const pecL = registerArmor(
        new THREE.Mesh(new THREE.BoxGeometry(0.54, 0.54, 0.24), armorTitanium),
        new THREE.Vector3(-0.22, 0.08, 0.25)
      );
      pecL.position.set(-0.34, 0.6, 0.36);
      pecL.rotation.set(-0.14, 0.26, 0.09);
      sentinelGroup.add(pecL);

      const pecR = registerArmor(pecL.clone(), new THREE.Vector3(0.22, 0.08, 0.25));
      pecR.position.x = 0.34;
      pecR.rotation.y = -0.26;
      pecR.rotation.z = -0.09;
      sentinelGroup.add(pecR);

      const collarL = registerArmor(
        new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.09, 0.34), armorSilver),
        new THREE.Vector3(-0.1, 0.2, 0.1)
      );
      collarL.position.set(-0.36, 0.94, 0.14);
      collarL.rotation.z = -0.18;
      sentinelGroup.add(collarL);

      const collarR = registerArmor(collarL.clone(), new THREE.Vector3(0.1, 0.2, 0.1));
      collarR.position.x = 0.36;
      collarR.rotation.z = 0.18;
      sentinelGroup.add(collarR);

      const reactorHousing = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.16, 24), armorSilver);
      reactorHousing.rotation.x = Math.PI / 2;
      reactorHousing.position.set(0, 0.56, 0.44);
      sentinelGroup.add(reactorHousing);

      const reactorCore = new THREE.Mesh(new THREE.OctahedronGeometry(0.16, 1), reactorMat);
      reactorCore.position.set(0, 0.56, 0.53);
      sentinelGroup.add(reactorCore);

      const holoRingMats: THREE.MeshBasicMaterial[] = [];
      const rMat1 = new THREE.MeshBasicMaterial({ color: 0x00f0ff, transparent: true, opacity: 0.95 });
      holoRingMats.push(rMat1);

      const reactorRing1 = new THREE.Mesh(new THREE.TorusGeometry(0.23, 0.015, 8, 32), rMat1);
      reactorRing1.position.set(0, 0.56, 0.53);
      sentinelGroup.add(reactorRing1);

      const reactorRing2 = new THREE.Mesh(new THREE.TorusGeometry(0.29, 0.012, 8, 32), rMat1);
      reactorRing2.position.set(0, 0.56, 0.52);
      sentinelGroup.add(reactorRing2);

      const reactorRing3 = new THREE.Mesh(new THREE.TorusGeometry(0.34, 0.008, 8, 40), rMat1);
      reactorRing3.position.set(0, 0.56, 0.51);
      sentinelGroup.add(reactorRing3);

      const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.24, 0.36, 10), carbonSuit);
      neck.position.y = 1.08;
      sentinelGroup.add(neck);

      const pistonL = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.032, 0.44, 8), armorSilver);
      pistonL.position.set(-0.2, 1.06, 0.06);
      pistonL.rotation.z = -0.24;
      sentinelGroup.add(pistonL);
      const pistonR = pistonL.clone();
      pistonR.position.x = 0.2;
      pistonR.rotation.z = 0.24;
      sentinelGroup.add(pistonR);

      const headGroup = new THREE.Group();
      headGroup.position.set(0, 1.46, 0.02);
      sentinelGroup.add(headGroup);

      const skull = registerArmor(
        new THREE.Mesh(new THREE.CylinderGeometry(0.23, 0.17, 0.46, 8), armorTitanium),
        new THREE.Vector3(0, 0.22, 0)
      );
      skull.scale.set(1.06, 1, 1.2);
      headGroup.add(skull);

      const helmetCrest = registerArmor(
        new THREE.Mesh(new THREE.BoxGeometry(0.09, 0.28, 0.44), armorSilver),
        new THREE.Vector3(0, 0.35, -0.05)
      );
      helmetCrest.position.set(0, 0.19, -0.02);
      headGroup.add(helmetCrest);

      const earL = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.1, 12), armorSilver);
      earL.rotation.z = Math.PI / 2;
      earL.position.set(-0.25, 0.02, 0);
      headGroup.add(earL);
      const earR = earL.clone();
      earR.position.x = 0.25;
      headGroup.add(earR);

      const jaw = registerArmor(
        new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.11, 0.22), armorSilver),
        new THREE.Vector3(0, -0.1, 0.18)
      );
      jaw.position.set(0, -0.15, 0.12);
      headGroup.add(jaw);

      const visor = new THREE.Mesh(new THREE.BoxGeometry(0.39, 0.09, 0.07), visorMat);
      visor.position.set(0, 0.04, 0.25);
      headGroup.add(visor);

      const eyeL = new THREE.Mesh(new THREE.SphereGeometry(0.036, 14, 14), eyeMat);
      eyeL.position.set(-0.1, 0.04, 0.285);
      headGroup.add(eyeL);
      const eyeR = eyeL.clone();
      eyeR.position.x = 0.1;
      headGroup.add(eyeR);

      const mouthBarMesh = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.02, 0.02), reactorMat);
      mouthBarMesh.position.set(0, -0.13, 0.24);
      headGroup.add(mouthBarMesh);

      const buildArm = (side: number) => {
        const g = new THREE.Group();
        g.position.set(side * 1.04, 0.82, 0);
        g.add(new THREE.Mesh(new THREE.SphereGeometry(0.22, 14, 14), carbonSuit));

        const pauldron = registerArmor(
          new THREE.Mesh(
            new THREE.SphereGeometry(0.35, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.58),
            armorTitanium
          ),
          new THREE.Vector3(side * 0.28, 0.12, 0)
        );
        pauldron.rotation.z = side * -0.42;
        g.add(pauldron);

        const pauldronTrim = new THREE.Mesh(new THREE.TorusGeometry(0.33, 0.02, 8, 24, Math.PI), armorSilver);
        pauldronTrim.rotation.z = side * -0.42;
        pauldronTrim.position.y = 0.02;
        g.add(pauldronTrim);

        const upperArm = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.13, 0.72, 10), armorTitanium);
        upperArm.position.set(side * 0.08, -0.42, 0);
        upperArm.rotation.z = side * 0.12;
        g.add(upperArm);

        const elbowRing = new THREE.Mesh(new THREE.TorusGeometry(0.15, 0.025, 8, 20), armorSilver);
        elbowRing.position.set(side * 0.12, -0.78, 0);
        elbowRing.rotation.x = Math.PI / 2;
        g.add(elbowRing);

        const forearm = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.1, 0.66, 10), armorSilver);
        forearm.position.set(side * 0.16, -1.1, 0.12);
        forearm.rotation.x = -0.32;
        g.add(forearm);

        const wristGlow = new THREE.Mesh(new THREE.TorusGeometry(0.115, 0.015, 8, 20), rMat1);
        wristGlow.position.set(side * 0.16, -1.36, 0.2);
        wristGlow.rotation.x = Math.PI / 2 - 0.32;
        g.add(wristGlow);

        const palm = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.16, 0.08), carbonSuit);
        palm.position.set(side * 0.16, -1.48, 0.24);
        g.add(palm);
        return g;
      };

      const leftArmGroup = buildArm(-1);
      const rightArmGroup = buildArm(1);
      sentinelGroup.add(leftArmGroup, rightArmGroup);

      const scanMat = new THREE.MeshBasicMaterial({
        color: 0x00ff9d,
        transparent: true,
        opacity: 0.22,
        side: THREE.DoubleSide
      });
      const scanPlaneMesh = new THREE.Mesh(new THREE.RingGeometry(0.6, 2.2, 48), scanMat);
      scanPlaneMesh.rotation.x = -Math.PI / 2;
      scanPlaneMesh.visible = false;
      scene.add(scanPlaneMesh);

      const pedestal = new THREE.Mesh(new THREE.CylinderGeometry(1.45, 1.65, 0.12, 32), armorTitanium);
      pedestal.position.y = -1.24;
      scene.add(pedestal);

      const holoRings: THREE.Group[] = [];
      const ringConfigs = [
        { r: 2.05, tube: 0.015, tiltX: 1.25, tiltY: 0.25, opacity: 0.55 },
        { r: 2.48, tube: 0.01, tiltX: 1.48, tiltY: -0.35, opacity: 0.38 },
        { r: 2.9, tube: 0.012, tiltX: 1.05, tiltY: 0.45, opacity: 0.25 }
      ];
      ringConfigs.forEach((cfg, idx) => {
        const mat = new THREE.MeshBasicMaterial({ color: 0x00f0ff, transparent: true, opacity: cfg.opacity });
        holoRingMats.push(mat);
        const group = new THREE.Group();
        group.rotation.set(cfg.tiltX, cfg.tiltY, 0);
        group.add(new THREE.Mesh(new THREE.TorusGeometry(cfg.r, cfg.tube, 8, 96), mat));
        for (let i = 0; i < 24; i++) {
          const a = (i / 24) * Math.PI * 2;
          const tick = new THREE.Mesh(new THREE.BoxGeometry(0.025, 0.12, 0.01), mat);
          tick.position.set(Math.cos(a) * cfg.r, Math.sin(a) * cfg.r, 0);
          tick.rotation.z = a + Math.PI / 2;
          group.add(tick);
        }
        group.userData = { speed: (idx % 2 === 0 ? 0.18 : -0.14) * (1 + idx * 0.2) };
        scene.add(group);
        holoRings.push(group);
      });

      const grid = new THREE.GridHelper(18, 24, 0x00f0ff, 0x0b2547);
      grid.position.y = -1.3;
      if (!Array.isArray(grid.material)) {
        grid.material.opacity = 0.28;
        grid.material.transparent = true;
      }
      scene.add(grid);

      const pulseMat = new THREE.MeshBasicMaterial({
        color: 0x00f0ff,
        transparent: true,
        opacity: 0.45,
        side: THREE.DoubleSide
      });
      holoRingMats.push(pulseMat);
      const pulseRing = new THREE.Mesh(new THREE.RingGeometry(0.8, 0.92, 64), pulseMat);
      pulseRing.rotation.x = -Math.PI / 2;
      pulseRing.position.y = -1.28;
      scene.add(pulseRing);

      const agentNodeMeshes: THREE.Mesh[] = [];
      ORBITAL_AGENTS_META.forEach((agent, i) => {
        const mat = new THREE.MeshStandardMaterial({
          color: agent.hex,
          emissive: agent.hex,
          emissiveIntensity: 1.9,
          roughness: 0.2
        });
        const sphere = new THREE.Mesh(new THREE.OctahedronGeometry(0.18, 1), mat);
        sphere.userData = { agentCode: agent.code, baseAngle: (i / ORBITAL_AGENTS_META.length) * Math.PI * 2 };
        scene.add(sphere);
        agentNodeMeshes.push(sphere);
      });

      const particleCount = graphicsQuality === "low" ? 180 : graphicsQuality === "medium" ? 420 : 800;
      const pGeo = new THREE.BufferGeometry();
      const pPos = new Float32Array(particleCount * 3);
      for (let i = 0; i < particleCount; i++) {
        const radius = 1.8 + Math.random() * 5.2;
        const theta = Math.random() * Math.PI * 2;
        pPos[i * 3] = Math.cos(theta) * radius;
        pPos[i * 3 + 1] = (Math.random() - 0.35) * 4.5;
        pPos[i * 3 + 2] = Math.sin(theta) * radius;
      }
      pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
      const pMat = new THREE.PointsMaterial({ color: 0x00f0ff, size: 0.045, transparent: true, opacity: 0.65 });
      const particlesMesh = new THREE.Points(pGeo, pMat);
      scene.add(particlesMesh);

      sceneRefs.current = {
        camera,
        controls,
        renderer,
        scene,
        particlesMesh,
        armorMats: [armorTitanium, armorSilver],
        keyLight,
        rimLight,
        targetCamPos: null,
        targetControlsTarget: null
      };

      const mouseNDC = { x: 0, y: 0 };
      const raycaster = new THREE.Raycaster();
      const pointer = new THREE.Vector2();
      const clock = new THREE.Clock();
      const currentColor = new THREE.Color(CORE_STATES[stateRef.current.coreState].color);
      const targetColor = new THREE.Color(CORE_STATES[stateRef.current.coreState].color);

      const handleResize = () => {
        camera.aspect = window.innerWidth / window.innerHeight;
        camera.updateProjectionMatrix();
        renderer?.setSize(window.innerWidth, window.innerHeight);
      };
      const handleMouseMove = (e: MouseEvent) => {
        mouseNDC.x = (e.clientX / window.innerWidth) * 2 - 1;
        mouseNDC.y = -(e.clientY / window.innerHeight) * 2 + 1;
      };
      const handlePointerDown = (e: PointerEvent) => {
        if (!stateRef.current.interactiveNodes) return;
        pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
        pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;
        raycaster.setFromCamera(pointer, camera);
        const hits = raycaster.intersectObjects(agentNodeMeshes);
        if (hits.length > 0) {
          const code = hits[0].object.userData.agentCode as string;
          onSelectRef.current?.(code);
        }
      };
      const handleDblClick = () => {
        sceneRefs.current.targetCamPos = new THREE.Vector3(0, 1.15, 5.8);
        sceneRefs.current.targetControlsTarget = new THREE.Vector3(0, 0.55, 0);
      };

      window.addEventListener("resize", handleResize);
      window.addEventListener("mousemove", handleMouseMove);
      renderer.domElement.addEventListener("pointerdown", handlePointerDown);
      renderer.domElement.addEventListener("dblclick", handleDblClick);

      const animate = () => {
        animFrame = requestAnimationFrame(animate);
        const dt = Math.min(clock.getDelta(), 0.05);
        const t = clock.getElapsedTime();
        const st = stateRef.current;
        const cfg = CORE_STATES[st.coreState];
        const mult = st.reducedMotion ? 0.15 : 1.0;

        controls.autoRotate = st.autoRotate;
        controls.autoRotateSpeed = 1.2;

        if (sceneRefs.current.targetCamPos && sceneRefs.current.targetControlsTarget) {
          camera.position.lerp(sceneRefs.current.targetCamPos, dt * 4.5);
          controls.target.lerp(sceneRefs.current.targetControlsTarget, dt * 4.5);
          if (camera.position.distanceTo(sceneRefs.current.targetCamPos) < 0.04) {
            sceneRefs.current.targetCamPos = null;
            sceneRefs.current.targetControlsTarget = null;
          }
        }

        armorParts.forEach((part) => {
          const basePos = part.userData.basePos as THREE.Vector3;
          const expOffset = part.userData.explodeOffset as THREE.Vector3;
          const dest = st.xrayMode ? basePos.clone().add(expOffset) : basePos;
          part.position.lerp(dest, dt * 5.0);
        });

        targetColor.setHex(cfg.color);
        currentColor.lerp(targetColor, dt * 4.5);
        visorMat.emissive.copy(currentColor);
        eyeMat.emissive.copy(currentColor);
        reactorMat.emissive.copy(currentColor);
        reactorPoint.color.copy(currentColor);
        holoRingMats.forEach((m) => m.color.copy(currentColor));
        pMat.color.copy(currentColor);

        sentinelGroup.position.y = 0.05 + Math.sin(t * 1.6 * cfg.breathe) * 0.055 * mult;
        sentinelGroup.rotation.y = Math.sin(t * 0.45) * 0.05 * mult;

        const targetYaw =
          st.coreState === "ANALYZING"
            ? Math.sin(t * 2.2) * 0.45
            : st.coreState === "THINKING"
              ? Math.sin(t * 0.9) * 0.25
              : st.headTrack
                ? THREE.MathUtils.clamp(mouseNDC.x * 0.48, -0.5, 0.5)
                : Math.sin(t * 0.8 * cfg.speed * 0.5) * 0.18 * mult;
        const targetPitch =
          st.coreState === "LISTENING"
            ? 0.1
            : st.coreState === "THINKING"
              ? -0.14
              : st.coreState === "SUCCESS"
                ? Math.sin(t * 4.0) * 0.12
                : st.headTrack
                  ? THREE.MathUtils.clamp(-mouseNDC.y * 0.25, -0.28, 0.28)
                  : Math.sin(t * 1.2 * cfg.breathe) * 0.06 * mult;
        headGroup.rotation.y = THREE.MathUtils.lerp(headGroup.rotation.y, targetYaw, dt * 5.0);
        headGroup.rotation.x = THREE.MathUtils.lerp(headGroup.rotation.x, targetPitch, dt * 5.0);

        mouthBarMesh.scale.x = st.coreState === "SPEAKING" ? 0.6 + Math.abs(Math.sin(t * 18)) * 1.1 : 0.7;

        reactorCore.rotation.y += dt * 1.8 * cfg.speed * mult;
        reactorCore.rotation.x += dt * 1.1 * cfg.speed * mult;
        reactorCore.scale.setScalar(1 + Math.sin(t * 4 * cfg.speed) * 0.12);
        reactorRing1.rotation.z += dt * 1.5 * cfg.speed * mult;
        reactorRing2.rotation.z -= dt * 1.1 * cfg.speed * mult;
        reactorRing3.rotation.z += dt * 0.75 * cfg.speed * mult;

        const scanActive = st.scanBeam || st.coreState === "SCANNING";
        scanPlaneMesh.visible = scanActive;
        if (scanActive) {
          scanPlaneMesh.position.y = -0.9 + (Math.sin(t * 2.2) * 0.5 + 0.5) * 2.85;
          scanMat.color.copy(currentColor);
        }

        const armRaise =
          st.coreState === "THREAT_DETECTED" || st.coreState === "ALERT"
            ? 0.34
            : st.coreState === "SCANNING" || st.coreState === "ANALYZING"
              ? 0.18
              : 0.05;
        leftArmGroup.rotation.z = THREE.MathUtils.lerp(
          leftArmGroup.rotation.z,
          Math.sin(t * 1.2 * cfg.speed) * 0.05 * mult - armRaise * 0.42,
          dt * 5.0
        );
        rightArmGroup.rotation.z = THREE.MathUtils.lerp(
          rightArmGroup.rotation.z,
          -Math.sin(t * 1.2 * cfg.speed) * 0.05 * mult + armRaise * 0.42,
          dt * 5.0
        );
        leftArmGroup.rotation.x = THREE.MathUtils.lerp(
          leftArmGroup.rotation.x,
          st.coreState === "SCANNING" ? -0.25 : 0,
          dt * 4.0
        );
        rightArmGroup.rotation.x = THREE.MathUtils.lerp(
          rightArmGroup.rotation.x,
          st.coreState === "ANALYZING" ? -0.25 : 0,
          dt * 4.0
        );

        holoRings.forEach((g) => {
          g.rotation.z += dt * (g.userData.speed as number) * cfg.speed * mult;
        });

        const p = (t * 0.45 * cfg.speed) % 1;
        const sc = 0.8 + p * 6.5;
        pulseRing.scale.set(sc, sc, 1);
        pulseMat.opacity = (1 - p) * 0.35;

        agentNodeMeshes.forEach((mesh, idx) => {
          const a = (mesh.userData.baseAngle as number) + t * 0.28 * mult;
          const rad = 2.15;
          mesh.position.set(Math.cos(a) * rad, 0.5 + Math.sin(t * 1.3 + idx) * 0.35, Math.sin(a) * rad);
          mesh.rotation.y += dt * 1.2 * mult;
        });

        particlesMesh.rotation.y += dt * 0.05 * cfg.speed * mult;

        controls.update();
        renderer?.render(scene, camera);
      };
      animate();

      return () => {
        cancelAnimationFrame(animFrame);
        window.removeEventListener("resize", handleResize);
        window.removeEventListener("mousemove", handleMouseMove);
        renderer?.domElement.removeEventListener("pointerdown", handlePointerDown);
        renderer?.domElement.removeEventListener("dblclick", handleDblClick);
        controls.dispose();
        envTexture?.dispose();
        renderer?.dispose();
      };
    } catch {
      setWebglUnavailable(true);
    }
  }, [graphicsQuality]);

  // Apply X-Ray material toggles dynamically
  useEffect(() => {
    sceneRefs.current.armorMats.forEach((m) => {
      m.wireframe = xrayMode;
      m.transparent = xrayMode;
      m.opacity = xrayMode ? 0.55 : 1.0;
    });
  }, [xrayMode]);

  // Apply camera presets dynamically
  useEffect(() => {
    const p = cameraPreset.preset;
    if (cameraPreset.seq === 0) return;
    if (p === "full" || p === "reset") {
      sceneRefs.current.targetCamPos = new THREE.Vector3(0, 1.15, 5.8);
      sceneRefs.current.targetControlsTarget = new THREE.Vector3(0, 0.55, 0);
    } else if (p === "closeup") {
      sceneRefs.current.targetCamPos = new THREE.Vector3(0, 1.38, 2.5);
      sceneRefs.current.targetControlsTarget = new THREE.Vector3(0, 1.25, 0);
    } else if (p === "side") {
      sceneRefs.current.targetCamPos = new THREE.Vector3(4.8, 1.15, 1.2);
      sceneRefs.current.targetControlsTarget = new THREE.Vector3(0, 0.65, 0);
    } else if (p === "top") {
      sceneRefs.current.targetCamPos = new THREE.Vector3(0, 5.6, 2.6);
      sceneRefs.current.targetControlsTarget = new THREE.Vector3(0, 0.2, 0);
    }
  }, [cameraPreset]);

  // Apply lighting mood dynamically
  useEffect(() => {
    const { keyLight, rimLight } = sceneRefs.current;
    if (!keyLight || !rimLight) return;
    if (lightingMood === "cyber") {
      keyLight.color.setHex(0xeef8ff);
      keyLight.intensity = 2.2;
      rimLight.color.setHex(0x00e5ff);
      rimLight.intensity = 2.6;
    } else if (lightingMood === "stealth") {
      keyLight.color.setHex(0x3a4f7a);
      keyLight.intensity = 1.0;
      rimLight.color.setHex(0x1a8cff);
      rimLight.intensity = 1.4;
    } else if (lightingMood === "threat") {
      keyLight.color.setHex(0xffc2cc);
      keyLight.intensity = 1.8;
      rimLight.color.setHex(0xff2a55);
      rimLight.intensity = 3.2;
    } else if (lightingMood === "silver") {
      keyLight.color.setHex(0xffffff);
      keyLight.intensity = 3.0;
      rimLight.color.setHex(0xcceeff);
      rimLight.intensity = 2.0;
    }
  }, [lightingMood]);

  if (webglUnavailable) {
    return (
      <div className="fixed inset-0 z-0 flex items-center justify-center bg-gradient-to-b from-[#020611] via-[#041028] to-[#020611]">
        <div className="glass-panel max-w-md rounded-2xl border border-sentinel-cyan/30 p-8 text-center">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full border-2 border-sentinel-cyan font-display text-xl text-sentinel-cyan">
            S
          </div>
          <h2 className="mb-2 font-display text-lg tracking-widest text-sentinel-cyan">3D VIEWPORT FALLBACK</h2>
          <p className="text-xs leading-relaxed text-slate-300">
            WebGL context is unavailable on this display driver. All SENTINEL AI agents, telemetry, and security controls remain fully operational.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="fixed inset-0 z-0 cursor-grab active:cursor-grabbing [&>canvas]:block [&>canvas]:h-full [&>canvas]:w-full [&>canvas]:outline-none"
    />
  );
}
