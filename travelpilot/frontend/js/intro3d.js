/**
 * TravelPilot 3D Intro Sequence (Three.js)
 * Sequence:
 *   1. Breeze Sea  -> 0.5s gap
 *   2. Jungle      -> 0.5s gap
 *   3. Safari      -> 0.5s gap
 *   4. Metro Life  -> 0.5s gap
 *   5. All 4 themes converge into a spinning 3D Circle
 *   6. Supernova Star Explosion -> smooth transition into the main website
 */
(function () {
  const THEMES = [
    {
      id: "sea",
      index: "01",
      title: "Breeze Sea",
      subtitle: "Shimmering coastlines & ocean horizons",
      accentHex: 0x38bdf8,
      secondaryHex: 0xf97316,
      bgHex: 0x06162e,
    },
    {
      id: "jungle",
      index: "02",
      title: "Jungle",
      subtitle: "Emerald canopies & firefly trails",
      accentHex: 0x10b981,
      secondaryHex: 0xfb923c,
      bgHex: 0x051b1e,
    },
    {
      id: "safari",
      index: "03",
      title: "Safari",
      subtitle: "Golden savannas & wild sunsets",
      accentHex: 0xf97316,
      secondaryHex: 0xfacc15,
      bgHex: 0x1e110a,
    },
    {
      id: "metro",
      index: "04",
      title: "Metro Life",
      subtitle: "Electric skylines & midnight dining",
      accentHex: 0xf97316,
      secondaryHex: 0xffffff,
      bgHex: 0x09152b,
    },
  ];

  // Timings in milliseconds (strict 500ms gap between the 4 scenes)
  const SCENE_ACTIVE_MS = 1250;
  const GAP_MS = 500;
  const CIRCLE_MS = 1700;
  const EXPLOSION_MS = 1250;

  let activeCleanup = null;

  function setOverlayText(kicker, title, subtitle, visible) {
    const box = document.getElementById("intro-caption");
    const kickerEl = document.getElementById("intro-kicker");
    const titleEl = document.getElementById("intro-title");
    const subEl = document.getElementById("intro-subtitle");
    if (!box || !kickerEl || !titleEl || !subEl) return;

    kickerEl.textContent = kicker;
    titleEl.textContent = title;
    subEl.textContent = subtitle;
    box.classList.toggle("is-visible", Boolean(visible));
  }

  function updateStepDots(activeIdx, phase) {
    const dots = document.querySelectorAll(".intro-dot");
    dots.forEach((dot, idx) => {
      dot.classList.remove("is-active", "is-done");
      if (phase === "circle" || phase === "explosion") {
        dot.classList.add("is-done");
      } else if (idx < activeIdx) {
        dot.classList.add("is-done");
      } else if (idx === activeIdx && phase === "scene") {
        dot.classList.add("is-active");
      }
    });
  }

  function buildBreezeSeaGroup(THREE) {
    const group = new THREE.Group();

    const waveGeo = new THREE.PlaneGeometry(24, 16, 44, 30);
    waveGeo.rotateX(-Math.PI / 2.2);
    const waveMat = new THREE.MeshStandardMaterial({
      color: 0x0ea5e9,
      emissive: 0x072540,
      wireframe: true,
      transparent: true,
      opacity: 0.9,
    });
    const waveMesh = new THREE.Mesh(waveGeo, waveMat);
    waveMesh.position.set(0, -1.6, 0);
    group.add(waveMesh);

    // Coastal orange sun
    const sun = new THREE.Mesh(
      new THREE.SphereGeometry(1.5, 32, 32),
      new THREE.MeshBasicMaterial({ color: 0xf97316 })
    );
    sun.position.set(0, 1.9, -7);
    group.add(sun);

    // Sea breeze particles
    const count = 260;
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      pos[i * 3] = (Math.random() - 0.5) * 18;
      pos[i * 3 + 1] = Math.random() * 4 - 0.8;
      pos[i * 3 + 2] = (Math.random() - 0.5) * 12;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    const breeze = new THREE.Points(
      pGeo,
      new THREE.PointsMaterial({ color: 0xe0f2fe, size: 0.08, transparent: true, opacity: 0.85 })
    );
    group.add(breeze);

    const basePositions = Float32Array.from(waveGeo.attributes.position.array);

    group.userData.animate = (t) => {
      const attr = waveGeo.attributes.position;
      for (let i = 0; i < attr.count; i++) {
        const bx = basePositions[i * 3];
        const by = basePositions[i * 3 + 1];
        const bz = basePositions[i * 3 + 2];
        const lift = Math.sin(bx * 0.65 + t * 3.5) * 0.35 + Math.cos(bz * 0.7 + t * 2.7) * 0.25;
        attr.setXYZ(i, bx, by + lift, bz);
      }
      attr.needsUpdate = true;
      breeze.position.x = Math.sin(t * 1.4) * 1.1;
      sun.scale.setScalar(1 + Math.sin(t * 2.2) * 0.04);
    };

    return group;
  }

  function buildJungleGroup(THREE) {
    const group = new THREE.Group();

    const ground = new THREE.Mesh(
      new THREE.CircleGeometry(10, 32),
      new THREE.MeshStandardMaterial({ color: 0x064e3b, roughness: 0.9 })
    );
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -2.1;
    group.add(ground);

    const treeMat = new THREE.MeshStandardMaterial({ color: 0x10b981, flatShading: true });
    const darkTreeMat = new THREE.MeshStandardMaterial({ color: 0x047857, flatShading: true });
    const trunkMat = new THREE.MeshStandardMaterial({ color: 0x451a03 });

    const trees = [];
    for (let i = 0; i < 22; i++) {
      const tree = new THREE.Group();
      const angle = (i / 22) * Math.PI * 2;
      const radius = 2.4 + (i % 4) * 1.45;
      const h = 1.6 + (i % 3) * 0.7;

      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.16, h * 0.6, 6), trunkMat);
      trunk.position.y = -1.7;
      tree.add(trunk);

      const canopy1 = new THREE.Mesh(new THREE.ConeGeometry(0.85, h, 7), i % 2 === 0 ? treeMat : darkTreeMat);
      canopy1.position.y = -0.9;
      tree.add(canopy1);

      const canopy2 = new THREE.Mesh(new THREE.ConeGeometry(0.6, h * 0.75, 7), treeMat);
      canopy2.position.y = -0.2;
      tree.add(canopy2);

      tree.position.set(Math.cos(angle) * radius, 0, Math.sin(angle) * radius - 1.5);
      group.add(tree);
      trees.push(tree);
    }

    // Orange & warm fireflies
    const count = 200;
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      pos[i * 3] = (Math.random() - 0.5) * 12;
      pos[i * 3 + 1] = (Math.random() - 0.2) * 5 - 1;
      pos[i * 3 + 2] = (Math.random() - 0.5) * 10;
    }
    const fGeo = new THREE.BufferGeometry();
    fGeo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    const fireflies = new THREE.Points(
      fGeo,
      new THREE.PointsMaterial({ color: 0xfb923c, size: 0.11, transparent: true, opacity: 0.95 })
    );
    group.add(fireflies);

    group.userData.animate = (t) => {
      trees.forEach((tr, idx) => {
        tr.rotation.z = Math.sin(t * 1.8 + idx) * 0.04;
      });
      fireflies.rotation.y = t * 0.25;
      fireflies.position.y = Math.sin(t * 2) * 0.2;
    };

    return group;
  }

  function buildSafariGroup(THREE) {
    const group = new THREE.Group();

    const duneGeo = new THREE.PlaneGeometry(24, 16, 28, 18);
    duneGeo.rotateX(-Math.PI / 2.15);
    const posAttr = duneGeo.attributes.position;
    for (let i = 0; i < posAttr.count; i++) {
      const x = posAttr.getX(i);
      const z = posAttr.getZ(i);
      posAttr.setY(i, Math.sin(x * 0.35) * 0.5 + Math.cos(z * 0.4) * 0.35);
    }
    duneGeo.computeVertexNormals();

    const dunes = new THREE.Mesh(
      duneGeo,
      new THREE.MeshStandardMaterial({ color: 0xd97706, roughness: 0.85, flatShading: true })
    );
    dunes.position.set(0, -1.9, -1);
    group.add(dunes);

    // Giant orange savanna sun
    const safariSun = new THREE.Mesh(
      new THREE.CircleGeometry(2.6, 48),
      new THREE.MeshBasicMaterial({ color: 0xf97316 })
    );
    safariSun.position.set(0, 1.3, -8.5);
    group.add(safariSun);

    // Stylized acacia trees
    const acaciaMat = new THREE.MeshBasicMaterial({ color: 0x1c0f07 });
    [
      [-3.4, -1.2, -3.5, 1.1],
      [3.8, -1.3, -4.5, 0.9],
      [0.4, -1.5, -5.8, 0.75],
    ].forEach(([x, y, z, scale]) => {
      const acacia = new THREE.Group();
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.14, 1.6, 6), acaciaMat);
      trunk.position.y = 0.7;
      acacia.add(trunk);

      const crown = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 0.4, 0.35, 10), acaciaMat);
      crown.position.y = 1.55;
      acacia.add(crown);

      acacia.position.set(x, y, z);
      acacia.scale.setScalar(scale);
      group.add(acacia);
    });

    // Golden dust motes
    const dCount = 240;
    const dPos = new Float32Array(dCount * 3);
    for (let i = 0; i < dCount; i++) {
      dPos[i * 3] = (Math.random() - 0.5) * 16;
      dPos[i * 3 + 1] = Math.random() * 4.5 - 1.5;
      dPos[i * 3 + 2] = (Math.random() - 0.5) * 10;
    }
    const dGeo = new THREE.BufferGeometry();
    dGeo.setAttribute("position", new THREE.BufferAttribute(dPos, 3));
    const dust = new THREE.Points(
      dGeo,
      new THREE.PointsMaterial({ color: 0xfef08a, size: 0.08, transparent: true, opacity: 0.8 })
    );
    group.add(dust);

    group.userData.animate = (t) => {
      safariSun.scale.setScalar(1 + Math.sin(t * 2.0) * 0.035);
      dust.position.x = Math.sin(t * 0.8) * 1.4;
      group.rotation.y = Math.sin(t * 0.5) * 0.08;
    };

    return group;
  }

  function buildMetroGroup(THREE) {
    const group = new THREE.Group();

    const cityMat = new THREE.MeshStandardMaterial({
      color: 0x0f274d,
      metalness: 0.55,
      roughness: 0.35,
    });
    const orangeWin = new THREE.MeshBasicMaterial({ color: 0xf97316 });
    const whiteWin = new THREE.MeshBasicMaterial({ color: 0xffffff });

    const buildings = [];
    for (let i = 0; i < 26; i++) {
      const w = 0.6 + (i % 3) * 0.25;
      const h = 1.6 + ((i * 7) % 5) * 0.9;
      const d = 0.6 + (i % 2) * 0.25;
      const x = ((i % 13) - 6) * 1.15;
      const z = i < 13 ? -3.5 : -5.8;

      const tower = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), cityMat);
      tower.position.set(x, h / 2 - 2.3, z);
      group.add(tower);

      const beacon = new THREE.Mesh(
        new THREE.BoxGeometry(w * 0.82, 0.08, d * 0.82),
        i % 2 === 0 ? orangeWin : whiteWin
      );
      beacon.position.set(x, h - 2.28, z);
      group.add(beacon);

      const strip = new THREE.Mesh(
        new THREE.BoxGeometry(0.08, h * 0.7, 0.08),
        i % 3 === 0 ? whiteWin : orangeWin
      );
      strip.position.set(x, h / 2 - 2.3, z + d / 2 + 0.02);
      group.add(strip);
      buildings.push(beacon);
    }

    // Traffic light streaks
    const streakCount = 180;
    const sPos = new Float32Array(streakCount * 3);
    for (let i = 0; i < streakCount; i++) {
      sPos[i * 3] = (Math.random() - 0.5) * 16;
      sPos[i * 3 + 1] = -2.1 + Math.random() * 0.4;
      sPos[i * 3 + 2] = -2.2 + (Math.random() - 0.5) * 3.0;
    }
    const sGeo = new THREE.BufferGeometry();
    sGeo.setAttribute("position", new THREE.BufferAttribute(sPos, 3));
    const streaks = new THREE.Points(
      sGeo,
      new THREE.PointsMaterial({ color: 0xf97316, size: 0.1, transparent: true, opacity: 0.9 })
    );
    group.add(streaks);

    group.userData.animate = (t) => {
      streaks.position.x = ((t * 5) % 8) - 4;
      buildings.forEach((b, idx) => {
        b.visible = Math.sin(t * 6 + idx) > -0.65;
      });
      group.rotation.y = Math.sin(t * 0.7) * 0.1;
    };

    return group;
  }

  function buildCircleGroup(THREE) {
    const group = new THREE.Group();

    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(2.6, 0.06, 16, 100),
      new THREE.MeshBasicMaterial({ color: 0xf97316, transparent: true, opacity: 0.92 })
    );
    group.add(ring);

    const outerRing = new THREE.Mesh(
      new THREE.TorusGeometry(2.95, 0.025, 12, 100),
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.55 })
    );
    group.add(outerRing);

    const orbs = [];
    const orbColors = [0x38bdf8, 0x10b981, 0xf97316, 0xffffff];
    for (let i = 0; i < 4; i++) {
      const orbGroup = new THREE.Group();
      const sphere = new THREE.Mesh(
        new THREE.IcosahedronGeometry(0.42, 2),
        new THREE.MeshStandardMaterial({
          color: orbColors[i],
          emissive: orbColors[i],
          emissiveIntensity: 0.55,
          roughness: 0.25,
        })
      );
      const halo = new THREE.Mesh(
        new THREE.TorusGeometry(0.62, 0.03, 12, 40),
        new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.7 })
      );
      orbGroup.add(sphere, halo);
      group.add(orbGroup);
      orbs.push(orbGroup);
    }

    const core = new THREE.Mesh(
      new THREE.SphereGeometry(0.35, 24, 24),
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.95 })
    );
    group.add(core);

    group.userData.animate = (t, progress) => {
      const easeIn = Math.min(1, progress * 1.35);
      const collapse = progress > 0.74 ? (progress - 0.74) / 0.26 : 0;
      const radius = (4.6 - 2.0 * easeIn) * (1 - collapse * 0.92);
      const speed = 1.6 + progress * 6.5;

      orbs.forEach((orb, idx) => {
        const angle = (idx / 4) * Math.PI * 2 + t * speed;
        orb.position.set(Math.cos(angle) * radius, Math.sin(angle) * radius, 0);
        orb.rotation.x = t * 2;
        orb.rotation.y = t * 2.5;
        orb.scale.setScalar(1 - collapse * 0.45);
      });

      ring.scale.setScalar(Math.max(0.08, (radius / 2.6)));
      outerRing.scale.setScalar(Math.max(0.08, (radius / 2.6)));
      ring.rotation.z = t * 1.2;
      outerRing.rotation.z = -t * 0.9;
      core.scale.setScalar(0.5 + collapse * 3.4);
    };

    return group;
  }

  function buildStarExplosionGroup(THREE) {
    const group = new THREE.Group();
    const starCount = 2600;
    const positions = new Float32Array(starCount * 3);
    const velocities = new Float32Array(starCount * 3);
    const colors = new Float32Array(starCount * 3);

    const palette = [
      new THREE.Color(0xf97316), // Orange
      new THREE.Color(0xfb923c), // Warm Orange
      new THREE.Color(0xffffff), // White
      new THREE.Color(0x38bdf8), // Electric Blue
      new THREE.Color(0x0ea5e9), // Sky Blue
    ];

    for (let i = 0; i < starCount; i++) {
      positions[i * 3] = 0;
      positions[i * 3 + 1] = 0;
      positions[i * 3 + 2] = 0;

      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const speed = 2.5 + Math.pow(Math.random(), 0.7) * 18.0;

      velocities[i * 3] = Math.sin(phi) * Math.cos(theta) * speed;
      velocities[i * 3 + 1] = Math.sin(phi) * Math.sin(theta) * speed;
      velocities[i * 3 + 2] = Math.cos(phi) * speed;

      const c = palette[i % palette.length];
      colors[i * 3] = c.r;
      colors[i * 3 + 1] = c.g;
      colors[i * 3 + 2] = c.b;
    }

    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));

    const mat = new THREE.PointsMaterial({
      size: 0.16,
      vertexColors: true,
      transparent: true,
      opacity: 1,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const stars = new THREE.Points(geo, mat);
    group.add(stars);

    const flash = new THREE.Mesh(
      new THREE.SphereGeometry(0.9, 24, 24),
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 1 })
    );
    group.add(flash);

    group.userData.animate = (_t, progress) => {
      const posAttr = geo.attributes.position;
      const burst = Math.pow(progress, 0.78);
      for (let i = 0; i < starCount; i++) {
        posAttr.setXYZ(
          i,
          velocities[i * 3] * burst,
          velocities[i * 3 + 1] * burst,
          velocities[i * 3 + 2] * burst
        );
      }
      posAttr.needsUpdate = true;
      mat.opacity = Math.max(0, 1 - Math.max(0, (progress - 0.55) / 0.45));
      flash.scale.setScalar(1 + progress * 11);
      flash.material.opacity = Math.max(0, 1 - progress * 2.6);
    };

    return group;
  }

  function finishIntro() {
    const overlay = document.getElementById("intro-overlay");
    const appShell = document.getElementById("main-app");
    if (activeCleanup) {
      activeCleanup();
      activeCleanup = null;
    }
    if (appShell) {
      appShell.classList.add("is-ready");
    }
    if (overlay) {
      overlay.classList.add("is-exiting");
      window.setTimeout(() => {
        overlay.style.display = "none";
      }, 550);
    }
  }

  function startTravelPilotIntro() {
    const overlay = document.getElementById("intro-overlay");
    const container = document.getElementById("intro-canvas-wrap");
    const appShell = document.getElementById("main-app");

    if (!overlay || !container || typeof window.THREE === "undefined") {
      if (appShell) appShell.classList.add("is-ready");
      if (overlay) overlay.style.display = "none";
      return;
    }

    if (activeCleanup) {
      activeCleanup();
      activeCleanup = null;
    }

    overlay.style.display = "flex";
    overlay.classList.remove("is-exiting");
    if (appShell) appShell.classList.remove("is-ready");

    const THREE = window.THREE;
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    } catch (_err) {
      finishIntro();
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(window.innerWidth, window.innerHeight);
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x06162e);
    scene.fog = new THREE.FogExp2(0x06162e, 0.045);

    const camera = new THREE.PerspectiveCamera(58, window.innerWidth / window.innerHeight, 0.1, 100);
    camera.position.set(0, 0.6, 7.2);

    const ambient = new THREE.AmbientLight(0xffffff, 0.85);
    const keyLight = new THREE.PointLight(0xf97316, 2.2, 40);
    keyLight.position.set(4, 5, 6);
    const fillLight = new THREE.PointLight(0x38bdf8, 1.5, 40);
    fillLight.position.set(-5, 3, 4);
    scene.add(ambient, keyLight, fillLight);

    const groups = {
      sea: buildBreezeSeaGroup(THREE),
      jungle: buildJungleGroup(THREE),
      safari: buildSafariGroup(THREE),
      metro: buildMetroGroup(THREE),
      circle: buildCircleGroup(THREE),
      explosion: buildStarExplosionGroup(THREE),
    };

    Object.values(groups).forEach((g) => {
      g.visible = false;
      scene.add(g);
    });

    // Ambient starfield behind all chapters
    const bgCount = 350;
    const bgPos = new Float32Array(bgCount * 3);
    for (let i = 0; i < bgCount; i++) {
      bgPos[i * 3] = (Math.random() - 0.5) * 36;
      bgPos[i * 3 + 1] = (Math.random() - 0.5) * 24;
      bgPos[i * 3 + 2] = -12 - Math.random() * 14;
    }
    const bgGeo = new THREE.BufferGeometry();
    bgGeo.setAttribute("position", new THREE.BufferAttribute(bgPos, 3));
    const bgStars = new THREE.Points(
      bgGeo,
      new THREE.PointsMaterial({ color: 0xffffff, size: 0.06, transparent: true, opacity: 0.55 })
    );
    scene.add(bgStars);

    // Build deterministic timeline:
    // For each of the 4 scenes: SCENE_ACTIVE_MS, then GAP_MS (0.5s)
    // Then CIRCLE_MS, then EXPLOSION_MS
    const slots = [];
    let cursor = 0;
    THEMES.forEach((theme, idx) => {
      slots.push({ type: "scene", theme, idx, start: cursor, end: cursor + SCENE_ACTIVE_MS });
      cursor += SCENE_ACTIVE_MS;
      slots.push({ type: "gap", theme, idx, start: cursor, end: cursor + GAP_MS });
      cursor += GAP_MS;
    });
    slots.push({ type: "circle", start: cursor, end: cursor + CIRCLE_MS });
    cursor += CIRCLE_MS;
    slots.push({ type: "explosion", start: cursor, end: cursor + EXPLOSION_MS });
    const totalMs = cursor + EXPLOSION_MS;

    const startTime = performance.now();
    let rafId = 0;
    let lastSlotKey = "";

    function onResize() {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    }
    window.addEventListener("resize", onResize);

    function frame(now) {
      const elapsed = now - startTime;
      if (elapsed >= totalMs) {
        finishIntro();
        return;
      }

      const t = elapsed / 1000;
      const slot = slots.find((s) => elapsed >= s.start && elapsed < s.end) || slots[slots.length - 1];
      const progress = Math.min(1, Math.max(0, (elapsed - slot.start) / (slot.end - slot.start)));
      const slotKey = `${slot.type}_${slot.idx ?? ""}`;

      if (slotKey !== lastSlotKey) {
        lastSlotKey = slotKey;
        Object.values(groups).forEach((g) => {
          g.visible = false;
        });

        if (slot.type === "scene") {
          groups[slot.theme.id].visible = true;
          scene.background.setHex(slot.theme.bgHex);
          scene.fog.color.setHex(slot.theme.bgHex);
          setOverlayText(
            `${slot.theme.index} / 04`,
            slot.theme.title,
            slot.theme.subtitle,
            true
          );
          updateStepDots(slot.idx, "scene");
        } else if (slot.type === "gap") {
          // Explicit 0.5s visual pause / transition gap between chapters
          scene.background.setHex(0x061224);
          scene.fog.color.setHex(0x061224);
          setOverlayText("", "", "", false);
          updateStepDots(slot.idx, "gap");
        } else if (slot.type === "circle") {
          groups.circle.visible = true;
          scene.background.setHex(0x071630);
          scene.fog.color.setHex(0x071630);
          setOverlayText("ALL FOUR WORLDS", "Converging", "Sea · Jungle · Safari · Metro", true);
          updateStepDots(3, "circle");
        } else if (slot.type === "explosion") {
          groups.explosion.visible = true;
          scene.background.setHex(0x071630);
          scene.fog.color.setHex(0x071630);
          setOverlayText("TRAVELPILOT", "Igniting Your Journey", "", true);
          updateStepDots(3, "explosion");
        }
      }

      if (slot.type === "scene") {
        const activeGroup = groups[slot.theme.id];
        if (activeGroup.userData.animate) activeGroup.userData.animate(t, progress);
        camera.position.z = 7.3 - progress * 0.45;
      } else if (slot.type === "circle") {
        groups.circle.userData.animate(t, progress);
        camera.position.z = 7.0;
      } else if (slot.type === "explosion") {
        groups.explosion.userData.animate(t, progress);
        camera.position.z = 7.0 - progress * 1.4;
        if (progress > 0.72) {
          overlay.style.opacity = String(Math.max(0, 1 - (progress - 0.72) / 0.28));
        }
      }

      bgStars.rotation.z = t * 0.05;
      renderer.render(scene, camera);
      rafId = requestAnimationFrame(frame);
    }

    overlay.style.opacity = "1";
    rafId = requestAnimationFrame(frame);

    activeCleanup = () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
    };
  }

  window.TravelPilotIntro = {
    start: startTravelPilotIntro,
    skip: finishIntro,
  };
})();
