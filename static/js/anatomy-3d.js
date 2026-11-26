/**
 * MEDINOVA — IMMERSIVE CLINICAL INTELLIGENCE
 * 3D Anatomical Visualization Engine (Three.js WebGL)
 * 
 * Supports organ-specific medical visualization for:
 * - Heart (Cardiovascular / Heart Disease)
 * - Thyroid (Endocrine / Thyroid Dysfunction around Trachea)
 * - Liver (Hepatic System)
 * - Kidney (Renal System - Bilateral)
 * - Diabetes / Pancreas (Pancreatic Gland + Islets of Langerhans)
 * - Pneumonia / Lungs (Pulmonary System with Bronchial Tree)
 * - Breast Cancer (Cellular & Lobular Glandular Architecture)
 * - Malaria (Microscopic Biconcave Erythrocyte + Plasmodium Trophozoite)
 * - Arrhythmia (Electrophysiological Heart + Dynamic ECG Waveform)
 * - Retinopathy (3D Eye Globe + Retinal Vascular Fundus)
 */

(function () {
    'use strict';

    // Global Registry of active anatomical viewers
    window.MediNovaAnatomy = window.MediNovaAnatomy || {};

    const PALETTE = {
        obsidian: 0x080B10,
        deepCharcoal: 0x11151D,
        glassSurface: 0x191F2A,
        electricBlue: 0x164CFF,
        electricBlueLight: 0x4D79FF,
        laserCrimson: 0xD41514,
        laserCrimsonLight: 0xFF3B3A,
        chromeSilver: 0xCDCBCA,
        softWhite: 0xF4F5F7,
        arterialRed: 0xB81414,
        venousBlue: 0x1A47B8,
        tissuePink: 0xDE5D76,
        tracheaGlass: 0x8FA4C4,
        hepaticBrown: 0x8C2C28,
        renalBrown: 0x872A2D,
        pancreasGold: 0xD99E52,
        lungTissue: 0x857B96,
        erythrocyte: 0xBD1818
    };

    /**
     * Reusable Anatomical Viewer Class
     */
    class AnatomicalViewer {
        constructor(container, options = {}) {
            this.container = container;
            this.organType = (options.organ || container.dataset.anatomyOrgan || 'heart').toLowerCase();
            this.interactive = options.interactive !== false;
            this.showCallouts = options.showCallouts !== false && !container.classList.contains('forma-stack-3d-stage');
            this.pulseRate = options.pulseRate || 72;
            this.isReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

            this.scene = null;
            this.camera = null;
            this.renderer = null;
            this.organGroup = null;
            this.calloutGroup = null;
            this.animationFrameId = null;
            this.clock = new THREE.Clock();
            this.isVisible = true;

            // Interaction state
            this.isDragging = false;
            this.previousMousePosition = { x: 0, y: 0 };
            this.targetRotation = { x: 0.1, y: 0 };
            this.currentRotation = { x: 0.1, y: 0 };
            this.autoRotate = !this.isReducedMotion;
            this.autoRotateSpeed = 0.4;
            this.zoomLevel = 1.0;

            this.init();
        }

        init() {
            if (typeof THREE === 'undefined') {
                console.warn('[MediNova Anatomy] Three.js not loaded. Falling back to static illustration.');
                this.renderStaticFallback();
                return;
            }

            // Create canvas element
            this.canvas = document.createElement('canvas');
            this.canvas.className = 'anatomical-canvas';
            this.canvas.setAttribute('role', 'img');
            this.canvas.setAttribute('aria-label', `Interactive 3D anatomical visualization of the ${this.organType}`);
            // P2-14: Preserve static child components (ECG cards, metric chips) by removing only prior WebGL elements
            const oldCanvas = this.container.querySelector('canvas.anatomical-canvas');
            if (oldCanvas) oldCanvas.remove();
            const oldOverlays = this.container.querySelectorAll('.anatomical-grid-overlay, .anatomical-pulse-ring, .anatomical-callout-overlay');
            oldOverlays.forEach(el => el.remove());
            this.container.appendChild(this.canvas);

            // Add radar overlay and pulse rings
            const gridOverlay = document.createElement('div');
            gridOverlay.className = 'anatomical-grid-overlay';
            this.container.appendChild(gridOverlay);

            const ring1 = document.createElement('div');
            ring1.className = 'anatomical-pulse-ring';
            this.container.appendChild(ring1);

            const ring2 = document.createElement('div');
            ring2.className = 'anatomical-pulse-ring';
            this.container.appendChild(ring2);

            // Scene setup
            this.scene = new THREE.Scene();

            // Camera setup
            const width = this.container.clientWidth || 400;
            const height = this.container.clientHeight || 400;
            this.camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
            this.camera.position.set(0, 0, 7.5);

            // Renderer setup
            this.renderer = new THREE.WebGLRenderer({
                canvas: this.canvas,
                alpha: true,
                antialias: true,
                powerPreference: 'high-performance'
            });
            this.renderer.setSize(width, height);
            const maxDpr = window.innerWidth < 768 ? 1.25 : 2;
            this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxDpr));
            this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
            this.renderer.toneMappingExposure = 1.1;

            // P1-10: WebGL Context Loss Recovery
            this.canvas.addEventListener('webglcontextlost', (e) => {
                e.preventDefault();
                console.warn('[WebGL] Context lost on organ viewer:', this.organType);
                if (this.animationFrameId) {
                    cancelAnimationFrame(this.animationFrameId);
                }
                this.isLoopRunning = false;
            }, false);

            this.canvas.addEventListener('webglcontextrestored', () => {
                console.info('[WebGL] Context restored on organ viewer:', this.organType);
                this.setupLighting();
                this.buildOrgan(this.organType);
                if (this.isVisible && !this.isLoopRunning) {
                    this.animate();
                }
            }, false);

            // Lighting setup
            this.setupLighting();

            // Root organ container
            this.organGroup = new THREE.Group();
            this.scene.add(this.organGroup);

            // Callout pins container
            this.calloutOverlay = document.createElement('div');
            this.calloutOverlay.className = 'anatomical-callouts-layer';
            this.calloutOverlay.style.cssText = 'position: absolute; inset: 0; pointer-events: none; overflow: hidden;';
            this.container.appendChild(this.calloutOverlay);

            // Build organ model
            this.callouts = [];
            this.buildOrgan(this.organType);

            // Setup input events
            if (this.interactive) {
                this.bindEvents();
            }

            // IntersectionObserver for CPU / GPU conservation
            this.setupVisibilityObserver();

            // Start animation loop
            this.animate = this.animate.bind(this);
            this.animate();
        }

        setupLighting() {
            // Ambient light
            const ambient = new THREE.AmbientLight(0x2A344A, 0.85);
            this.scene.add(ambient);

            // Key Light - Cool Electric Blue from top-left
            const keyLight = new THREE.DirectionalLight(PALETTE.electricBlueLight, 1.8);
            keyLight.position.set(-6, 8, 6);
            this.scene.add(keyLight);

            // Fill Light - Warm Laser Crimson from bottom-right
            const fillLight = new THREE.DirectionalLight(PALETTE.laserCrimsonLight, 1.4);
            fillLight.position.set(6, -4, 4);
            this.scene.add(fillLight);

            // Rim Light - Pure Soft White from behind for glass silhouette
            const rimLight = new THREE.DirectionalLight(PALETTE.softWhite, 2.2);
            rimLight.position.set(0, 8, -6);
            this.scene.add(rimLight);
            this.rimLight = rimLight;

            // Core Clinical Point Light (internal glow)
            const internalGlow = new THREE.PointLight(PALETTE.electricBlue, 1.5, 12);
            internalGlow.position.set(0, 0, 1);
            this.scene.add(internalGlow);
            this.internalGlow = internalGlow;
        }

        /**
         * Organ Model Builder Factory
         */
        buildOrgan(type) {
            // Clear existing
            while (this.organGroup.children.length > 0) {
                const obj = this.organGroup.children[0];
                this.organGroup.remove(obj);
                if (obj.geometry) obj.geometry.dispose();
                if (obj.material) {
                    if (Array.isArray(obj.material)) obj.material.forEach(m => m.dispose());
                    else obj.material.dispose();
                }
            }
            this.callouts = [];
            this.calloutOverlay.innerHTML = '';

            switch (type) {
                case 'heart':
                case 'heart_disease':
                    this.buildHeartModel();
                    break;
                case 'thyroid':
                case 'thyroid_disease':
                    this.buildThyroidModel();
                    break;
                case 'liver':
                case 'liver_disease':
                    this.buildLiverModel();
                    break;
                case 'kidney':
                case 'kidney_disease':
                    this.buildKidneyModel();
                    break;
                case 'diabetes':
                case 'pancreas':
                    this.buildPancreasModel();
                    break;
                case 'pneumonia':
                case 'lungs':
                    this.buildLungsModel();
                    break;
                case 'breast_cancer':
                case 'breast':
                    this.buildBreastCancerModel();
                    break;
                case 'malaria':
                case 'rbc':
                    this.buildMalariaRbcModel();
                    break;
                case 'arrhythmia':
                case 'ecg':
                    this.buildArrhythmiaModel();
                    break;
                case 'retinopathy':
                case 'eye':
                    this.buildRetinopathyEyeModel();
                    break;
                default:
                    this.buildHeartModel();
                    break;
            }
        }

        // ---------------------------------------------------------------------
        // 1. HEART MODEL (Cardiovascular System)
        // ---------------------------------------------------------------------
        buildHeartModel() {
            const root = new THREE.Group();

            // Ventricular Myocardium Body
            const ventGeo = new THREE.SphereGeometry(1.6, 32, 28);
            const pos = ventGeo.attributes.position;
            for (let i = 0; i < pos.count; i++) {
                let x = pos.getX(i);
                let y = pos.getY(i);
                let z = pos.getZ(i);
                // Apex tapering and tilt
                if (y < 0) {
                    x *= 0.65;
                    z *= 0.7;
                    x += (y * 0.22); // apex tilt left
                }
                // Anterior cardiac groove
                if (z > 0 && Math.abs(x) < 0.4) {
                    z *= 0.92;
                }
                pos.setXYZ(i, x, y, z);
            }
            ventGeo.computeVertexNormals();

            const ventMat = new THREE.MeshPhysicalMaterial({
                color: PALETTE.arterialRed,
                roughness: 0.32,
                metalness: 0.12,
                clearcoat: 0.65,
                clearcoatRoughness: 0.25,
                transmission: 0.05
            });
            const ventricles = new THREE.Mesh(ventGeo, ventMat);
            ventricles.position.set(0, -0.4, 0);
            root.add(ventricles);

            // Aortic Arch (Curved vascular tube)
            const curve = new THREE.CubicBezierCurve3(
                new THREE.Vector3(0.1, 0.6, 0),
                new THREE.Vector3(0.2, 2.3, 0.4),
                new THREE.Vector3(-1.1, 2.4, -0.4),
                new THREE.Vector3(-1.2, 0.8, -0.7)
            );
            const aortaGeo = new THREE.TubeGeometry(curve, 32, 0.42, 16, false);
            const aortaMat = new THREE.MeshStandardMaterial({
                color: PALETTE.laserCrimsonLight,
                roughness: 0.28,
                metalness: 0.2
            });
            const aorta = new THREE.Mesh(aortaGeo, aortaMat);
            root.add(aorta);

            // Three Brachiocephalic branch arteries off arch
            const branchPositions = [
                { pos: new THREE.Vector3(-0.1, 2.1, 0.2), rot: 0.2 },
                { pos: new THREE.Vector3(-0.4, 2.2, 0.0), rot: 0.1 },
                { pos: new THREE.Vector3(-0.7, 2.1, -0.2), rot: -0.1 }
            ];
            branchPositions.forEach(b => {
                const bGeo = new THREE.CylinderGeometry(0.1, 0.12, 0.7, 12);
                const bMesh = new THREE.Mesh(bGeo, aortaMat);
                bMesh.position.copy(b.pos);
                bMesh.rotation.z = b.rot;
                root.add(bMesh);
            });

            // Superior Vena Cava (Right Atrium Entry - Blue venous tone)
            const svcCurve = new THREE.LineCurve3(
                new THREE.Vector3(1.1, 0.2, 0.3),
                new THREE.Vector3(1.1, 2.0, 0.1)
            );
            const svcGeo = new THREE.TubeGeometry(svcCurve, 16, 0.35, 14, false);
            const svcMat = new THREE.MeshStandardMaterial({
                color: PALETTE.venousBlue,
                roughness: 0.35,
                metalness: 0.25
            });
            const svc = new THREE.Mesh(svcGeo, svcMat);
            root.add(svc);

            // Pulmonary Trunk (Crossing in front of aorta)
            const ptCurve = new THREE.CubicBezierCurve3(
                new THREE.Vector3(-0.3, 0.4, 0.8),
                new THREE.Vector3(-0.2, 1.2, 0.7),
                new THREE.Vector3(0.5, 1.4, 0.2),
                new THREE.Vector3(1.2, 1.3, -0.3)
            );
            const ptGeo = new THREE.TubeGeometry(ptCurve, 24, 0.36, 14, false);
            const ptMat = new THREE.MeshStandardMaterial({
                color: 0x3A5FA8,
                roughness: 0.35,
                metalness: 0.2
            });
            const pt = new THREE.Mesh(ptGeo, ptMat);
            root.add(pt);

            // Coronary Arteries (Filaments across myocardium)
            const coronaries = new THREE.Group();
            const caPoints = [
                new THREE.Vector3(0.1, 0.8, 1.3),
                new THREE.Vector3(0.0, 0.2, 1.5),
                new THREE.Vector3(-0.2, -0.4, 1.4),
                new THREE.Vector3(-0.4, -1.0, 1.1),
                new THREE.Vector3(-0.3, -1.5, 0.7)
            ];
            const caCurve = new THREE.CatmullRomCurve3(caPoints);
            const caGeo = new THREE.TubeGeometry(caCurve, 32, 0.05, 8, false);
            const caMat = new THREE.MeshBasicMaterial({ color: PALETTE.laserCrimson });
            coronaries.add(new THREE.Mesh(caGeo, caMat));

            // Secondary diagonal branch
            const caPoints2 = [
                new THREE.Vector3(-0.2, -0.4, 1.4),
                new THREE.Vector3(0.4, -0.8, 1.2),
                new THREE.Vector3(0.7, -1.2, 0.8)
            ];
            const caCurve2 = new THREE.CatmullRomCurve3(caPoints2);
            const caGeo2 = new THREE.TubeGeometry(caCurve2, 24, 0.04, 8, false);
            coronaries.add(new THREE.Mesh(caGeo2, caMat));
            root.add(coronaries);

            this.organGroup.add(root);
            this.heartRoot = root;

            // Register Callouts
            this.addCallout(new THREE.Vector3(-0.3, 2.3, 0), 'Aortic Arch');
            this.addCallout(new THREE.Vector3(1.1, 1.6, 0.1), 'Superior Vena Cava');
            this.addCallout(new THREE.Vector3(-0.5, -0.6, 1.3), 'Left Ventricle');
            this.addCallout(new THREE.Vector3(0.6, -0.3, 1.2), 'Right Ventricle');
            this.addCallout(new THREE.Vector3(-0.4, -1.6, 0.7), 'Apex Cordis');
        }

        // ---------------------------------------------------------------------
        // 2. THYROID GLAND MODEL (around Trachea)
        // ---------------------------------------------------------------------
        buildThyroidModel() {
            const root = new THREE.Group();

            // Central Vertical Trachea with Cartilage Rings
            const tracheaHeight = 4.2;
            const tracheaRadius = 0.72;
            const tracheaGeo = new THREE.CylinderGeometry(tracheaRadius, tracheaRadius, tracheaHeight, 32, 32, true);
            const tracheaMat = new THREE.MeshPhysicalMaterial({
                color: PALETTE.tracheaGlass,
                roughness: 0.25,
                metalness: 0.1,
                transmission: 0.5,
                transparent: true,
                opacity: 0.85
            });
            const trachea = new THREE.Mesh(tracheaGeo, tracheaMat);
            root.add(trachea);

            // Tracheal Cartilage Horizontal Ridge Rings
            const ringCount = 10;
            const ringMat = new THREE.MeshStandardMaterial({
                color: 0xAEC0D8,
                roughness: 0.3,
                metalness: 0.15
            });
            for (let i = 0; i < ringCount; i++) {
                const y = -1.8 + i * 0.42;
                const ringGeo = new THREE.TorusGeometry(tracheaRadius + 0.02, 0.045, 12, 32);
                ringGeo.rotateX(Math.PI / 2);
                const ring = new THREE.Mesh(ringGeo, ringMat);
                ring.position.y = y;
                root.add(ring);
            }

            // Bilateral Thyroid Lobes Material (Vascular, granulated pink-crimson)
            const lobeMat = new THREE.MeshPhysicalMaterial({
                color: PALETTE.tissuePink,
                roughness: 0.38,
                metalness: 0.05,
                clearcoat: 0.45,
                clearcoatRoughness: 0.3
            });

            // Right Lobe
            const rLobeGeo = new THREE.SphereGeometry(1.1, 24, 24);
            const rPos = rLobeGeo.attributes.position;
            for (let i = 0; i < rPos.count; i++) {
                let x = rPos.getX(i);
                let y = rPos.getY(i);
                let z = rPos.getZ(i);
                y *= 1.6; // elongate vertically
                x *= 0.85;
                if (y > 0) x *= (1.0 - y * 0.18); // taper superiorly
                rPos.setXYZ(i, x, y, z);
            }
            rLobeGeo.computeVertexNormals();
            const rightLobe = new THREE.Mesh(rLobeGeo, lobeMat);
            rightLobe.position.set(-1.05, -0.1, 0.42);
            rightLobe.rotation.z = -0.14;
            rightLobe.rotation.y = 0.2;
            root.add(rightLobe);

            // Left Lobe (Slight anatomical asymmetry)
            const lLobeGeo = new THREE.SphereGeometry(1.08, 24, 24);
            const lPos = lLobeGeo.attributes.position;
            for (let i = 0; i < lPos.count; i++) {
                let x = lPos.getX(i);
                let y = lPos.getY(i);
                let z = lPos.getZ(i);
                y *= 1.62;
                x *= 0.84;
                if (y > 0) x *= (1.0 - y * 0.18);
                lPos.setXYZ(i, x, y, z);
            }
            lLobeGeo.computeVertexNormals();
            const leftLobe = new THREE.Mesh(lLobeGeo, lobeMat);
            leftLobe.position.set(1.05, -0.05, 0.42);
            leftLobe.rotation.z = 0.14;
            leftLobe.rotation.y = -0.2;
            root.add(leftLobe);

            // Central Connecting Isthmus
            const isthmusGeo = new THREE.CylinderGeometry(0.35, 0.38, 1.4, 16);
            isthmusGeo.rotateZ(Math.PI / 2);
            const isthmus = new THREE.Mesh(isthmusGeo, lobeMat);
            isthmus.position.set(0, -0.45, 0.74);
            root.add(isthmus);

            // Superior Thyroid Arteries (Glowing Crimson vascular branches)
            const artMat = new THREE.MeshBasicMaterial({ color: PALETTE.laserCrimson });
            const rArtCurve = new THREE.LineCurve3(
                new THREE.Vector3(-1.0, 1.8, 0.3),
                new THREE.Vector3(-1.05, 1.0, 0.4)
            );
            root.add(new THREE.Mesh(new THREE.TubeGeometry(rArtCurve, 12, 0.035, 8), artMat));

            const lArtCurve = new THREE.LineCurve3(
                new THREE.Vector3(1.0, 1.8, 0.3),
                new THREE.Vector3(1.05, 1.0, 0.4)
            );
            root.add(new THREE.Mesh(new THREE.TubeGeometry(lArtCurve, 12, 0.035, 8), artMat));

            this.organGroup.add(root);

            // Callouts
            this.addCallout(new THREE.Vector3(-1.2, 0.6, 0.6), 'Right Thyroid Lobe');
            this.addCallout(new THREE.Vector3(1.2, 0.6, 0.6), 'Left Thyroid Lobe');
            this.addCallout(new THREE.Vector3(0, -0.45, 0.8), 'Central Isthmus');
            this.addCallout(new THREE.Vector3(0, 1.7, 0.5), 'Tracheal Cartilage');
            this.addCallout(new THREE.Vector3(-1.0, 1.8, 0.3), 'Superior Thyroid Artery');
        }

        // ---------------------------------------------------------------------
        // 3. LIVER MODEL (Hepatic System)
        // ---------------------------------------------------------------------
        buildLiverModel() {
            const root = new THREE.Group();

            // Asymmetric Organic Hepatic Wedge
            const liverGeo = new THREE.SphereGeometry(1.8, 32, 24);
            const pos = liverGeo.attributes.position;
            for (let i = 0; i < pos.count; i++) {
                let x = pos.getX(i);
                let y = pos.getY(i);
                let z = pos.getZ(i);

                // Right lobe prominent expansion, left lobe tapering thin
                if (x > 0) {
                    x *= 1.45;
                    y *= 1.1;
                } else {
                    x *= 0.95;
                    y *= 0.75;
                    z *= 0.65;
                }
                // Superior convex dome against diaphragm
                if (y > 0) {
                    y *= 1.15;
                }
                // Inferior visceral flattening
                if (y < 0) {
                    y *= 0.65;
                }
                pos.setXYZ(i, x, y, z);
            }
            liverGeo.computeVertexNormals();

            const liverMat = new THREE.MeshPhysicalMaterial({
                color: PALETTE.hepaticBrown,
                roughness: 0.28,
                metalness: 0.1,
                clearcoat: 0.55,
                clearcoatRoughness: 0.2
            });
            const liverMesh = new THREE.Mesh(liverGeo, liverMat);
            root.add(liverMesh);

            // Falciform Ligament Line (Groove separating right & left lobes)
            const ligPoints = [
                new THREE.Vector3(-0.1, 1.6, 1.2),
                new THREE.Vector3(-0.15, 0.4, 1.6),
                new THREE.Vector3(-0.2, -0.7, 1.3)
            ];
            const ligCurve = new THREE.CatmullRomCurve3(ligPoints);
            const ligGeo = new THREE.TubeGeometry(ligCurve, 24, 0.05, 8, false);
            const ligMat = new THREE.MeshBasicMaterial({ color: PALETTE.electricBlueLight });
            root.add(new THREE.Mesh(ligGeo, ligMat));

            // Gallbladder (Inferior pear-shaped organ)
            const gbGeo = new THREE.SphereGeometry(0.38, 16, 16);
            gbGeo.scale(0.8, 1.5, 0.8);
            const gbMat = new THREE.MeshStandardMaterial({
                color: 0x4D8C57,
                roughness: 0.3,
                metalness: 0.1
            });
            const gb = new THREE.Mesh(gbGeo, gbMat);
            gb.position.set(0.6, -1.0, 0.7);
            gb.rotation.z = -0.3;
            root.add(gb);

            // Hepatic Portal Vein (Entering hilum)
            const pvCurve = new THREE.LineCurve3(
                new THREE.Vector3(0.2, -1.6, 0.2),
                new THREE.Vector3(0.1, -0.6, 0.3)
            );
            const pvGeo = new THREE.TubeGeometry(pvCurve, 12, 0.18, 10);
            const pvMat = new THREE.MeshStandardMaterial({ color: PALETTE.venousBlue });
            root.add(new THREE.Mesh(pvGeo, pvMat));

            this.organGroup.add(root);

            this.addCallout(new THREE.Vector3(1.3, 0.4, 1.2), 'Right Hepatic Lobe');
            this.addCallout(new THREE.Vector3(-1.1, 0.1, 0.8), 'Left Hepatic Lobe');
            this.addCallout(new THREE.Vector3(-0.15, 0.5, 1.6), 'Falciform Ligament');
            this.addCallout(new THREE.Vector3(0.6, -1.0, 0.8), 'Gallbladder (Vesica Biliaris)');
            this.addCallout(new THREE.Vector3(0.2, -1.4, 0.2), 'Hepatic Portal Vein');
        }

        // ---------------------------------------------------------------------
        // 4. KIDNEYS MODEL (Bilateral Renal System)
        // ---------------------------------------------------------------------
        buildKidneyModel() {
            const root = new THREE.Group();

            const createKidney = (isLeft) => {
                const kGroup = new THREE.Group();

                // Bean-shaped renal cortex
                const kGeo = new THREE.SphereGeometry(1.2, 28, 24);
                const pos = kGeo.attributes.position;
                for (let i = 0; i < pos.count; i++) {
                    let x = pos.getX(i);
                    let y = pos.getY(i);
                    let z = pos.getZ(i);
                    y *= 1.5; // elongate
                    // Medial hilum concavity
                    const medialSide = isLeft ? (x > 0) : (x < 0);
                    if (medialSide && Math.abs(y) < 0.8) {
                        x *= 0.55;
                    }
                    pos.setXYZ(i, x, y, z);
                }
                kGeo.computeVertexNormals();

                const kMat = new THREE.MeshPhysicalMaterial({
                    color: PALETTE.renalBrown,
                    roughness: 0.32,
                    metalness: 0.1,
                    clearcoat: 0.5
                });
                const kMesh = new THREE.Mesh(kGeo, kMat);
                kGroup.add(kMesh);

                // Superior Adrenal Cap (Golden-amber)
                const adGeo = new THREE.ConeGeometry(0.55, 0.6, 16);
                const adMat = new THREE.MeshStandardMaterial({
                    color: 0xC98D38,
                    roughness: 0.4
                });
                const adrenal = new THREE.Mesh(adGeo, adMat);
                adrenal.position.set(isLeft ? 0.2 : -0.2, 1.7, 0);
                adrenal.rotation.z = isLeft ? -0.2 : 0.2;
                kGroup.add(adrenal);

                // Renal Artery (Crimson)
                const artCurve = new THREE.LineCurve3(
                    new THREE.Vector3(isLeft ? 0.3 : -0.3, 0.1, 0),
                    new THREE.Vector3(isLeft ? 1.4 : -1.4, 0.2, -0.2)
                );
                const artMesh = new THREE.Mesh(
                    new THREE.TubeGeometry(artCurve, 12, 0.12, 8),
                    new THREE.MeshStandardMaterial({ color: PALETTE.laserCrimson })
                );
                kGroup.add(artMesh);

                // Renal Vein (Electric Blue)
                const veinCurve = new THREE.LineCurve3(
                    new THREE.Vector3(isLeft ? 0.3 : -0.3, -0.2, 0.15),
                    new THREE.Vector3(isLeft ? 1.4 : -1.4, -0.1, 0.15)
                );
                const veinMesh = new THREE.Mesh(
                    new THREE.TubeGeometry(veinCurve, 12, 0.14, 8),
                    new THREE.MeshStandardMaterial({ color: PALETTE.electricBlue })
                );
                kGroup.add(veinMesh);

                // Descending Ureter
                const urCurve = new THREE.CubicBezierCurve3(
                    new THREE.Vector3(isLeft ? 0.2 : -0.2, -0.4, 0),
                    new THREE.Vector3(isLeft ? 0.5 : -0.5, -1.2, 0),
                    new THREE.Vector3(isLeft ? 0.8 : -0.8, -1.8, 0),
                    new THREE.Vector3(isLeft ? 0.9 : -0.9, -2.4, 0)
                );
                const urMesh = new THREE.Mesh(
                    new THREE.TubeGeometry(urCurve, 20, 0.08, 8),
                    new THREE.MeshStandardMaterial({ color: 0xD8C68E, roughness: 0.4 })
                );
                kGroup.add(urMesh);

                return kGroup;
            };

            const leftKidney = createKidney(true);
            leftKidney.position.set(-1.6, 0.1, 0);
            leftKidney.rotation.z = 0.12;
            root.add(leftKidney);

            const rightKidney = createKidney(false);
            rightKidney.position.set(1.6, -0.15, 0); // anatomically slightly lower due to liver
            rightKidney.rotation.z = -0.12;
            root.add(rightKidney);

            // Abdominal Aorta & Inferior Vena Cava midline vessels
            const aortaGeo = new THREE.CylinderGeometry(0.24, 0.24, 4.6, 16);
            const aortaMid = new THREE.Mesh(aortaGeo, new THREE.MeshStandardMaterial({ color: PALETTE.laserCrimson }));
            aortaMid.position.set(-0.25, -0.2, -0.2);
            root.add(aortaMid);

            const ivcGeo = new THREE.CylinderGeometry(0.28, 0.28, 4.6, 16);
            const ivcMid = new THREE.Mesh(ivcGeo, new THREE.MeshStandardMaterial({ color: PALETTE.electricBlue }));
            ivcMid.position.set(0.35, -0.2, -0.1);
            root.add(ivcMid);

            this.organGroup.add(root);

            this.addCallout(new THREE.Vector3(-2.2, 0.6, 0.8), 'Left Renal Cortex');
            this.addCallout(new THREE.Vector3(2.2, 0.4, 0.8), 'Right Renal Cortex');
            this.addCallout(new THREE.Vector3(-1.5, 1.8, 0.3), 'Adrenal Gland (Suprarenal)');
            this.addCallout(new THREE.Vector3(0.35, 1.4, 0.2), 'Inferior Vena Cava');
            this.addCallout(new THREE.Vector3(-0.7, -1.8, 0.3), 'Descending Ureter');
        }

        // ---------------------------------------------------------------------
        // 5. PANCREAS MODEL (Endocrine System / Diabetes)
        // ---------------------------------------------------------------------
        buildPancreasModel() {
            const root = new THREE.Group();

            // Duodenal C-Loop (Translucent glass-tube framing head)
            const duoCurve = new THREE.CubicBezierCurve3(
                new THREE.Vector3(-1.8, 1.4, 0),
                new THREE.Vector3(-2.8, 0.6, 0.2),
                new THREE.Vector3(-2.8, -1.4, 0.2),
                new THREE.Vector3(-1.6, -1.6, 0)
            );
            const duoGeo = new THREE.TubeGeometry(duoCurve, 28, 0.48, 16);
            const duoMat = new THREE.MeshPhysicalMaterial({
                color: 0x99B3CE,
                roughness: 0.3,
                transmission: 0.6,
                transparent: true,
                opacity: 0.8
            });
            root.add(new THREE.Mesh(duoGeo, duoMat));

            // Pancreatic Gland Body (Tapering from head in C-loop to tail)
            const pancPoints = [
                new THREE.Vector3(-2.0, -0.3, 0.1), // Head
                new THREE.Vector3(-1.0, 0.1, 0.2),  // Neck
                new THREE.Vector3(0.3, 0.4, 0.1),   // Body
                new THREE.Vector3(1.6, 0.6, -0.1),  // Tail
                new THREE.Vector3(2.4, 0.9, -0.3)   // Splenic end
            ];
            const pancCurve = new THREE.CatmullRomCurve3(pancPoints);
            const pancGeo = new THREE.TubeGeometry(pancCurve, 32, 0.55, 16, false);
            const pancMat = new THREE.MeshPhysicalMaterial({
                color: PALETTE.pancreasGold,
                roughness: 0.45,
                metalness: 0.05,
                clearcoat: 0.3
            });
            const pancMesh = new THREE.Mesh(pancGeo, pancMat);
            root.add(pancMesh);

            // Main Pancreatic Duct (Duct of Wirsung - fine internal tube)
            const ductGeo = new THREE.TubeGeometry(pancCurve, 32, 0.08, 8, false);
            const ductMat = new THREE.MeshBasicMaterial({ color: PALETTE.softWhite });
            const ductMesh = new THREE.Mesh(ductGeo, ductMat);
            ductMesh.position.z += 0.25;
            root.add(ductMesh);

            // Microscopic Endocrine Islets of Langerhans (Glowing clusters)
            const islets = new THREE.Group();
            const isletCount = 18;
            for (let i = 0; i < isletCount; i++) {
                const u = 0.15 + (i / isletCount) * 0.75;
                const pt = pancCurve.getPoint(u);
                const isSphere = new THREE.SphereGeometry(0.08 + Math.random() * 0.05, 12, 12);
                const isColor = Math.random() > 0.4 ? PALETTE.electricBlue : PALETTE.laserCrimson;
                const isMat = new THREE.MeshBasicMaterial({ color: isColor });
                const isMesh = new THREE.Mesh(isSphere, isMat);
                isMesh.position.copy(pt);
                isMesh.position.x += (Math.random() - 0.5) * 0.3;
                isMesh.position.y += (Math.random() - 0.5) * 0.3;
                isMesh.position.z += 0.35;
                islets.add(isMesh);
            }
            root.add(islets);

            this.organGroup.add(root);

            this.addCallout(new THREE.Vector3(-2.0, -0.3, 0.6), 'Head of Pancreas (Caput)');
            this.addCallout(new THREE.Vector3(-2.6, 0.2, 0.4), 'Duodenal C-Loop');
            this.addCallout(new THREE.Vector3(0.3, 0.4, 0.6), 'Pancreatic Duct (Wirsung)');
            this.addCallout(new THREE.Vector3(1.2, 0.6, 0.5), 'Islets of Langerhans (Beta Cells)');
            this.addCallout(new THREE.Vector3(2.3, 0.9, 0.2), 'Pancreatic Tail (Cauda)');
        }

        // ---------------------------------------------------------------------
        // 6. LUNGS MODEL (Respiratory System / Pneumonia)
        // ---------------------------------------------------------------------
        buildLungsModel() {
            const root = new THREE.Group();

            // Central Trachea & Primary Bronchi Bifurcation
            const trachGeo = new THREE.CylinderGeometry(0.32, 0.32, 2.0, 16);
            const trachMat = new THREE.MeshStandardMaterial({ color: PALETTE.tracheaGlass, roughness: 0.3 });
            const trachea = new THREE.Mesh(trachGeo, trachMat);
            trachea.position.set(0, 1.4, 0);
            root.add(trachea);

            // Carina bifurcation into Left & Right main bronchi
            const rBronchCurve = new THREE.LineCurve3(new THREE.Vector3(0, 0.4, 0), new THREE.Vector3(-0.8, -0.2, 0));
            const lBronchCurve = new THREE.LineCurve3(new THREE.Vector3(0, 0.4, 0), new THREE.Vector3(0.8, -0.2, 0));
            root.add(new THREE.Mesh(new THREE.TubeGeometry(rBronchCurve, 12, 0.18, 10), trachMat));
            root.add(new THREE.Mesh(new THREE.TubeGeometry(lBronchCurve, 12, 0.18, 10), trachMat));

            // Lung Parenchyma Material
            const lungMat = new THREE.MeshPhysicalMaterial({
                color: PALETTE.lungTissue,
                roughness: 0.42,
                metalness: 0.05,
                clearcoat: 0.3,
                transmission: 0.15,
                transparent: true,
                opacity: 0.92
            });

            // Right Lung (3 Lobes - Superior, Middle, Inferior)
            const rLungGeo = new THREE.SphereGeometry(1.4, 28, 24);
            const rPos = rLungGeo.attributes.position;
            for (let i = 0; i < rPos.count; i++) {
                let x = rPos.getX(i);
                let y = rPos.getY(i);
                let z = rPos.getZ(i);
                y *= 1.8;
                x *= 0.95;
                if (y < -1.0) y *= 0.85; // basal diaphragm concavity
                rPos.setXYZ(i, x, y, z);
            }
            rLungGeo.computeVertexNormals();
            const rightLung = new THREE.Mesh(rLungGeo, lungMat);
            rightLung.position.set(-1.45, -0.4, 0);
            rightLung.rotation.z = -0.08;
            root.add(rightLung);

            // Left Lung (2 Lobes with cardiac notch indentation)
            const lLungGeo = new THREE.SphereGeometry(1.35, 28, 24);
            const lPos = lLungGeo.attributes.position;
            for (let i = 0; i < lPos.count; i++) {
                let x = lPos.getX(i);
                let y = lPos.getY(i);
                let z = lPos.getZ(i);
                y *= 1.8;
                x *= 0.9;
                // Cardiac notch on medial lower surface
                if (x < 0 && y < 0.2 && y > -1.0) {
                    x *= 0.6;
                    z *= 0.75;
                }
                lPos.setXYZ(i, x, y, z);
            }
            lLungGeo.computeVertexNormals();
            const leftLung = new THREE.Mesh(lLungGeo, lungMat);
            leftLung.position.set(1.45, -0.4, 0);
            leftLung.rotation.z = 0.08;
            root.add(leftLung);

            // Pneumonic Consolidation Highlight (Focal Laser Crimson Infiltrate Zone)
            const infGeo = new THREE.SphereGeometry(0.55, 16, 16);
            const infMat = new THREE.MeshStandardMaterial({
                color: PALETTE.laserCrimson,
                emissive: PALETTE.laserCrimson,
                emissiveIntensity: 0.35,
                roughness: 0.3
            });
            const infiltrate = new THREE.Mesh(infGeo, infMat);
            infiltrate.position.set(-1.5, -0.9, 0.7);
            root.add(infiltrate);

            this.organGroup.add(root);
            this.lungsRoot = root;

            this.addCallout(new THREE.Vector3(0, 2.0, 0.4), 'Trachea & Primary Bronchi');
            this.addCallout(new THREE.Vector3(-1.8, 0.6, 1.0), 'Right Superior Pulmonary Lobe');
            this.addCallout(new THREE.Vector3(1.8, 0.5, 1.0), 'Left Superior Lobe');
            this.addCallout(new THREE.Vector3(0.9, -0.6, 0.9), 'Cardiac Notch (Incisura)');
            this.addCallout(new THREE.Vector3(-1.5, -0.9, 1.1), 'Pneumonic Infiltrate Focus');
        }

        // ---------------------------------------------------------------------
        // 7. BREAST CANCER MODEL (Cellular & Ductal Architecture)
        // ---------------------------------------------------------------------
        buildBreastCancerModel() {
            const root = new THREE.Group();

            // Mammary Lobular Architecture
            const glandGeo = new THREE.SphereGeometry(1.6, 32, 28);
            const pos = glandGeo.attributes.position;
            for (let i = 0; i < pos.count; i++) {
                let x = pos.getX(i);
                let y = pos.getY(i);
                let z = pos.getZ(i);
                // Conical projection toward central areolar axis
                if (z > 0) {
                    z *= (1.0 + (1.6 - Math.hypot(x, y)) * 0.25);
                }
                pos.setXYZ(i, x, y, z);
            }
            glandGeo.computeVertexNormals();

            const glandMat = new THREE.MeshPhysicalMaterial({
                color: 0xE8A2AF,
                roughness: 0.38,
                metalness: 0.05,
                transmission: 0.4,
                transparent: true,
                opacity: 0.88
            });
            root.add(new THREE.Mesh(glandGeo, glandMat));

            // Radiating Lactiferous Ducts (Fine filament tree)
            const ducts = new THREE.Group();
            const ductMat = new THREE.MeshBasicMaterial({ color: PALETTE.softWhite });
            for (let a = 0; a < 8; a++) {
                const angle = (a / 8) * Math.PI * 2;
                const dPoints = [
                    new THREE.Vector3(0, 0, 1.9),
                    new THREE.Vector3(Math.cos(angle) * 0.6, Math.sin(angle) * 0.6, 1.3),
                    new THREE.Vector3(Math.cos(angle) * 1.2, Math.sin(angle) * 1.2, 0.5)
                ];
                const dCurve = new THREE.CatmullRomCurve3(dPoints);
                ducts.add(new THREE.Mesh(new THREE.TubeGeometry(dCurve, 16, 0.03, 6), ductMat));
            }
            root.add(ducts);

            // Morphological Lesion / Microcalcification Node (Laser Crimson Focus)
            const lesionGeo = new THREE.IcosahedronGeometry(0.4, 2);
            const lesionMat = new THREE.MeshStandardMaterial({
                color: PALETTE.laserCrimson,
                emissive: PALETTE.laserCrimson,
                emissiveIntensity: 0.45,
                roughness: 0.25
            });
            const lesion = new THREE.Mesh(lesionGeo, lesionMat);
            lesion.position.set(0.65, 0.45, 1.1);
            root.add(lesion);

            // Axillary Lymphatic Chain (Electric Blue drainage nodes)
            const lymphMat = new THREE.MeshBasicMaterial({ color: PALETTE.electricBlueLight });
            for (let i = 0; i < 4; i++) {
                const lymph = new THREE.Mesh(new THREE.SphereGeometry(0.12, 10, 10), lymphMat);
                lymph.position.set(-1.1 - i * 0.3, 0.8 + i * 0.35, 0.4 - i * 0.1);
                root.add(lymph);
            }

            this.organGroup.add(root);

            this.addCallout(new THREE.Vector3(0, 0, 2.1), 'Nipple-Areolar Complex');
            this.addCallout(new THREE.Vector3(0.65, 0.45, 1.3), 'Microcalcification / Lesion');
            this.addCallout(new THREE.Vector3(-0.6, -0.6, 1.4), 'Lactiferous Ductal Tree');
            this.addCallout(new THREE.Vector3(-1.4, 1.2, 0.5), 'Axillary Lymph Node Chain');
        }

        // ---------------------------------------------------------------------
        // 8. MALARIA RBC MODEL (Biconcave Erythrocyte + Trophozoite)
        // ---------------------------------------------------------------------
        buildMalariaRbcModel() {
            const root = new THREE.Group();

            // Biconcave Disc Geometry (Classic human erythrocyte)
            const rbcGeo = new THREE.CylinderGeometry(2.0, 2.0, 0.75, 48, 16);
            const pos = rbcGeo.attributes.position;
            for (let i = 0; i < pos.count; i++) {
                let x = pos.getX(i);
                let y = pos.getY(i);
                let z = pos.getZ(i);

                const r = Math.hypot(x, z);
                // Central pallor indentation (dimple)
                if (r < 1.4) {
                    const dimple = (1.4 - r) * 0.35;
                    if (y > 0) y -= dimple;
                    else y += dimple;
                }
                // Rounded torus edge
                if (r > 1.6) {
                    y *= (1.0 - (r - 1.6) * 1.2);
                }
                pos.setXYZ(i, x, y, z);
            }
            rbcGeo.computeVertexNormals();

            const rbcMat = new THREE.MeshPhysicalMaterial({
                color: PALETTE.erythrocyte,
                roughness: 0.28,
                metalness: 0.08,
                clearcoat: 0.55,
                clearcoatRoughness: 0.22
            });
            const rbcMesh = new THREE.Mesh(rbcGeo, rbcMat);
            root.add(rbcMesh);

            // Intracellular Plasmodium Ring-Stage Trophozoite (Ring + Dot)
            const ringGeo = new THREE.TorusGeometry(0.38, 0.06, 12, 24);
            const ringMat = new THREE.MeshBasicMaterial({ color: PALETTE.electricBlueLight });
            const ringMesh = new THREE.Mesh(ringGeo, ringMat);
            ringMesh.rotateX(Math.PI / 2);
            ringMesh.position.set(0.4, 0.32, 0.3);
            root.add(ringMesh);

            // Trophozoite Chromatin Dot (Ruby-crimson nucleus)
            const dotGeo = new THREE.SphereGeometry(0.1, 12, 12);
            const dotMat = new THREE.MeshBasicMaterial({ color: PALETTE.laserCrimsonLight });
            const dotMesh = new THREE.Mesh(dotGeo, dotMat);
            dotMesh.position.set(0.68, 0.36, 0.3);
            root.add(dotMesh);

            // Orbiting Hemozoin pigment crystals
            const hemoMat = new THREE.MeshStandardMaterial({ color: 0x3D241E, roughness: 0.3 });
            for (let i = 0; i < 6; i++) {
                const hMesh = new THREE.Mesh(new THREE.DodecahedronGeometry(0.06), hemoMat);
                hMesh.position.set(0.3 + (Math.random() - 0.5) * 0.4, 0.32, 0.2 + (Math.random() - 0.5) * 0.4);
                root.add(hMesh);
            }

            this.organGroup.add(root);

            this.addCallout(new THREE.Vector3(0, 0.35, 0), 'Biconcave Erythrocyte Pallor');
            this.addCallout(new THREE.Vector3(0.5, 0.4, 0.3), 'Plasmodium Ring Trophozoite');
            this.addCallout(new THREE.Vector3(0.7, 0.45, 0.3), 'Chromatin Nucleus');
            this.addCallout(new THREE.Vector3(1.7, 0.2, 0.8), 'Erythrocyte Lipid Bilayer');
        }

        // ---------------------------------------------------------------------
        // 9. ARRHYTHMIA MODEL (Electrophysiological Heart + ECG Ribbon Orbit)
        // ---------------------------------------------------------------------
        buildArrhythmiaModel() {
            // Base heart
            this.buildHeartModel();

            // 3D Orbital ECG Waveform Ribbon wrapping around heart
            const ecgPoints = [];
            const segments = 120;
            for (let i = 0; i <= segments; i++) {
                const theta = (i / segments) * Math.PI * 2;
                const radius = 2.4 + Math.sin(theta * 3) * 0.2;
                let y = Math.cos(theta) * 0.6;

                // Simulate QRS spike in specific angular sectors
                if (i >= 30 && i <= 38) {
                    const local = (i - 30) / 8;
                    if (local < 0.25) y -= 0.3; // Q-wave
                    else if (local < 0.6) y += 1.4; // R-peak
                    else y -= 0.5; // S-wave
                } else if (i >= 70 && i <= 78) {
                    const local = (i - 70) / 8;
                    if (local < 0.25) y -= 0.25;
                    else if (local < 0.6) y += 1.2;
                    else y -= 0.4;
                }

                ecgPoints.push(new THREE.Vector3(Math.cos(theta) * radius, y, Math.sin(theta) * radius));
            }
            const ecgCurve = new THREE.CatmullRomCurve3(ecgPoints);
            const ecgGeo = new THREE.TubeGeometry(ecgCurve, 120, 0.045, 8, true);
            const ecgMat = new THREE.MeshBasicMaterial({ color: PALETTE.electricBlueLight });
            const ecgMesh = new THREE.Mesh(ecgGeo, ecgMat);
            this.organGroup.add(ecgMesh);
            this.ecgRibbon = ecgMesh;

            // Cardiac Conduction Nodes
            const saNode = new THREE.Mesh(
                new THREE.SphereGeometry(0.14, 12, 12),
                new THREE.MeshBasicMaterial({ color: PALETTE.laserCrimsonLight })
            );
            saNode.position.set(1.0, 1.1, 0.4);
            this.organGroup.add(saNode);

            const avNode = new THREE.Mesh(
                new THREE.SphereGeometry(0.12, 12, 12),
                new THREE.MeshBasicMaterial({ color: PALETTE.electricBlue })
            );
            avNode.position.set(0.1, 0.2, 0.9);
            this.organGroup.add(avNode);

            this.addCallout(new THREE.Vector3(1.0, 1.2, 0.5), 'Sinoatrial (SA) Pacemaker Node');
            this.addCallout(new THREE.Vector3(0.1, 0.3, 1.0), 'Atrioventricular (AV) Node');
            this.addCallout(new THREE.Vector3(-1.8, 0.8, 1.6), 'Electrophysiological Wavefront');
        }

        // ---------------------------------------------------------------------
        // 10. RETINOPATHY MODEL (3D Eye Globe + Retinal Vascular Fundus)
        // ---------------------------------------------------------------------
        buildRetinopathyEyeModel() {
            const root = new THREE.Group();

            // Sclera Globe
            const scleraGeo = new THREE.SphereGeometry(1.8, 32, 28);
            const scleraMat = new THREE.MeshPhysicalMaterial({
                color: PALETTE.softWhite,
                roughness: 0.15,
                metalness: 0.05,
                clearcoat: 0.8
            });
            const sclera = new THREE.Mesh(scleraGeo, scleraMat);
            root.add(sclera);

            // Anterior Transparent Cornea Dome
            const corneaGeo = new THREE.SphereGeometry(0.9, 24, 20);
            const corneaMat = new THREE.MeshPhysicalMaterial({
                color: 0xCCE3FF,
                roughness: 0.05,
                transmission: 0.95,
                transparent: true,
                opacity: 0.6
            });
            const cornea = new THREE.Mesh(corneaGeo, corneaMat);
            cornea.position.set(0, 0, 1.4);
            root.add(cornea);

            // Iris & Pupil (Electric Blue Iris)
            const irisGeo = new THREE.RingGeometry(0.35, 0.8, 32);
            const irisMat = new THREE.MeshStandardMaterial({
                color: PALETTE.electricBlue,
                roughness: 0.3,
                side: THREE.DoubleSide
            });
            const iris = new THREE.Mesh(irisGeo, irisMat);
            iris.position.set(0, 0, 1.45);
            root.add(iris);

            // Pupil Aperture (Deep Black)
            const pupilGeo = new THREE.CircleGeometry(0.35, 32);
            const pupilMat = new THREE.MeshBasicMaterial({ color: 0x000000 });
            const pupil = new THREE.Mesh(pupilGeo, pupilMat);
            pupil.position.set(0, 0, 1.46);
            root.add(pupil);

            // Posterior Optic Nerve Trunk
            const onCurve = new THREE.LineCurve3(
                new THREE.Vector3(0, 0, -1.8),
                new THREE.Vector3(0.2, -0.3, -2.8)
            );
            const onGeo = new THREE.TubeGeometry(onCurve, 12, 0.35, 12);
            const onMat = new THREE.MeshStandardMaterial({ color: 0xD8C4A6, roughness: 0.4 });
            root.add(new THREE.Mesh(onGeo, onMat));

            this.organGroup.add(root);

            this.addCallout(new THREE.Vector3(0, 0, 1.6), 'Cornea & Pupil Aperture');
            this.addCallout(new THREE.Vector3(0.6, 0.6, 1.5), 'Iris Stroma');
            this.addCallout(new THREE.Vector3(1.4, 0.4, 0.8), 'Scleral Shell');
            this.addCallout(new THREE.Vector3(0.2, -0.3, -2.6), 'Optic Nerve (Cranial Nerve II)');
        }

        // ---------------------------------------------------------------------
        // Callout Pins & Labels
        // ---------------------------------------------------------------------
        addCallout(position, labelText) {
            if (!this.showCallouts) return;

            const marker = document.createElement('div');
            marker.className = 'anatomical-callout-node';

            const label = document.createElement('span');
            label.className = 'anatomical-callout-label';
            label.textContent = labelText;
            marker.appendChild(label);

            this.calloutOverlay.appendChild(marker);
            this.callouts.push({
                element: marker,
                position: position.clone()
            });
        }

        updateCalloutPositions() {
            if (!this.camera || !this.callouts.length) return;

            const widthHalf = this.container.clientWidth / 2;
            const heightHalf = this.container.clientHeight / 2;

            this.callouts.forEach(c => {
                const worldPos = c.position.clone();
                this.organGroup.localToWorld(worldPos);

                // Project to screen space
                const screenPos = worldPos.clone().project(this.camera);

                // Check if facing camera
                if (screenPos.z < 1.0) {
                    const x = (screenPos.x * widthHalf) + widthHalf;
                    const y = -(screenPos.y * heightHalf) + heightHalf;
                    c.element.style.transform = `translate(${x}px, ${y}px)`;
                    c.element.style.display = 'block';
                } else {
                    c.element.style.display = 'none';
                }
            });
        }

        // ---------------------------------------------------------------------
        // Interactive Controls (Mouse & Touch)
        // ---------------------------------------------------------------------
        bindEvents() {
            const el = this.canvas;

            const onPointerDown = (clientX, clientY) => {
                this.isDragging = true;
                this.previousMousePosition = { x: clientX, y: clientY };
            };

            const onPointerMove = (clientX, clientY) => {
                if (!this.isDragging) return;

                const deltaX = clientX - this.previousMousePosition.x;
                const deltaY = clientY - this.previousMousePosition.y;

                this.targetRotation.y += deltaX * 0.008;
                this.targetRotation.x += deltaY * 0.008;

                // Clamp X tilt
                this.targetRotation.x = Math.max(-0.6, Math.min(0.6, this.targetRotation.x));

                this.previousMousePosition = { x: clientX, y: clientY };
            };

            const onPointerUp = () => {
                this.isDragging = false;
            };

            // Mouse
            el.addEventListener('mousedown', (e) => onPointerDown(e.clientX, e.clientY));
            window.addEventListener('mousemove', (e) => onPointerMove(e.clientX, e.clientY));
            window.addEventListener('mouseup', onPointerUp);

            // Touch
            el.addEventListener('touchstart', (e) => {
                if (e.touches.length === 1) {
                    onPointerDown(e.touches[0].clientX, e.touches[0].clientY);
                }
            }, { passive: true });

            window.addEventListener('touchmove', (e) => {
                if (e.touches.length === 1) {
                    onPointerMove(e.touches[0].clientX, e.touches[0].clientY);
                }
            }, { passive: true });

            window.addEventListener('touchend', onPointerUp);

            // Mouse hover camera parallax (Effect 13: 3D Camera Movement)
            this.cameraTarget = { x: 0, y: 0 };
            el.addEventListener('mousemove', (e) => {
                if (this.isDragging || this.isReducedMotion) return;
                const r = el.getBoundingClientRect();
                if (!r.width || !r.height) return;
                this.cameraTarget.x = (((e.clientX - r.left) / r.width) - 0.5) * 0.85;
                this.cameraTarget.y = -(((e.clientY - r.top) / r.height) - 0.5) * 0.55;
            }, { passive: true });
            el.addEventListener('mouseleave', () => {
                this.cameraTarget.x = 0;
                this.cameraTarget.y = 0;
            });

            // Wheel zoom
            el.addEventListener('wheel', (e) => {
                e.preventDefault();
                this.zoomLevel += (e.deltaY * -0.001);
                this.zoomLevel = Math.max(0.7, Math.min(1.5, this.zoomLevel));
                this.camera.position.z = 7.5 / this.zoomLevel;
            }, { passive: false });

            // Window resize
            this.resizeHandler = this.onResize.bind(this);
            window.addEventListener('resize', this.resizeHandler);

            // Pause rendering when browser tab is inactive
            this.isTabHidden = document.hidden;
            this.visibilityHandler = () => {
                this.isTabHidden = document.hidden;
                if (!this.isTabHidden && this.isVisible && !this.isLoopRunning) {
                    this.animate();
                }
            };
            document.addEventListener('visibilitychange', this.visibilityHandler);
        }

        onResize() {
            if (!this.container || !this.renderer || !this.camera) return;
            const w = this.container.clientWidth;
            const h = this.container.clientHeight;
            if (w === 0 || h === 0) return;

            this.camera.aspect = w / h;
            this.camera.updateProjectionMatrix();
            this.renderer.setSize(w, h);
        }

        setupVisibilityObserver() {
            if (!('IntersectionObserver' in window)) return;

            this.observer = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    const wasVisible = this.isVisible;
                    this.isVisible = entry.isIntersecting;
                    if (this.isVisible && !wasVisible && !this.isLoopRunning) {
                        this.animate();
                    }
                });
            }, { threshold: 0.05 });

            this.observer.observe(this.container);
        }

        // ---------------------------------------------------------------------
        // Animation Loop (P1-11: RAF throttled when offscreen or tab hidden)
        // ---------------------------------------------------------------------
        animate() {
            if (!this.isVisible || this.isTabHidden) {
                this.isLoopRunning = false;
                return; // Cease RAF loop entirely while offscreen or hidden
            }

            this.isLoopRunning = true;
            this.animationFrameId = requestAnimationFrame(this.animate);

            const delta = this.clock.getDelta();
            const elapsed = this.clock.getElapsedTime();

            // Smooth rotation inertia
            if (this.autoRotate && !this.isDragging) {
                this.targetRotation.y += (this.autoRotateSpeed * delta);
            }

            this.currentRotation.x += (this.targetRotation.x - this.currentRotation.x) * 0.1;
            this.currentRotation.y += (this.targetRotation.y - this.currentRotation.y) * 0.1;

            if (this.organGroup) {
                this.organGroup.rotation.x = this.currentRotation.x;
                this.organGroup.rotation.y = this.currentRotation.y;
                if (!this.isReducedMotion) {
                    this.organGroup.position.y = Math.sin(elapsed * 1.1) * 0.085;
                    this.organGroup.position.z = Math.cos(elapsed * 0.85) * 0.05;
                    if (!this.isDragging) {
                        this.organGroup.rotation.z = Math.sin(elapsed * 0.65) * 0.03;
                    }
                }
            }

            // Cardiac Systole / Diastole Pulsing rhythm
            if (this.heartRoot && !this.isReducedMotion) {
                // Heart beat double pulse: lup-dup
                const cycle = (elapsed * (this.pulseRate / 60) * Math.PI * 2) % (Math.PI * 2);
                let scale = 1.0;
                if (cycle < 0.4) {
                    scale = 1.0 + Math.sin(cycle / 0.4 * Math.PI) * 0.05;
                } else if (cycle > 0.6 && cycle < 1.0) {
                    scale = 1.0 + Math.sin((cycle - 0.6) / 0.4 * Math.PI) * 0.03;
                }
                this.heartRoot.scale.set(scale, scale, scale);
            }

            // Respiratory breathing cycle for lungs
            if (this.lungsRoot && !this.isReducedMotion) {
                const breath = 1.0 + Math.sin(elapsed * 1.5) * 0.04;
                this.lungsRoot.scale.set(breath, breath, breath);
            }

            // Arrhythmia ribbon spin
            if (this.ecgRibbon && !this.isReducedMotion) {
                this.ecgRibbon.rotation.y += (delta * 0.8);
            }

            // Effect 13 & 21: Smooth 3D Camera Movement + Physiological Rim/Internal Light Pulse
            if (this.camera && this.cameraTarget && !this.isReducedMotion) {
                this.camera.position.x += (this.cameraTarget.x - this.camera.position.x) * 0.06;
                this.camera.position.y += (this.cameraTarget.y - this.camera.position.y) * 0.06;
                this.camera.lookAt(0, 0, 0);
            }
            if (this.internalGlow && !this.isReducedMotion) {
                this.internalGlow.intensity = 1.35 + Math.sin(elapsed * 2.1) * 0.35;
            }
            if (this.rimLight && !this.isReducedMotion) {
                this.rimLight.intensity = 2.1 + Math.cos(elapsed * 1.4) * 0.25;
            }

            // Render
            this.renderer.render(this.scene, this.camera);

            // Update 2D screen positions of callout labels
            this.updateCalloutPositions();
        }

        renderStaticFallback() {
            this.container.innerHTML = `
                <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; height:100%; color:var(--chrome-silver); text-align:center; padding:1.5rem;">
                    <img src="/static/images/disease_icons/${this.organType}.jpg" alt="${this.organType}" style="max-height:220px; border-radius:18px; border:1px solid var(--chrome-12); margin-bottom:1rem; box-shadow:0 8px 30px rgba(0,0,0,0.6);" onerror="this.src='/static/images/anatomy/hero_heart_glow_3d.jpg'">
                    <span style="font-family:var(--font-mono); font-size:0.8rem; text-transform:uppercase; letter-spacing:0.05em; color:var(--electric-blue);">3D Anatomical Mode • ${this.organType.toUpperCase()}</span>
                </div>
            `;
        }

        destroy() {
            if (this.animationFrameId) {
                cancelAnimationFrame(this.animationFrameId);
            }
            if (this.observer) {
                this.observer.disconnect();
            }
            if (this.resizeObserver) {
                this.resizeObserver.disconnect();
            }
            window.removeEventListener('resize', this.resizeHandler);
            if (this.visibilityHandler) {
                document.removeEventListener('visibilitychange', this.visibilityHandler);
            }
            if (this.renderer) {
                this.renderer.dispose();
            }
        }
    }

    /**
     * Global Auto-Initializer (P1-10: Lazy-loads WebGL contexts to prevent browser exhaustion)
     * Scans for any elements with [data-anatomy-organ]
     */
    function initAllAnatomicalViewers() {
        const containers = document.querySelectorAll('[data-anatomy-organ]');
        if (!containers.length) return;

        function loadViewer(container) {
            if (!container.dataset.anatomyInitialized) {
                container.dataset.anatomyInitialized = 'true';
                const organ = container.dataset.anatomyOrgan;
                const viewer = new AnatomicalViewer(container, { organ: organ });
                window.MediNovaAnatomy[container.id || `viewer_${organ}`] = viewer;
            }
        }

        if (!('IntersectionObserver' in window)) {
            containers.forEach(loadViewer);
            return;
        }

        const lazyObserver = new IntersectionObserver((entries, obs) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    obs.unobserve(entry.target);
                    loadViewer(entry.target);
                }
            });
        }, { rootMargin: '250px 0px 250px 0px' });

        containers.forEach(container => {
            if (!container.dataset.anatomyInitialized) {
                lazyObserver.observe(container);
            }
        });
    }

    // Export to global scope
    window.MediNovaAnatomy.Viewer = AnatomicalViewer;
    window.MediNovaAnatomy.init = initAllAnatomicalViewers;

    // Auto-boot on DOM ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initAllAnatomicalViewers);
    } else {
        initAllAnatomicalViewers();
    }
    window.addEventListener('load', initAllAnatomicalViewers);
})();
