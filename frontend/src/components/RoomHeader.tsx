import { useEffect, useRef, type CSSProperties } from "react";
import { drawAnomaly, type Anomaly } from "../pixel/anomaly";

// A small pixel scene over a room that isn't a fight: the safehouse (a
// server rack, a cot, a lamp, a terminal and a steaming mug) and an
// anomaly (a scout examining the encounter). Drawn on a 240x56 canvas
// and scaled up crisp; a few pixels move - LEDs blink, the steam rises,
// the rift breathes - unless motion is reduced. A terminal line under it
// types itself out (CSS).
const W = 240;
const H = 56;
const FRAME_MS = 280;

type Kind = "rest" | "event" | "shop";

function draw(g: CanvasRenderingContext2D, kind: Kind, frame: number, scene?: Anomaly): void {
  const R = (x: number, y: number, w: number, h: number, col: string) => {
    g.fillStyle = col;
    g.fillRect(x, y, w, h);
  };
  const dither = (x: number, y: number, w: number, h: number, col: string, every = 2) => {
    g.fillStyle = col;
    for (let j = 0; j < h; j++) for (let i = j % 2; i < w; i += every) g.fillRect(x + i, y + j, 1, 1);
  };
  g.clearRect(0, 0, W, H);
  // The skyline sits behind both rooms, framed by the shop shutters or the bunk window.
  function skyline() {
    R(0, 0, W, H, "#191733");
    R(0, 7, W, 27, "#352450");
    R(0, 17, W, 17, "#67406a");
    for (let x = 0; x < W; x += 9) {
      const roof = 5 + (x * 7) % 17;
      R(x, roof, 8, 30, "#201d40");
      R(x + 2, roof - 3, 1, 3, "#201d40");
      for (let y = roof + 2; y < 33; y += 4) {
        R(x + 1, y, 2, 1, y % 3 ? "#544578" : "#ffab6b");
        R(x + 5, y, 1, 2, (x + y) % 4 ? "#383062" : "#4eb8d3");
      }
    }
    for (let i = 0; i < 80; i++) R(i * 83 % W, (i * 13 + frame * 4) % 34, 1, 2, "#a9cfff40");
  }
  if (kind === "shop") {
    skyline();
    // Corrugated awning, market shelves and the amber light underneath.
    for (let x = 0; x < W; x += 10) {
      const red = x % 20 === 0;
      R(x, 0, 10, 5, red ? "#92334f" : "#392b4a");
      R(x + 1, 5, 8, 2, red ? "#e45861" : "#745078");
    }
    for (const x of [6, 176]) {
      R(x, 7, 58, 34, "#110f25");
      for (let j = 0; j < 3; j++) {
        const y = 16 + j * 10;
        R(x, y, 58, 2, "#784044");
        R(x, y, 58, 1, "#e78958");
        for (let i = 0; i < 7; i++) {
          const left = x + 3 + i * 8;
          const h = 4 + (i + j + x) % 4;
          R(left, y - h, 6, h, "#393251");
          R(left + 1, y - h, 4, 1, "#79637a");
          R(left + 1, y - 3, 4, 2, ["#ff795e", "#6ae7da", "#e7b152"][(i + j) % 3]);
          if ((frame + i + j) % 6 === 0) R(left + 1, y - 3, 2, 1, "#fff5ab");
        }
      }
    }
    for (const x of [78, 162]) {
      R(x, 5, 1, 6, "#100d20");
      R(x - 3, 11, 7, 9, "#ff6257");
      R(x - 2, 12, 5, 7, "#ffac54");
      R(x - 1, 12, 2, 7, "#fff0a5");
      R(x - 2, 20, 5, 1, "#572b46");
    }
    // Hooded vendor with a brass visor and a blinking pair of eyes.
    R(105, 29, 30, 12, "#140f22");
    R(108, 16, 24, 16, "#140f22");
    R(111, 12, 18, 5, "#140f22");
    R(113, 10, 14, 3, "#140f22");
    R(113, 11, 14, 2, "#945572");
    R(111, 13, 18, 4, "#603856");
    R(109, 17, 22, 12, "#442947");
    R(111, 19, 18, 9, "#100e1e");
    R(113, 18, 14, 1, "#ffc16b");
    for (const x of [115, 123]) R(x, 22, 2, frame % 16 === 9 ? 1 : 3, "#77ffdc");
    R(110, 29, 20, 3, "#a64054");
    R(113, 32, 13, 2, "#762c48");
    R(115, 34, 4, 5, "#a64054");
    R(0, 39, W, 17, "#291b31");
    R(0, 39, W, 2, "#f19c55");
    R(0, 42, W, 2, "#743d41");
    for (const x of [87, 144]) {
      R(x, 29, 10, 10, "#261930");
      R(x + 1, 30, 8, 8, "#efad58");
      R(x + 2, 31, 6, 5, "#894264");
      R(x + 3, 37, 4, 1, "#472746");
    }
  } else if (kind === "rest") {
    skyline();
    R(0, 0, 52, 40, "#191833");
    R(115, 0, 125, 40, "#21192d");
    R(51, 0, 65, 4, "#100d20");
    R(51, 24, 65, 16, "#171329");
    R(51, 24, 65, 2, "#75464b");
    for (const x of [51, 72, 93, 114]) R(x, 4, 2, 20, "#131129");
    for (let y = 1; y < 40; y += 6) R(116, y, 124, 1, "#302036");
    for (let y = 40; y < H; y += 4) {
      R(0, y, W, 3, "#392537");
      R(0, y, W, 1, "#513043");
      for (let x = y % 8 * 5; x < W; x += 42) R(x, y, 1, 3, "#191329");
    }
    R(10, 41, 204, 2, "#160e2366");
    R(54, 43, 82, 6, "#733145");
    R(55, 44, 80, 4, "#ac5251");
    R(57, 45, 76, 2, "#733145");
    // Shelved books above the desk.
    R(158, 10, 54, 2, "#9d5a41");
    for (let i = 0; i < 12; i++) {
      const h = 4 + i % 4;
      R(160 + i * 4, 10 - h, 3, h, ["#4c7887", "#be6449", "#945171"][i % 3]);
    }
    // the server rack, its LEDs blinking
    R(14, 6, 26, 34, "#191637");
    R(14, 6, 26, 1, "#2a2660");
    for (let y = 10; y < 38; y += 4) {
      R(17, y, 20, 2, "#0b0a1e");
      R(18, y, 1, 1, "#34e7ff");
      const on = (y + frame * 3) % 12 !== 0;
      R(21, y, 1, 1, on ? (y % 8 ? "#5dff9b" : "#ff4f8b") : "#0b0a1e");
    }
    // the cot
    R(62, 32, 56, 5, "#674340");
    R(62, 30, 56, 4, "#51c29e");
    dither(64, 30, 52, 3, "#2faa66", 3);
    R(64, 27, 12, 4, "#d8d4ff");
    R(62, 37, 2, 4, "#191637");
    R(116, 37, 2, 4, "#191637");
    R(84, 29, 29, 6, "#337e79");
    R(84, 29, 29, 1, "#6fd6ae");
    R(86, 29, 2, 6, "#96e3b2");
    // the lamp and its light
    R(138, 0, 1, 14, "#916150");
    R(136, 12, 5, 2, "#bf7445");
    R(134, 14, 9, 3, "#ffcf4d");
    for (let j = 0; j < 22; j++) dither(138 - j, 17 + j, 2 * j + 1, 1, "rgba(255,207,77,0.18)", 3);
    // desk, terminal, mug
    R(150, 30, 60, 3, "#804438");
    R(150, 30, 60, 1, "#f4ab62");
    R(152, 33, 2, 8, "#2a1e12");
    R(206, 33, 2, 8, "#2a1e12");
    R(162, 14, 30, 16, "#191637");
    R(164, 16, 26, 11, "#05301c");
    for (let y = 18; y < 26; y += 2) R(166, y, 6 + ((y * 7 + frame) % 14), 1, "#5dff9b");
    R(176, 30, 6, 1, "#191637");
    R(198, 24, 6, 6, "#d8d4ff");
    R(204, 25, 2, 3, "#d8d4ff");
    R(199, 25, 4, 1, "#6a3b1e");
    for (let k = 0; k < 6; k++) {
      const rise = (k + frame) % 6;
      R(199 + ((k + frame) % 2) * 2, 22 - rise, 1, 1, `rgba(255,255,255,${0.4 - rise * 0.06})`);
    }
  } else {
    drawAnomaly(g, scene ?? { motif: "rift", state: "idle" }, frame);
  }
  // scanlines
  for (let y = 0; y < H; y += 2) R(0, y, W, 1, "rgba(0,0,0,0.18)");
}

type RoomProps = { kind: "event"; scene: Anomaly; line?: never } | { kind: "shop" | "rest"; line: string; scene?: never };

export function RoomHeader({ kind, line, scene }: RoomProps) {
  const motif = scene?.motif;
  const state = scene?.state;
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const g = ref.current?.getContext("2d");
    if (!g) return;
    let frame = 0;
    const anomaly = motif && state ? { motif, state } : undefined;
    draw(g, kind, frame, anomaly);
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => draw(g, kind, ++frame, anomaly), FRAME_MS);
    return () => window.clearInterval(timer);
  }, [kind, motif, state]);
  return (
    <div className={`room-header is-${kind}`} aria-hidden="true" data-motif={motif} data-state={state}>
      <canvas ref={ref} width={W} height={H} />
      {line && <span className="room-header-line" style={{ "--chars": line.length + 2 } as CSSProperties}>
        &gt; {line}
      </span>}
    </div>
  );
}
