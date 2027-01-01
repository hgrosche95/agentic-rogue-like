import { useEffect, useRef } from "react";

// A view from the lab. Keep the desk and window in place across world changes.
const width = 192;
const height = 100;
const skies = {
  dungeon: ["#14122f", "#463466", "#984974", "#ffae6c"],
  cyberpunk: ["#111333", "#233972", "#733e93", "#ff7090"],
  "alien planet": ["#101934", "#155166", "#458880", "#ffeea4"],
  "pirate seas": ["#18183a", "#643865", "#dd695a", "#ffdb82"],
  "haunted carnival": ["#160f30", "#412258", "#a43168", "#ffad88"],
};
const custom = ["#131535", "#29406b", "#526daf", "#82f6ef"];

function paint(g: CanvasRenderingContext2D, setting: string, tick: number) {
  const sky = Object.hasOwn(skies, setting) ? skies[setting as keyof typeof skies] : custom;
  const ink = "#090b1c";
  const rect = (x: number, y: number, w: number, h: number, color: string) => {
    g.fillStyle = color;
    g.fillRect(x, y, w, h);
  };
  const disc = (x: number, y: number, radius: number, color: string) => {
    for (let dy = -radius; dy <= radius; dy++) {
      const dx = Math.round(Math.sqrt(radius * radius - dy * dy));
      rect(x - dx, y + dy, 2 * dx + 1, 1, color);
    }
  };
  const roof = (x: number, y: number, size: number, color: string) => {
    for (let i = 0; i < size; i++) rect(x - i, y + i, 2 * i + 1, 1, color);
  };
  const mast = (x: number, y: number) => {
    rect(x, y - 10, 1, 11, ink);
    rect(x, y - 11, 1, 1, tick % 8 < 6 ? "#ff725f" : "#97364e");
  };

  rect(0, 0, width, height, sky[0]);
  for (let y = 0; y < 72; y += 3) {
    rect(0, y, width, 3, sky[1] + Math.round(32 + y * 3).toString(16));
    if (y > 24) rect(0, y, width, 3, sky[2] + ((y - 24) * 5).toString(16).padStart(2, "0"));
  }
  for (let i = 0; i < 75; i++) {
    const x = (i * 73) % width;
    const y = (i * i * 7 + 3 * i) % 46;
    rect(x, y, 1, 1, i % 4 ? "#b7ade98a" : "#fff3ce");
    if ((tick + i) % 37 === 0) {
      rect(x - 1, y, 3, 1, "#e1caff");
      rect(x, y - 1, 1, 3, "#e1caff");
    }
  }
  disc(128, 34, 26, sky[3] + "12");
  disc(128, 34, 22, sky[3] + "24");
  disc(128, 34, 18, sky[3]);
  for (let y = 38; y < 53; y += 4) rect(108, y, 42, 1, sky[2] + "ab");
  for (let i = 0; i < 9; i++) {
    const x = ((i * 47 + Math.floor(tick / 3)) % 240) - 48;
    rect(x, 17 + i * 5, 23 + i * 2, 1, "#ffb5c63d");
    rect(x + 6, 16 + i * 5, 13, 1, "#ffb5c620");
  }
  for (let x = 0; x < width; x += 2) {
    const hill = Math.round(6 * Math.sin(x / 14) + 3 * Math.cos(x / 5));
    rect(x, 57 + hill, 2, 24, sky[1]);
  }

  if (setting === "pirate seas") {
    rect(0, 58, width, 25, "#23244c");
    for (let i = 0; i < 46; i++) rect((i * 29 + tick) % width, 59 + i % 20, 6, 1, "#975070");
    for (let i = 0; i < 9; i++) rect(115 + (tick + i * 7) % 14, 59 + i * 2, 13, 1, sky[3]);
    for (const x of [70, 87]) {
      mast(x, 39);
      rect(x, 37, 1, 28, ink);
      for (let i = 0; i < 19; i++) rect(x + 2, 37 + i, 2 + Math.floor(i * .6), 1, "#ffdfa7");
      rect(x - 7, 30, 7, 3, "#c34459");
    }
    for (let j = 0; j < 6; j++) rect(55 + j, 62 + j, 54 - j * 2, 1, ink);
  } else if (setting === "haunted carnival") {
    disc(76, 43, 21, ink);
    disc(76, 43, 20, sky[1]);
    for (let i = 0; i < 10; i++) {
      const angle = i * Math.PI / 5 + tick * .015;
      for (let r = 1; r <= 20; r++) {
        rect(76 + Math.round(Math.cos(angle) * r), 43 + Math.round(Math.sin(angle) * r), 1, 1, ink);
      }
      rect(74 + Math.round(Math.cos(angle) * 21), 43 + Math.round(Math.sin(angle) * 21), 4, 3, sky[3]);
    }
    roof(76, 42, 16, ink);
    rect(60, 58, 32, 24, ink);
    for (const x of [36, 110, 150]) {
      roof(x, 41, 18, "#832f57");
      roof(x, 47, 12, "#ffd186");
      rect(x - 17, 59, 35, 18, ink);
      mast(x, 41);
    }
  } else if (setting === "alien planet") {
    disc(65, 24, 9, "#ff8e86");
    for (let i = -16; i <= 16; i++) rect(65 + i, 24 - Math.round(i / 4), 1, 2, "#fff5b9");
    for (let x = 0; x < width; x += 17) {
      const y = 34 + x % 31;
      rect(x, y, 5, 46, "#172240");
      rect(x + 1, y - 5, 3, 12, "#172240");
      rect(x + 1, y + 4, 1, 7, "#6ffce0");
    }
  } else {
    const castle = setting === "dungeon";
    for (let x = 0; x < width; x += 12) {
      const y = 42 + (x * 7) % 23;
      rect(x, y, 11, 40, "#191532");
      for (let j = y + 3; j < 72; j += 5) rect(x + 2, j, 2, 2, j % 3 ? sky[1] : sky[3]);
    }
    for (const [x, y] of [[22, 38], [49, 51], [68, 34], [86, 24], [100, 39], [147, 46], [167, 28]]) {
      rect(x, y, 14, 80 - y, ink);
      rect(x + 1, y, 2, 80 - y, "#2c2046");
      if (castle) roof(x + 7, y - 10, 11, ink);
      else mast(x + 7, y);
      for (let j = y + 4; j < 72; j += 6) {
        rect(x + 4, j, 2, 3, j % 4 ? "#ffba62" : "#473459");
        rect(x + 9, j, 2, 3, "#473459");
      }
      if (!castle) rect(x + 12, y + 2, 1, 14, x % 2 ? "#68edff" : "#fb6b96");
    }
    if (sky === custom) {
      for (let i = 0; i < 29; i++) rect(125 + Math.round(Math.sin(i / 4 + tick / 3) * 3), 13 + i * 2, 2, 2, "#eaffff");
    }
  }

  // Window frame, terminal, keys and a coffee mug in the foreground.
  rect(0, 78, width, 22, ink);
  rect(0, 78, width, 2, "#614055");
  for (const x of [0, 39, 160, 188]) rect(x, 0, 4, 80, ink);
  rect(0, 0, width, 3, ink);
  rect(9, 48, 47, 34, ink);
  rect(11, 49, 44, 30, "#433450");
  rect(13, 51, 40, 26, "#0b1c2b");
  for (let j = 0; j < 7; j++) {
    rect(16, 54 + j * 3, 2, 1, "#f5b96c");
    rect(20, 54 + j * 3, 6 + (j * 7 + Math.floor(tick / 5)) % 22, 1, "#58dbce");
  }
  rect(24, 81, 19, 3, "#362c49");
  rect(12, 86, 48, 4, "#46344b");
  for (let i = 0; i < 14; i++) rect(15 + i * 3, 86, 2, 1, "#ac7880");
  rect(67, 73, 11, 12, "#b26751");
  rect(68, 73, 9, 2, "#ffda8f");
  rect(78, 75, 4, 7, "#b26751");
  rect(78, 77, 2, 3, ink);
  for (let i = 0; i < 7; i++) rect(72 + Math.round(Math.sin(tick + i / 2)), 70 - i, 1, 1, "#fff1dd80");
  for (let i = 0; i < 4; i++) {
    rect(146 + i % 2 * 3, 79 - i * 5, 32, 4, i % 2 ? "#543458" : "#3e3056");
    rect(150 + i % 2 * 3, 80 - i * 5, 26, 2, "#a46962");
  }
}

export function TitleBackdrop({ setting }: { setting: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const world = Object.hasOwn(skies, setting) ? setting : "";
  useEffect(() => {
    const g = ref.current?.getContext("2d");
    if (!g) return;
    let tick = 0;
    paint(g, world, tick);
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => {
      if (!document.hidden) paint(g, world, ++tick);
    }, 180);
    return () => window.clearInterval(timer);
  }, [world]);
  return <canvas className="title-window" width={width} height={height} ref={ref} aria-hidden="true" />;
}
