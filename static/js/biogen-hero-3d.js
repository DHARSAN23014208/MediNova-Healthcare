/**
 * MEDINOVA — IMMERSIVE CLINICAL INTELLIGENCE
 * Hero 3D Experience: Interactive Anatomical Heart & Glassmorphic Orbit
 * Palette: Obsidian (#080B10), Electric Blue (#164CFF), Laser Crimson (#D41514), Chrome Silver (#CDCBCA)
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

  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
  camera.position.set(0, 0, 8.5);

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
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.15;

  // 4-Point Medical Studio Lighting
  const ambientLight = new THREE.AmbientLight(0x192233, 0.9);
  scene.add(ambientLight);

  // Key Light: Electric Blue
  const keyLight = new THREE.DirectionalLight(0x164CFF, 2.2);
  keyLight.position.set(-6, 7, 7);
  scene.add(keyLight);

  // Fill Light: Laser Crimson
  const crimsonFill = new THREE.DirectionalLight(0xD41514, 2.0);
  crimsonFill.position.set(7, -4, 4);
  scene.add(crimsonFill);

  // Rim Light: Pure Chrome White
  const rimLight = new THREE.DirectionalLight(0xFFFFFF, 2.4);
  rimLight.position.set(0, 8, -6);
  scene.add(rimLight);

  // Internal Core Glow Point
  const coreGlow = new THREE.PointLight(0x164CFF, 1.8, 12);
  coreGlow.position.set(0, 0, 1);
  scene.add(coreGlow);

  // Master Composition Group
  const masterGroup = new THREE.Group();
  scene.add(masterGroup);

  // --------------------------------------------------------------------------
  // 1. 3D ANATOMICAL HEART (VENTRICLES, AORTA, SVC, PULMONARY TRUNK, CORONARIES)
  // --------------------------------------------------------------------------
  const heartGroup = new THREE.Group();

  // Ventricles Myocardium Geometry
  const ventGeo = new THREE.SphereGeometry(1.65, 32, 28);
  const pos = ventGeo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    let x = pos.getX(i);
    let y = pos.getY(i);
    let z = pos.getZ(i);
    if (y < 0) {
      x *= 0.65;
      z *= 0.72;
      x += (y * 0.2); // anatomical apex tilt
    }
    if (z > 0 && Math.abs(x) < 0.4) {
      z *= 0.93; // anterior interventricular sulcus
    }
    pos.setXYZ(i, x, y, z);
  }
  ventGeo.computeVertexNormals();

  const ventMat = new THREE.MeshPhysicalMaterial({
    color: 0xBD1818,
    roughness: 0.32,
    metalness: 0.12,
    clearcoat: 0.65,
    clearcoatRoughness: 0.25,
    transmission: 0.08
  });
  const ventricles = new THREE.Mesh(ventGeo, ventMat);
  ventricles.position.set(0, -0.3, 0);
  heartGroup.add(ventricles);

  // Aorta Arch (Curved vascular pipe)
  const aortaCurve = new THREE.CubicBezierCurve3(
    new THREE.Vector3(0.1, 0.7, 0.1),
    new THREE.Vector3(0.2, 2.4, 0.4),
    new THREE.Vector3(-1.1, 2.5, -0.3),
    new THREE.Vector3(-1.2, 0.9, -0.7)
  );
  const aortaGeo = new THREE.TubeGeometry(aortaCurve, 32, 0.42, 16, false);
  const aortaMat = new THREE.MeshStandardMaterial({
    color: 0xE62626,
    roughness: 0.28,
    metalness: 0.2
  });
  const aorta = new THREE.Mesh(aortaGeo, aortaMat);
  heartGroup.add(aorta);

  // 3 Brachiocephalic arterial branches
  const branches = [
    { pos: new THREE.Vector3(-0.1, 2.2, 0.2), rot: 0.2 },
    { pos: new THREE.Vector3(-0.4, 2.3, 0.0), rot: 0.1 },
    { pos: new THREE.Vector3(-0.7, 2.2, -0.2), rot: -0.1 }
  ];
  branches.forEach(b => {
    const bGeo = new THREE.CylinderGeometry(0.1, 0.12, 0.75, 12);
    const bMesh = new THREE.Mesh(bGeo, aortaMat);
    bMesh.position.copy(b.pos);
    bMesh.rotation.z = b.rot;
    heartGroup.add(bMesh);
  });

  // Superior Vena Cava (Venous Blue)
  const svcCurve = new THREE.LineCurve3(
    new THREE.Vector3(1.15, 0.3, 0.3),
    new THREE.Vector3(1.15, 2.1, 0.1)
  );
  const svcGeo = new THREE.TubeGeometry(svcCurve, 16, 0.36, 14, false);
  const svcMat = new THREE.MeshStandardMaterial({
    color: 0x1A47B8,
    roughness: 0.35,
    metalness: 0.25
  });
  const svc = new THREE.Mesh(svcGeo, svcMat);
  heartGroup.add(svc);

  // Pulmonary Trunk (Crossing in front)
  const ptCurve = new THREE.CubicBezierCurve3(
    new THREE.Vector3(-0.35, 0.5, 0.8),
    new THREE.Vector3(-0.25, 1.3, 0.7),
    new THREE.Vector3(0.5, 1.5, 0.2),
    new THREE.Vector3(1.2, 1.4, -0.3)
  );
  const ptGeo = new THREE.TubeGeometry(ptCurve, 24, 0.38, 14, false);
  const ptMat = new THREE.MeshStandardMaterial({
    color: 0x2A5EB8,
    roughness: 0.32,
    metalness: 0.2
  });
  const pt = new THREE.Mesh(ptGeo, ptMat);
  heartGroup.add(pt);

  // Coronary Arteries (Glowing laser filaments)
  const caPoints = [
    new THREE.Vector3(0.1, 0.9, 1.35),
    new THREE.Vector3(0.0, 0.3, 1.55),
    new THREE.Vector3(-0.2, -0.3, 1.45),
    new THREE.Vector3(-0.4, -0.9, 1.15),
    new THREE.Vector3(-0.3, -1.4, 0.75)
  ];
  const caCurve = new THREE.CatmullRomCurve3(caPoints);
  const caGeo = new THREE.TubeGeometry(caCurve, 32, 0.05, 8, false);
  const caMat = new THREE.MeshBasicMaterial({ color: 0xD41514 });
  heartGroup.add(new THREE.Mesh(caGeo, caMat));

  masterGroup.add(heartGroup);

  // --------------------------------------------------------------------------
  // 2. CONCENTRIC GLASS ORBITAL RADAR RINGS
  // --------------------------------------------------------------------------
  const ringGroup = new THREE.Group();

  const glassRingMat = new THREE.MeshPhysicalMaterial({
    color: 0xCDCBCA,
    metalness: 0.1,
    roughness: 0.1,
    transmission: 0.85,
    transparent: true,
    opacity: 0.75,
    clearcoat: 1.0
  });

  const outerRingGeo = new THREE.TorusGeometry(2.7, 0.04, 16, 96);
  const outerRing = new THREE.Mesh(outerRingGeo, glassRingMat);
  outerRing.rotation.x = Math.PI * 0.35;
  ringGroup.add(outerRing);

  const innerRingGeo = new THREE.TorusGeometry(2.0, 0.03, 16, 80);
  const innerRingMat = new THREE.MeshBasicMaterial({ color: 0x164CFF, transparent: true, opacity: 0.6 });
  const innerRing = new THREE.Mesh(innerRingGeo, innerRingMat);
  innerRing.rotation.x = Math.PI * -0.25;
  ringGroup.add(innerRing);

  masterGroup.add(ringGroup);

  // Position master group right-center
  masterGroup.position.set(1.1, 0.1, 0);

  // Render & Animation Loop
  let isVisible = true;
  let reqId = null;
  const clock = new THREE.Clock();

  function animate() {
    if (!isVisible) return;
    reqId = requestAnimationFrame(animate);

    const delta = clock.getDelta();
    const elapsed = clock.getElapsedTime();

    if (!reduceMotion) {
      // Slow elegant orbit
      masterGroup.rotation.y += 0.004;
      masterGroup.position.y = 0.1 + Math.sin(elapsed * 0.8) * 0.06;
      ringGroup.rotation.z += 0.002;

      // Cardiac double pulse (lup-dup rhythm at 72 bpm)
      const cycle = (elapsed * (72 / 60) * Math.PI * 2) % (Math.PI * 2);
      let scale = 1.0;
      if (cycle < 0.4) {
        scale = 1.0 + Math.sin(cycle / 0.4 * Math.PI) * 0.045;
      } else if (cycle > 0.6 && cycle < 1.0) {
        scale = 1.0 + Math.sin((cycle - 0.6) / 0.4 * Math.PI) * 0.025;
      }
      heartGroup.scale.set(scale, scale, scale);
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
