// West accessible lift platform (pipeline C): trapezoidal move between 3 stops with dwell.
import * as THREE from "three";
import type { App, SceneModule } from "../app";

const V_MAX = 0.15; // m/s cruise
const ACCEL = 0.1; // m/s^2
const DWELL = 4; // s at each stop

/** Position along a leg of length D (m) after t seconds, trapezoidal velocity profile. Returns [dist, duration]. */
function legProfile(D: number): { dur: number; at: (t: number) => number } {
  const ta = V_MAX / ACCEL;
  const da = 0.5 * ACCEL * ta * ta;
  if (D >= 2 * da) {
    const tc = (D - 2 * da) / V_MAX;
    const dur = 2 * ta + tc;
    return {
      dur,
      at(t) {
        if (t <= 0) return 0;
        if (t >= dur) return D;
        if (t < ta) return 0.5 * ACCEL * t * t;
        if (t < ta + tc) return da + V_MAX * (t - ta);
        const u = dur - t;
        return D - 0.5 * ACCEL * u * u;
      },
    };
  }
  // shortcut: triangular profile for very short legs, not used with the 0.5 m stops
  const th = Math.sqrt(D / ACCEL);
  return { dur: 2 * th, at: (t) => (t <= th ? 0.5 * ACCEL * t * t : D - 0.5 * ACCEL * (2 * th - t) ** 2) };
}

function mat(color: number, rough = 0.85): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: 0 });
}

export function createLift(app: App): SceneModule {
  const L = app.data.lift;
  const root = app.roots.stair_lift;
  const restZ = L.platform_rest_z;
  const stops = [-1.0, -0.5, 0.0, -0.5]; // N -> E -> W -> E -> (back to N)
  const stopsZ = L.stops.map((s) => s.z);

  // platform + rider ride together in one group; group.position.z = dz
  const carrier = new THREE.Group();
  carrier.name = "lift_carrier";
  root.add(carrier);

  if (L.platform) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(L.platform.tris), 3));
    g.computeVertexNormals();
    const c = L.platform.color;
    const m = new THREE.MeshStandardMaterial({
      color: new THREE.Color().setRGB(c[0] / 255, c[1] / 255, c[2] / 255, THREE.SRGBColorSpace),
      roughness: 0.5, metalness: 0.7,
    });
    const mesh = new THREE.Mesh(g, m);
    mesh.name = "lift_platform";
    mesh.castShadow = true;
    carrier.add(mesh);
  }

  // stylised wheelchair user, standing on the platform top (local z = restZ), facing east (+x)
  const cxm = 0.5 * (L.x[0] + L.x[1]);
  const cym = 0.5 * (L.y[0] + L.y[1]);
  const figure = new THREE.Group();
  figure.name = "lift_wheelchair_user";
  figure.position.set(cxm, cym, restZ);
  figure.rotation.z = 0;
  carrier.add(figure);
  const chair = mat(0x30363c, 0.6);
  const skin = mat(0xd9b99b);
  const cloth = mat(0x3f6e8c);
  const add = (geo: THREE.BufferGeometry, m: THREE.Material, x: number, y: number, z: number, rot?: [number, number, number]) => {
    const o = new THREE.Mesh(geo, m);
    o.position.set(x, y, z);
    if (rot) o.rotation.set(rot[0], rot[1], rot[2]);
    o.castShadow = true;
    figure.add(o);
    return o;
  };
  // Capsule/torus axes are Y/Z in three; figure is Z-up so rotate to stand them up.
  add(new THREE.CapsuleGeometry(0.15, 0.3, 4, 8), cloth, -0.03, 0, 0.78, [Math.PI / 2, 0, 0]); // torso
  add(new THREE.SphereGeometry(0.1, 12, 8), skin, -0.03, 0, 1.17); // head
  add(new THREE.CapsuleGeometry(0.07, 0.3, 4, 6), cloth, 0.2, 0, 0.5, [0, Math.PI / 2, 0]); // thighs
  add(new THREE.CapsuleGeometry(0.055, 0.28, 4, 6), cloth, 0.38, 0, 0.3, [Math.PI / 2, 0, 0]); // shins
  add(new THREE.BoxGeometry(0.5, 0.42, 0.04), chair, 0.05, 0, 0.45); // seat
  add(new THREE.BoxGeometry(0.04, 0.42, 0.45), chair, -0.2, 0, 0.7); // backrest
  for (const sy of [-0.25, 0.25]) {
    add(new THREE.TorusGeometry(0.3, 0.022, 6, 20), chair, -0.05, sy, 0.3, [Math.PI / 2, 0, 0]); // big wheels
    add(new THREE.SphereGeometry(0.06, 8, 6), chair, 0.42, sy * 0.6, 0.06); // casters
  }

  // floor indicator: small post on the platform's north-east corner with one lamp per stop
  const post = add(new THREE.BoxGeometry(0.04, 0.04, 0.9), mat(0x2b3036), 0, 0, 0);
  post.position.set(0.5 * (L.x[1] - L.x[0]) - 0.1, 0.5 * (L.y[1] - L.y[0]) - 0.1, 0.45);
  const lampGeo = new THREE.SphereGeometry(0.035, 10, 8);
  const lamps = stopsZ.map((_, k) => {
    const lm = new THREE.MeshBasicMaterial({ color: 0x3a2a14, toneMapped: false });
    const mesh = new THREE.Mesh(lampGeo, lm);
    mesh.position.set(post.position.x, post.position.y - 0.045, 0.2 + k * 0.2);
    figure.add(mesh);
    return lm;
  });
  // The indicator lamps sit in figure-local coordinates; local x/y are relative to the platform centre,
  // so shift them with the figure's origin (already at the platform centre).

  // ---- motion clock --------------------------------------------------------------
  const legs = stops.map((z, i) => {
    const to = stops[(i + 1) % stops.length];
    return { from: z, to, prof: legProfile(Math.abs(to - z)) };
  });
  const period = legs.reduce((a, l) => a + DWELL + l.prof.dur, 0);
  let clock = 0;

  const zAt = (t: number): number => {
    let u = ((t % period) + period) % period;
    for (const l of legs) {
      if (u < DWELL) return l.from;
      u -= DWELL;
      if (u < l.prof.dur) return l.from + Math.sign(l.to - l.from) * l.prof.at(u);
      u -= l.prof.dur;
    }
    return stops[0];
  };

  const lampOn = new THREE.Color(0xffb46b).multiplyScalar(2.5);
  const lampOff = new THREE.Color(0x3a2a14);
  const apply = () => {
    const z = zAt(clock);
    carrier.position.z = z - restZ;
    app.telemetry.liftZ = z;
    let best = 0;
    stopsZ.forEach((sz, k) => {
      if (Math.abs(sz - z) < Math.abs(stopsZ[best] - z)) best = k;
    });
    lamps.forEach((lm, k) => lm.color.copy(k === best ? lampOn : lampOff));
  };
  apply();

  return {
    update(f) {
      if (f.state.playing && f.state.liftEnabled) clock += f.realDt;
      apply();
    },
  };
}
