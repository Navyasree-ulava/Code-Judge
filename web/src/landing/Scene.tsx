import { Environment, Lightformer, RoundedBox } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, type RefObject } from "react";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import type { Theme } from "../theme";
import {
  bounce,
  COLORS,
  GLYPHS,
  KIND_COLOR,
  KIND_MARK,
  kindOf,
  PERIOD,
  ramp,
  roundAt,
  stepToX,
  TILE_COUNT,
  tileAt,
} from "./timeline";

const LOOKS = {
  light: {
    background: "#eef0f4",
    ambient: 0.5,
    sun: 2.3,
    studio: "#8f9cb8",
    reflections: 0.62,
    belt: "#f7f9fc",
    base: "#141b3a",
    glass: "vec3(0.16, 0.27, 0.62)",
    shine: "0.55",
    shadow: 0.34,
    glow: 0,
  },
  dark: {
    background: "#0e0e10",
    ambient: 0.35,
    sun: 2.0,
    studio: "#20222c",
    reflections: 0.8,
    belt: "#2a2b31",
    base: "#1d1f29",
    glass: "vec3(0.55, 0.64, 1.0)",
    shine: "0.16", // white reflections are much stronger against black
    shadow: 0.6,
    glow: 0.34, // the box lights up the floor around it
  },
};
type Look = (typeof LOOKS)[Theme];
const BELT_TOP = 0.3;
const REST_Y = BELT_TOP + 0.5;
const BOX = 3.3; // width of the glass box
const BOX_Y = BELT_TOP + BOX / 2;
const PIECES_PER_SIDE = 4; // 4 x 4 x 4 = 64 pieces, like our 64-process limit
const PIECE_COUNT = PIECES_PER_SIDE ** 3;

type Clock = RefObject<number>;

/** Camera position and target for each part of the page, blended while scrolling. */
const SHOTS = [
  { at: [9.8, 4.9, 6.4], look: [0, 1.35, 0], side: 0.21 }, // the whole machine
  { at: [0.4, 3.1, 5.6], look: [-5.2, 0.5, 0], side: 0.25 }, // the queue
  { at: [8.6, 3.0, 5.4], look: [0, 1.75, 0], side: 0.22 }, // the glass box
  { at: [13.4, 3.4, 3.9], look: [5.0, 0.6, 0], side: 0.25 }, // the verdicts
  { at: [8, 9, 13.5], look: [0, 4.9, 0], side: 0 }, // from above
].map((shot) => ({
  at: new THREE.Vector3(...shot.at),
  look: new THREE.Vector3(...shot.look),
  side: shot.side,
}));

function CameraRig({ still }: { still: boolean }) {
  const camera = useThree((state) => state.camera) as THREE.PerspectiveCamera;
  const invalidate = useThree((state) => state.invalidate);
  const view = useRef({ progress: -1, x: 0, y: 0 });
  const [at, look] = useMemo(() => [new THREE.Vector3(), new THREE.Vector3()], []);

  useEffect(() => {
    if (!still) return;
    const redraw = () => invalidate(); // with motion off, draw only when scrolling
    window.addEventListener("scroll", redraw, { passive: true });
    return () => window.removeEventListener("scroll", redraw);
  }, [still, invalidate]);

  useFrame(({ pointer, size }, delta) => {
    const scrollable = document.documentElement.scrollHeight - window.innerHeight;
    const target = (scrollable > 0 ? window.scrollY / scrollable : 0) * (SHOTS.length - 1);
    const v = view.current;
    if (still || v.progress < 0) v.progress = target;
    else v.progress = THREE.MathUtils.damp(v.progress, target, 4, delta);
    if (!still) {
      v.x = THREE.MathUtils.damp(v.x, pointer.x, 2.5, delta);
      v.y = THREE.MathUtils.damp(v.y, pointer.y, 2.5, delta);
    }

    const index = Math.min(Math.floor(v.progress), SHOTS.length - 2);
    const blend = ramp(v.progress - index, 0.1, 0.9);
    const [from, to] = [SHOTS[index], SHOTS[index + 1]];
    at.lerpVectors(from.at, to.at, blend);
    look.lerpVectors(from.look, to.look, blend);

    const tall = size.width < 860;
    if (tall) at.sub(look).multiplyScalar(1.75).add(look); // step back on phones
    camera.position.set(at.x + v.x * 0.7, at.y + v.y * 0.4, at.z);
    camera.lookAt(look);

    // Slide the picture away from the text: right on wide screens, down on phones.
    const side = THREE.MathUtils.lerp(from.side, to.side, blend);
    camera.setViewOffset(
      size.width,
      size.height,
      tall ? 0 : -side * size.width,
      tall ? -0.25 * size.height : 0,
      size.width,
      size.height,
    );
  });
  return null;
}

/** Draw text onto a small transparent picture that can be stuck on a tile. */
function makeLabel(text: string) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 256;
  const context = canvas.getContext("2d")!;
  context.fillStyle = "#ffffff";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.font = `700 ${text.length > 2 ? 84 : text.length === 2 ? 104 : 150}px "Martian Mono Variable", monospace`;
  context.fillText(text, 128, 136);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

function Tiles({ clock }: { clock: Clock }) {
  const tiles = useRef<(THREE.Group | null)[]>([]);
  const geometry = useMemo(() => new RoundedBoxGeometry(1, 1, 1, 6, 0.17), []);
  const labels = useMemo(
    () => new Map([...GLYPHS, ...Object.values(KIND_MARK)].map((text) => [text, makeLabel(text)])),
    [],
  );
  const parts = useMemo(
    () =>
      Array.from({ length: TILE_COUNT }, () => ({
        body: new THREE.MeshPhysicalMaterial({
          roughness: 0.32,
          clearcoat: 1,
          clearcoatRoughness: 0.18,
        }),
        label: new THREE.MeshBasicMaterial({ transparent: true, toneMapped: false }),
      })),
    [],
  );
  useEffect(
    () => () => {
      geometry.dispose();
      labels.forEach((label) => label.dispose());
      parts.forEach(({ body, label }) => (body.dispose(), label.dispose()));
    },
    [],
  );
  const colors = useMemo(
    () => ({ waiting: new THREE.Color(COLORS.waiting), done: new THREE.Color() }),
    [],
  );

  useFrame(() => {
    const now = roundAt(clock.current);
    for (let slot = 0; slot < TILE_COUNT; slot++) {
      const group = tiles.current[slot];
      if (!group) continue;
      const { tile, step } = tileAt(slot, now.round, now.move);
      const kind = kindOf(tile);
      const inBox = tile === now.round;
      const judged = tile < now.round ? 1 : inBox ? now.result : 0;

      // Each tile in the line starts a moment after the one before it.
      const hop = Math.sin(Math.PI * now.move) * 0.16;
      let y = REST_Y + hop;
      let spin = 0;
      let lean = 0;
      if (inBox) {
        const up = ramp(now.test, 0, 0.14) - ramp(now.test, 0.88, 1);
        y += up * (BOX_Y - REST_Y);
        if (kind === "timeout") spin = ramp(now.test, 0.05, 1) * Math.PI * 12;
        else if (kind !== "bomb") spin = ramp(now.test, 0.1, 0.9) * Math.PI * 2;
        if (kind === "wrong") lean = Math.sin(now.test * 60) * 0.12 * ramp(now.test, 0.55, 0.7) * up;
      }
      group.position.set(stepToX(step), y, 0);
      group.rotation.set(0, spin, lean);

      const edge = 1 - ramp(Math.abs(step), TILE_COUNT / 2 - 2, TILE_COUNT / 2 - 0.8);
      group.scale.setScalar(Math.max(edge, 0.0001));
      group.visible = edge > 0 && !(inBox && kind === "bomb" && isExploded(now.test));

      const { body, label } = parts[slot];
      body.color.lerpColors(colors.waiting, colors.done.set(KIND_COLOR[kind]), judged);
      const text = judged > 0.5 ? KIND_MARK[kind] : GLYPHS[((tile % GLYPHS.length) + GLYPHS.length) % GLYPHS.length];
      label.map = labels.get(text)!;
    }
  });

  return parts.map(({ body, label }, slot) => (
    <group key={slot} ref={(group) => void (tiles.current[slot] = group)}>
      <mesh geometry={geometry} material={body} castShadow receiveShadow />
      <mesh material={label} position={[0, 0, 0.504]}>
        <planeGeometry args={[0.86, 0.86]} />
      </mesh>
      <mesh material={label} position={[0.504, 0, 0]} rotation-y={Math.PI / 2}>
        <planeGeometry args={[0.86, 0.86]} />
      </mesh>
    </group>
  ));
}

const EXPLODE_AT = 0.18;
const REJOIN_AT = 0.86;
const isExploded = (test: number) => test > EXPLODE_AT && test < REJOIN_AT;

/** Hostile code: it bursts into 64 pieces, and none of them leave the glass. */
function Explosion({ clock }: { clock: Clock }) {
  const mesh = useRef<THREE.InstancedMesh>(null);
  const size = 1 / PIECES_PER_SIDE;
  const geometry = useMemo(() => new RoundedBoxGeometry(size, size, size, 3, 0.045), [size]);
  const pieces = useMemo(
    () =>
      Array.from({ length: PIECE_COUNT }, (_, index) => {
        const cell = (n: number) => (n - (PIECES_PER_SIDE - 1) / 2) * size;
        const home = new THREE.Vector3(
          cell(index % PIECES_PER_SIDE),
          cell(Math.floor(index / PIECES_PER_SIDE) % PIECES_PER_SIDE),
          cell(Math.floor(index / PIECES_PER_SIDE ** 2)),
        );
        const speed = home
          .clone()
          .normalize()
          .add(new THREE.Vector3().randomDirection().multiplyScalar(0.7))
          .multiplyScalar(3 + Math.random() * 5);
        const turn = new THREE.Vector3().randomDirection().multiplyScalar(3 + Math.random() * 6);
        return { home, speed, turn };
      }),
    [size],
  );
  const dummy = useMemo(() => new THREE.Object3D(), []);
  const color = useMemo(() => new THREE.Color(), []);
  const ends = useMemo(() => [new THREE.Color(COLORS.waiting), new THREE.Color(COLORS.bad)], []);
  useEffect(() => () => geometry.dispose(), [geometry]);

  useFrame(() => {
    if (!mesh.current) return;
    const { kind, test } = roundAt(clock.current);
    mesh.current.visible = kind === "bomb" && isExploded(test);
    if (!mesh.current.visible) return;

    const t = (test - EXPLODE_AT) / (REJOIN_AT - EXPLODE_AT);
    const flight = 2.6 * (1 - (1 - t) ** 2); // fast at first, then slowing down
    const loose = 1 - ramp(t, 0.68, 1); // 1 while flying, 0 when back together
    const wall = BOX / 2 - 0.24;
    pieces.forEach(({ home, speed, turn }, index) => {
      const fly = (axis: "x" | "y" | "z") =>
        THREE.MathUtils.lerp(home[axis], bounce(home[axis] + speed[axis] * flight, wall), loose);
      dummy.position.set(fly("x"), BOX_Y + fly("y"), fly("z"));
      dummy.rotation.set(turn.x * flight * loose, turn.y * flight * loose, turn.z * flight * loose);
      dummy.updateMatrix();
      mesh.current!.setMatrixAt(index, dummy.matrix);
      mesh.current!.setColorAt(index, color.lerpColors(ends[0], ends[1], ramp(t, 0, 0.12)));
    });
    mesh.current.instanceMatrix.needsUpdate = true;
    if (mesh.current.instanceColor) mesh.current.instanceColor.needsUpdate = true;
  });

  return (
    <instancedMesh ref={mesh} args={[geometry, undefined, PIECE_COUNT]} castShadow frustumCulled={false}>
      <meshPhysicalMaterial roughness={0.3} clearcoat={1} clearcoatRoughness={0.2} />
    </instancedMesh>
  );
}

/**
 * Glass that is clear when seen straight on and tinted where it curves away,
 * plus white reflections of the studio lights.
 */
function makeGlass(side: THREE.Side, { glass, shine }: Look) {
  const material = new THREE.MeshPhysicalMaterial({
    color: "#000000", // no colour of its own, so all its light is reflections
    roughness: 0.04,
    ior: 1.6,
    transparent: true,
    depthWrite: false,
    side,
  });
  material.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace(
      "#include <opaque_fragment>",
      `
      float facing = abs(dot(normalize(normal), normalize(vViewPosition)));
      float rim = pow(1.0 - facing, 3.0);
      float shine = smoothstep(0.04, 0.42, dot(outgoingLight, vec3(0.333)));
      vec3 tint = ${glass};
      gl_FragColor = vec4(mix(tint, vec3(1.0), shine), clamp(0.035 + rim * 0.5 + shine * ${shine}, 0.0, 0.9));
      `,
    );
  };
  return material;
}

/** A soft round spot of light. */
function makeGlow() {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 256;
  const context = canvas.getContext("2d")!;
  const fade = context.createRadialGradient(128, 128, 0, 128, 128, 128);
  fade.addColorStop(0, "#ffffff");
  fade.addColorStop(0.35, "#777777");
  fade.addColorStop(0.7, "#1a1a1a");
  fade.addColorStop(1, "#000000");
  context.fillStyle = fade;
  context.fillRect(0, 0, 256, 256);
  return new THREE.CanvasTexture(canvas);
}

/** The sandbox: a glass cover, a base with a status light, and a scanning ring. */
function Sandbox({ clock, look }: { clock: Clock; look: Look }) {
  const glass = useRef<THREE.Group>(null);
  const ring = useRef<THREE.Mesh>(null);
  const [inside, outside] = useMemo(() => [makeGlass(THREE.BackSide, look), makeGlass(THREE.FrontSide, look)], []);
  const light = useMemo(() => new THREE.MeshBasicMaterial({ toneMapped: false }), []);
  const ringMaterial = useMemo(
    () => new THREE.MeshBasicMaterial({ transparent: true, toneMapped: false }),
    [],
  );
  const glow = useMemo(
    () =>
      new THREE.MeshBasicMaterial({
        map: makeGlow(),
        transparent: true,
        opacity: look.glow,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        toneMapped: false,
        fog: false,
      }),
    [],
  );
  const frame = useMemo(() => {
    const half = BOX / 2 - 0.12;
    const outline = new THREE.Shape();
    outline.moveTo(-half, -half).lineTo(half, -half).lineTo(half, half).lineTo(-half, half);
    const inner = half - 0.045;
    const hole = new THREE.Path();
    hole.moveTo(-inner, -inner).lineTo(-inner, inner).lineTo(inner, inner).lineTo(inner, -inner);
    outline.holes.push(hole);
    return new THREE.ExtrudeGeometry(outline, { depth: 0.03, bevelEnabled: false });
  }, []);
  const colors = useMemo(
    () => ({ waiting: new THREE.Color(COLORS.waiting), done: new THREE.Color() }),
    [],
  );

  useFrame(() => {
    const now = roundAt(clock.current);
    if (glass.current) glass.current.position.y = BOX_Y + 0.02 + now.lift * 2.3;
    light.color.lerpColors(colors.waiting, colors.done.set(KIND_COLOR[now.kind]), now.result);
    ringMaterial.color.copy(light.color);
    glow.color.copy(light.color);
    if (ring.current) {
      const sweep = 0.5 - 0.5 * Math.cos(now.test * Math.PI * 4); // down and up, twice
      ring.current.position.y = BELT_TOP + BOX - 0.25 - sweep * (BOX - 0.5);
      ringMaterial.opacity = ramp(now.test, 0, 0.08) - ramp(now.test, 0.92, 1);
      ring.current.visible = ringMaterial.opacity > 0.01;
    }
  });

  return (
    <>
      {look.glow > 0 && (
        <mesh rotation-x={-Math.PI / 2} position-y={-0.04} material={glow}>
          <planeGeometry args={[15, 15]} />
        </mesh>
      )}
      <RoundedBox args={[BOX + 0.7, 0.34, BOX + 0.7]} radius={0.14} position={[0, 0.12, 0]} castShadow receiveShadow>
        <meshPhysicalMaterial color={look.base} roughness={0.35} clearcoat={0.6} />
      </RoundedBox>
      <RoundedBox args={[BOX + 0.24, 0.05, BOX + 0.24]} radius={0.02} position={[0, BELT_TOP - 0.005, 0]} material={light} />
      <RoundedBox args={[BOX + 0.08, 0.06, BOX + 0.08]} radius={0.02} position={[0, BELT_TOP - 0.004, 0]} receiveShadow>
        <meshStandardMaterial color="#1c2550" roughness={0.5} />
      </RoundedBox>
      <mesh ref={ring} geometry={frame} material={ringMaterial} rotation-x={-Math.PI / 2} renderOrder={2} />
      <group ref={glass}>
        {/* The far walls are drawn first, then the near ones over them. */}
        <RoundedBox args={[BOX, BOX, BOX]} radius={0.2} smoothness={8} material={inside} renderOrder={1} />
        <RoundedBox args={[BOX, BOX, BOX]} radius={0.2} smoothness={8} material={outside} renderOrder={3} />
      </group>
    </>
  );
}

function Stage({ look }: { look: Look }) {
  return (
    <>
      <color attach="background" args={[look.background]} />
      <fog attach="fog" args={[look.background, 17, 34]} />
      <ambientLight intensity={look.ambient} color="#cfd9ff" />
      <directionalLight
        position={[-3, 11, 8]}
        intensity={look.sun}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-radius={7}
        shadow-bias={-0.0004}
        shadow-normalBias={0.03}
      >
        <orthographicCamera attach="shadow-camera" args={[-13, 13, 9, -9, 1, 32]} />
      </directionalLight>
      {/* A pretend photo studio: glowing panels that show up as reflections. */}
      <Environment resolution={512} frames={1} environmentIntensity={look.reflections}>
        <color attach="background" args={[look.studio]} />
        <Lightformer intensity={3.5} position={[0, 7, 0]} rotation-x={Math.PI / 2} scale={[12, 5, 1]} />
        <Lightformer intensity={2.6} position={[-7, 3, 4]} rotation-y={Math.PI / 2} scale={[7, 4, 1]} />
        <Lightformer intensity={1.8} position={[7, 3, 3]} rotation-y={-Math.PI / 2} scale={[3, 6, 1]} />
        <Lightformer intensity={1.4} position={[0, 2, 9]} scale={[10, 1.2, 1]} color="#dfe7ff" />
        <Lightformer intensity={0.5} position={[0, 2, -9]} scale={[14, 5, 1]} color="#7f8fc9" />
      </Environment>
      <mesh rotation-x={-Math.PI / 2} position-y={-0.06} receiveShadow>
        <planeGeometry args={[120, 120]} />
        <shadowMaterial color={look.glow ? "#000000" : "#26305c"} opacity={look.shadow} />
      </mesh>
      <RoundedBox args={[26, 0.3, 1.5]} radius={0.12} position={[0, 0.14, 0]} castShadow receiveShadow>
        <meshPhysicalMaterial color={look.belt} roughness={0.4} clearcoat={0.5} />
      </RoundedBox>
    </>
  );
}

function Ticker({ clock, playing }: { clock: Clock; playing: boolean }) {
  useFrame((_, delta) => {
    // Capped, so returning to a hidden tab does not jump ahead.
    if (playing) clock.current += Math.min(delta, 0.05);
  }, -1); // before everything else in the frame
  return null;
}

type Props = { playing: boolean; still: boolean; theme: Theme };

export default function Scene({ playing, still, theme }: Props) {
  const look = LOOKS[theme];
  // Starts just before the exploding tile, the most telling moment.
  const clock = useRef(PERIOD * (still ? 1.62 : 1.02));
  const phone = window.innerWidth < 860;
  return (
    <Canvas
      key={theme} // build the scene again in the other colours
      flat // keep our exact colours instead of a film look
      shadows="percentage"
      dpr={[1, phone ? 1.5 : 1.75]}
      camera={{ fov: 32, near: 0.5, far: 60, position: [9.8, 4.9, 6.4] }}
      gl={{ antialias: true, powerPreference: "high-performance" }}
      frameloop={still ? "demand" : "always"}
      eventSource={document.documentElement}
      eventPrefix="client"
    >
      <Ticker clock={clock} playing={playing && !still} />
      <CameraRig still={still} />
      <Stage look={look} />
      <Tiles clock={clock} />
      <Explosion clock={clock} />
      <Sandbox clock={clock} look={look} />
    </Canvas>
  );
}
