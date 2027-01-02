// Model coordinates and travel in mm, matching hardware/housing/housing.py.
import * as THREE from "./three.module.min.js";

const lift = [-28, 0, 22, 52, 74];
const colors = [0x353e4a, 0x17714d, 0x376ec2, 0xe1e4e7, 0xff8021, 0x272c38, 0xb7b9bb];

async function loadMeshes() {
  const response = await fetch("/assembly.bin");
  if (!response.ok) throw new Error("Model unavailable");
  const bytes = await new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  const data = new DataView(bytes);
  if (data.getUint32(0) !== 0x57494f31) throw new Error("Unsupported assembly");
  let at = 4;
  const parts = [];
  while (at < bytes.byteLength) {
    const layer = data.getUint8(at), material = data.getUint8(at + 1);
    const count = data.getUint32(at + 2, true), length = data.getUint32(at + 6, true);
    at += 10;
    const points = Float32Array.from(new Int16Array(bytes, at, count * 3), x => x / 200);
    at += count * 6;
    const Index = count < 65536 ? Uint16Array : Uint32Array;
    const size = length * Index.BYTES_PER_ELEMENT;
    const indices = new Index(bytes.slice(at, at + size));
    at += size;
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(points, 3));
    geometry.setIndex(new THREE.BufferAttribute(indices, 1));
    geometry.computeBoundingBox();
    const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({
      color: colors[material], flatShading: true, roughness: material === 6 ? .38 : .78,
      metalness: material === 6 ? .55 : 0
    }));
    mesh.castShadow = mesh.receiveShadow = true;
    parts.push({mesh, lift: lift[layer]});
  }
  return parts;
}

export async function createViewer(canvas, onLost, onSlide) {
  const gl = canvas.getContext("webgl2", {alpha:true, antialias:true});
  if (!gl) throw new Error("WebGL unavailable");
  const parts = await loadMeshes();
  const renderer = new THREE.WebGLRenderer({canvas, context:gl, alpha:true, antialias:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-100, 100, 100, -100, 1, 700);
  camera.up.set(0, 0, 1);
  parts.forEach(({mesh}) => scene.add(mesh));
  const sky = new THREE.HemisphereLight(0xf3f7ff, 0xc8d2e3, 1.55);
  sky.position.set(0, 0, 1);
  const key = new THREE.DirectionalLight(0xfff6ea, 2.05);
  key.position.set(-100, -170, 250);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  Object.assign(key.shadow.camera, {left:-122, right:122, top:122, bottom:-122, near:40, far:520});
  key.shadow.camera.updateProjectionMatrix();
  key.shadow.normalBias = .1;
  key.shadow.bias = -.00015;
  key.shadow.radius = 2;
  const rim = new THREE.DirectionalLight(0xdceaff, 1.25);
  rim.position.set(140, 180, 115);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(360, 360), new THREE.ShadowMaterial({opacity:.09}));
  floor.receiveShadow = true;
  scene.add(sky, key, rim, floor);

  let yaw = .48, pitch = 0, spread = 0, frame = 0, drag;
  const tools = document.getElementById("model-tools");
  const range = document.getElementById("spread");
  const percent = document.getElementById("percent");
  const bounds = new THREE.Box3(), box = new THREE.Box3();
  const transform = new THREE.Matrix4();

  function draw() {
    if (canvas.hidden || !canvas.clientWidth || !canvas.clientHeight) return;
    const aspect = canvas.clientWidth / canvas.clientHeight;
    const elevation = THREE.MathUtils.clamp(.60 - spread * .22 + pitch, -1.45, 1.45);
    camera.position.set(Math.sin(yaw) * Math.cos(elevation), -Math.cos(yaw) * Math.cos(elevation),
                        Math.sin(elevation)).multiplyScalar(340);
    camera.lookAt(0, 0, 0);
    camera.updateMatrixWorld();
    // Fit projected assembly bounds even at steep viewing angles and phone sizes.
    bounds.makeEmpty();
    for (const {mesh, lift} of parts) {
      mesh.position.z = spread * lift;
      mesh.updateMatrix();
      transform.multiplyMatrices(camera.matrixWorldInverse, mesh.matrix);
      bounds.union(box.copy(mesh.geometry.boundingBox).applyMatrix4(transform));
    }
    const {min, max} = bounds;
    const cx = (max.x + min.x) / 2, cy = (max.y + min.y) / 2;
    const half = Math.max(max.y - min.y, (max.x - min.x) / aspect, 90) * .545;
    camera.left = cx - half * aspect;
    camera.right = cx + half * aspect;
    camera.top = cy + half;
    camera.bottom = cy - half;
    camera.updateProjectionMatrix();
    floor.position.z = -8.7 + spread * lift[0];
    floor.material.opacity = .09 * (1 - spread);
    renderer.render(scene, camera);
  }

  function resize() {
    if (!canvas.hidden && canvas.clientWidth && canvas.clientHeight) {
      renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
      draw();
    }
  }

  function rotate(x, y) {
    yaw -= x;
    const base = .60 - spread * .22;
    pitch = THREE.MathUtils.clamp(pitch + y, -1.45 - base, 1.45 - base);
    draw();
  }

  function reset() {
    yaw = .48;
    pitch = 0;
    draw();
  }

  canvas.addEventListener("pointerdown", event => {
    if (drag || event.button !== 0) return;
    canvas.setPointerCapture(event.pointerId);
    drag = event;
  });
  canvas.addEventListener("pointermove", event => {
    if (!drag || event.pointerId !== drag.pointerId) return;
    rotate((event.clientX - drag.clientX) * .011, (event.clientY - drag.clientY) * .011);
    drag = event;
  });
  canvas.addEventListener("lostpointercapture", () => { drag = null; });
  canvas.addEventListener("keydown", event => {
    const step = {ArrowLeft:[-.18, 0], ArrowRight:[.18, 0], ArrowUp:[0, .15], ArrowDown:[0, -.15]};
    if (Object.hasOwn(step, event.key)) rotate(...step[event.key]);
    else if (event.key === "Home") reset();
    else return;
    event.preventDefault();
  });
  document.getElementById("restore").onclick = reset;

  function separate(value) {
    spread = value;
    range.value = Math.round(value * 100);
    percent.value = range.value + "%";
    draw();
  }
  range.oninput = () => {
    cancelAnimationFrame(frame);
    separate(range.valueAsNumber / 100);
    onSlide(spread > 0 ? 1 : 0);
  };

  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  canvas.addEventListener("webglcontextlost", () => {
    cancelAnimationFrame(frame);
    observer.disconnect();
    onLost();
  }, {once:true});

  return target => {
    cancelAnimationFrame(frame);
    canvas.hidden = tools.hidden = target > 1;
    if (canvas.hidden) return;
    resize();
    const start = performance.now(), from = spread;
    if (target === from || matchMedia("(prefers-reduced-motion: reduce)").matches) return separate(target);
    function move(now) {
      const t = THREE.MathUtils.clamp((now - start) / 850, 0, 1);
      separate(from + (target - from) * t * t * (3 - 2 * t));
      if (t < 1) frame = requestAnimationFrame(move);
    }
    frame = requestAnimationFrame(move);
  };
}
