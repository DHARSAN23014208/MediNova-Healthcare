/**
 * MediNova Clinical AI - BioGen 3D Hero Experience
 * Procedural Glass Capsule, Split Double Helix, Torus Ring & Pie Segments
 * Palette: Chrome Silver (#CDCBCA), Laser Crimson (#D41514), Obsidian (#080808)
 */
(function () {
  'use strict';

  const canvas = document.getElementById('biogenHeroCanvas');
  if (!canvas || typeof THREE === 'undefined') return;

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Scene, Camera & Renderer
  const scene = new THREE.Scene();
  const width = canvas.clientWidth || canvas.parentElement.clientWidth || 900;
  const height = canvas.clientHeight || canvas.parentElement.clientHeight || 700;

  const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
  camera.position.set(0, 0, 9.2);

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      canvas: canvas,
      alpha: true,
      antialias: true,
      powerPreference: 'high-performance'
    });
  } catch (e) {
    console.warn('[Three.js] WebGL context failed, falling back:', e);
    return;
  }

  renderer.setSize(width, height, false);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));

  // Lighting
  const ambientLight = new THREE.AmbientLight(0xcdcbca, 0.85);
  scene.add(ambientLight);

  const keyLight = new THREE.DirectionalLight(0xffffff, 2.0);
  keyLight.position.set(-6, 7, 7);
  scene.add(keyLight);

  // Laser Crimson Rim Light
  const crimsonRim = new THREE.DirectionalLight(0xd41514, 3.2);
  crimsonRim.position.set(7, -5, -4);
  scene.add(crimsonRim);

  const crimsonCorePoint = new THREE.PointLight(0xd41514, 1.8, 10);
  crimsonCorePoint.position.set(0, 0, 0);
  scene.add(crimsonCorePoint);

  // Materials
  const glassMaterial = new THREE.MeshPhysicalMaterial({
    color: 0xcdcbca,
    metalness: 0.1,
    roughness: 0.12,
    transmission: 0.85,
    thickness: 0.75,
    transparent: true,
    opacity: 0.9,
    reflectivity: 0.85,
    clearcoat: 1.0,
    clearcoatRoughness: 0.1
  });

  const chromeRingMaterial = new THREE.MeshPhysicalMaterial({
    color: 0xcdcbca,
    metalness: 0.7,
    roughness: 0.22,
    clearcoat: 0.9,
    clearcoatRoughness: 0.15
  });

  const crimsonEmissiveMaterial = new THREE.MeshStandardMaterial({
    color: 0xd41514,
    emissive: 0xd41514,
    emissiveIntensity: 0.85,
    roughness: 0.35
  });

  const pearlMaterial = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    metalness: 0.75,
    roughness: 0.15
  });

  // Master Composition Group
  const masterGroup = new THREE.Group();
  scene.add(masterGroup);

  // 1. Double Helix DNA (Inside the Capsule)
  const helixGroup = new THREE.Group();
  const rungsCount = 18;
  const helixHeight = 3.2;
  const helixRadius = 0.42;
  const helixTurns = 2.0;

  class HelixCurve extends THREE.Curve {
    constructor(phase = 0) {
      super();
      this.phase = phase;
    }
    getPoint(t) {
      const angle = t * Math.PI * 2 * helixTurns + this.phase;
      const x = Math.cos(angle) * helixRadius;
      const z = Math.sin(angle) * helixRadius;
      const y = (t - 0.5) * helixHeight;
      return new THREE.Vector3(x, y, z);
    }
  }

  const strandGeo1 = new THREE.TubeGeometry(new HelixCurve(0), 64, 0.045, 12, false);
  const strandGeo2 = new THREE.TubeGeometry(new HelixCurve(Math.PI), 64, 0.045, 12, false);
  const strandMesh1 = new THREE.Mesh(strandGeo1, glassMaterial);
  const strandMesh2 = new THREE.Mesh(strandGeo2, glassMaterial);
  helixGroup.add(strandMesh1);
  helixGroup.add(strandMesh2);

  // Rungs
  for (let i = 0; i < rungsCount; i++) {
    const t = i / (rungsCount - 1);
    const p1 = new HelixCurve(0).getPoint(t);
    const p2 = new HelixCurve(Math.PI).getPoint(t);
    const dist = p1.distanceTo(p2);

    const rungGeo = new THREE.CylinderGeometry(0.03, 0.03, dist, 8);
    const rungMesh = new THREE.Mesh(rungGeo, crimsonEmissiveMaterial);

    const mid = new THREE.Vector3().addVectors(p1, p2).multiplyScalar(0.5);
    rungMesh.position.copy(mid);
    rungMesh.quaternion.setFromUnitVectors(
      new THREE.Vector3(0, 1, 0),
      new THREE.Vector3().subVectors(p2, p1).normalize()
    );
    helixGroup.add(rungMesh);
  }
  masterGroup.add(helixGroup);

  // 2. Glass Capsule Halves
  const capsuleGroup = new THREE.Group();
  const capRadius = 0.78;
  const capHeight = 1.25;

  function createCapsuleHalf(isTop) {
    const half = new THREE.Group();
    const cylGeo = new THREE.CylinderGeometry(capRadius, capRadius, capHeight, 32, 1, true);
    const cylMesh = new THREE.Mesh(cylGeo, glassMaterial);

    const domeGeo = new THREE.SphereGeometry(
      capRadius,
      32,
      16,
      0,
      Math.PI * 2,
      isTop ? 0 : Math.PI / 2,
      Math.PI / 2
    );
    const domeMesh = new THREE.Mesh(domeGeo, glassMaterial);
    domeMesh.position.y = isTop ? capHeight / 2 : -capHeight / 2;

    half.add(cylMesh);
    half.add(domeMesh);
    return half;
  }

  const capsuleTop = createCapsuleHalf(true);
  const capsuleBottom = createCapsuleHalf(false);
  capsuleGroup.add(capsuleTop);
  capsuleGroup.add(capsuleBottom);
  masterGroup.add(capsuleGroup);

  // 3. Thick Torus Ring Behind Capsule
  const ringGeo = new THREE.TorusGeometry(2.35, 0.36, 24, 64);
  const ringMesh = new THREE.Mesh(ringGeo, chromeRingMaterial);
  ringMesh.rotation.x = Math.PI * 0.15;
  masterGroup.add(ringMesh);

  // 4. Four Pie-Wedge Segments
  const wedgeGroup = new THREE.Group();
  const wedgeCount = 4;
  const innerR = 1.05;
  const outerR = 2.15;

  for (let w = 0; w < wedgeCount; w++) {
    const shape = new THREE.Shape();
    const startAngle = (w * Math.PI) / 2 + 0.12;
    const endAngle = ((w + 1) * Math.PI) / 2 - 0.12;

    shape.absarc(0, 0, outerR, startAngle, endAngle, false);
    shape.absarc(0, 0, innerR, endAngle, startAngle, true);
    shape.closePath();

    const extrudeSettings = { depth: 0.32, bevelEnabled: true, bevelSegments: 3, steps: 1, bevelSize: 0.04, bevelThickness: 0.04 };
    const wedgeGeo = new THREE.ExtrudeGeometry(shape, extrudeSettings);
    wedgeGeo.center();
    const wedgeMesh = new THREE.Mesh(wedgeGeo, glassMaterial);
    wedgeMesh.position.z = -0.15;
    wedgeGroup.add(wedgeMesh);
  }
  masterGroup.add(wedgeGroup);

  // 5. Glossy Pearl Spheres
  const spheresGroup = new THREE.Group();
  const spherePositions = [
    [-2.2, 1.35, 0.75, 0.22],
    [2.35, -1.15, 0.65, 0.24],
    [-0.95, -2.1, 1.05, 0.18],
    [1.75, 2.05, -0.45, 0.2]
  ];

  spherePositions.forEach(([x, y, z, r]) => {
    const sGeo = new THREE.SphereGeometry(r, 24, 24);
    const sMesh = new THREE.Mesh(sGeo, pearlMaterial);
    sMesh.position.set(x, y, z);
    spheresGroup.add(sMesh);
  });
  masterGroup.add(spheresGroup);

  // Position master group right-center matching BioGen hero
  masterGroup.position.set(1.4, 0.15, 0);

  // GSAP Choreography (Intro Transition: 0.0s -> 1.2s)
  if (window.gsap && !reduceMotion) {
    // Initial states before reveal
    masterGroup.scale.set(0.72, 0.72, 0.72);
    masterGroup.rotation.z = 0;
    capsuleTop.position.y = 0.7;
    capsuleBottom.position.y = -0.7;
    wedgeGroup.position.z = -3.5;
    wedgeGroup.scale.set(0.6, 0.6, 0.6);
    ringMesh.scale.set(0.75, 0.75, 0.75);

    const tl = gsap.timeline({ defaults: { ease: 'power2.out' } });

    // Step 1: Upright capsule appears with stroke
    tl.to(masterGroup.scale, { x: 1, y: 1, z: 1, duration: 0.4 }, 0)
      // Step 2: Capsule tilts to diagonal and split apart
      .to(masterGroup.rotation, { z: 0.48, duration: 0.45, ease: 'power2.inOut' }, 0.35)
      .to(capsuleTop.position, { y: 1.65, duration: 0.45, ease: 'power2.out' }, 0.35)
      .to(capsuleBottom.position, { y: -1.65, duration: 0.45, ease: 'power2.out' }, 0.35)
      // Step 3: Wedges and ring fly in to assembled composition
      .to(wedgeGroup.position, { z: 0, duration: 0.5, ease: 'back.out(1.4)' }, 0.65)
      .to(wedgeGroup.scale, { x: 1, y: 1, z: 1, duration: 0.5 }, 0.65)
      .to(ringMesh.scale, { x: 1, y: 1, z: 1, duration: 0.5 }, 0.7);
  } else {
    // Static assembled state for reduced-motion
    masterGroup.scale.set(1, 1, 1);
    masterGroup.rotation.z = 0.48;
    capsuleTop.position.y = 1.65;
    capsuleBottom.position.y = -1.65;
    wedgeGroup.position.z = 0;
  }

  // Render & Idle Animation Loop
  let isVisible = true;
  let reqId = null;
  const clock = new THREE.Clock();

  function animate() {
    if (!isVisible) return;
    reqId = requestAnimationFrame(animate);

    if (!reduceMotion) {
      const time = clock.getElapsedTime();
      masterGroup.rotation.y += 0.0035;
      masterGroup.position.y = 0.15 + Math.sin(time * 0.8) * 0.07;
      helixGroup.rotation.y += 0.006;
    }

    renderer.render(scene, camera);
  }

  // IntersectionObserver to pause WebGL off-screen
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            if (!isVisible) {
              isVisible = true;
              animate();
            }
          } else {
            isVisible = false;
            if (reqId) cancelAnimationFrame(reqId);
          }
        });
      },
      { threshold: 0.05 }
    );
    observer.observe(canvas);
  }

  animate();

  // Resize handler
  window.addEventListener('resize', () => {
    const w = canvas.clientWidth || canvas.parentElement.clientWidth || 900;
    const h = canvas.clientHeight || canvas.parentElement.clientHeight || 700;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
  }, { passive: true });
})();
