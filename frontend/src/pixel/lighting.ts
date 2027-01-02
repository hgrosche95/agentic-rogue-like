import type { Backdrop } from "./backdrop";
import { ENEMY_X, FLOOR, HEIGHT, PLAYER_X, RIFT_X, WIDTH } from "./layout";

// Light the cached scenery before adding the monitor, actors and projectiles.
// Whole-pixel scanlines keep the lamp shade and reflected glints crisp at 2x.
export function paintLighting(ctx: CanvasRenderingContext2D, backdrop: Backdrop) {
  ctx.save();
  ctx.fillStyle = "#050919";
  ctx.globalAlpha = 0.39;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Copper fittings pick up light even where the wall is in shadow.
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#b96e35";
  ctx.fillRect(PLAYER_X - 4, 14, 9, 2);
  ctx.fillStyle = "#ffc564";
  ctx.fillRect(PLAYER_X - 5, 16, 11, 1);
  ctx.fillRect(PLAYER_X - 2, 14, 3, 1);
  ctx.fillStyle = "#fff6c2";
  ctx.fillRect(PLAYER_X - 3, 17, 7, 1);
  ctx.fillStyle = "#d78a42";
  ctx.fillRect(24, 34, 26, 1);
  ctx.fillRect(24, 48, 26, 1);
  ctx.fillRect(0, 60, 84, 1);
  ctx.fillStyle = "#936136";
  ctx.fillRect(0, FLOOR, RIFT_X, 1);
  for (let x = 1; x < RIFT_X - 12; x += 17) {
    ctx.fillRect(x, FLOOR + 3 + x % 9, 4 + x % 8, 1);
  }

  // The brass shade casts a widening cone, with a much hotter centre.
  ctx.fillStyle = "#ffad43";
  for (let y = 17; y < FLOOR; y++) {
    const depth = (y - 17) / (FLOOR - 17);
    const radius = 4 + Math.round(25 * depth);
    for (let band = 0; band < 5; band++) {
      const w = Math.round(radius * (1 - band * 0.18));
      ctx.globalAlpha = (0.24 - depth * 0.17) * (band === 0 ? 1 : 0.62);
      ctx.fillRect(PLAYER_X - w, y, w * 2 + 1, 1);
    }
  }

  // Skylight falls diagonally through the machine room. Keep other settings'
  // skies and torchlight intact.
  if (backdrop === "cyberpunk") {
    ctx.fillStyle = "#61dfff";
    for (let y = 0; y < FLOOR; y++) {
      const x = ENEMY_X + Math.round((FLOOR - y) * 0.46);
      ctx.globalAlpha = 0.085 * (1 - y / HEIGHT);
      ctx.fillRect(x - 15, y, 13, 1);
      ctx.fillRect(x + 2, y, 4, 1);
      ctx.fillRect(x + 11, y, 18, 1);
    }
  }

  // Bounce off the boards and machine floor. Leave the centre dark under
  // the enemy's feet so the contact shadow is distinct from the reflection.
  for (const [source, color] of [[PLAYER_X, "#ff992e"], [ENEMY_X, "#20cbff"]] as const) {
    ctx.fillStyle = color;
    for (let x = -38; x <= 38; x++) {
      const strength = (1 - Math.abs(x) / 39) ** 2;
      ctx.globalAlpha = strength * (source === PLAYER_X ? 0.56 : 0.30);
      ctx.fillRect(source + x, FLOOR, 1, HEIGHT - FLOOR);
      ctx.globalAlpha = strength * 0.68;
      ctx.fillRect(source + x, FLOOR, 1, 1);
    }
  }

  for (let i = 1; i < 29; i++) {
    ctx.globalAlpha = 0.52 * (1 - i / 29) ** 4;
    ctx.fillStyle = "#ff811a";
    ctx.fillRect(RIFT_X - i, 0, 1, HEIGHT);
    ctx.fillStyle = "#2fdcff";
    ctx.fillRect(RIFT_X + i, 0, 1, HEIGHT);
  }
  // A small oscilloscope on the bench, below the combat log.
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#120f18";
  ctx.fillRect(83, 43, 28, 18);
  ctx.fillStyle = "#966037";
  ctx.fillRect(84, 44, 26, 16);
  ctx.fillStyle = "#392723";
  ctx.fillRect(84, 45, 26, 15);
  ctx.fillStyle = "#061618";
  ctx.fillRect(85, 46, 19, 12);
  ctx.fillStyle = "#144034";
  for (let x = 87; x < 104; x += 4) ctx.fillRect(x, 46, 1, 12);
  for (let y = 48; y < 58; y += 4) ctx.fillRect(85, y, 19, 1);
  ctx.fillStyle = "#9cfcaf";
  for (let x = 0; x < 17; x++) {
    const y = Math.round(Math.sin(x * 0.65) * 2.4);
    ctx.fillRect(86 + x, 51 + y, 1, 2);
  }
  ctx.fillStyle = "#ffb453";
  ctx.fillRect(106, 47, 2, 1);
  ctx.fillRect(106, 50, 2, 1);
  ctx.fillStyle = "#a19a91";
  ctx.fillRect(106, 54, 2, 2);
  ctx.restore();
}

export function drawGlints(ctx: CanvasRenderingContext2D, tick: number, flare: number) {
  ctx.save();
  ctx.fillStyle = "#fff1bd";
  for (let i = 0; i < 15; i++) {
    const y = 22 + (i * 13 + Math.floor(tick / (7 + i % 5))) % 60;
    const spread = 3 + (y - 17) * 0.32;
    const x = PLAYER_X + Math.round(Math.sin(i * 83 + tick * 0.008) * spread * 0.84);
    ctx.globalAlpha = 0.22 + 0.24 * Math.sin(tick * 0.028 + i * 7) ** 2;
    ctx.fillRect(x, y, 1, 1);
  }
  for (let i = 0; i < 6; i++) {
    const wave = Math.round(Math.sin(tick * 0.05 + i * 9) * 2);
    const y = FLOOR + 1 + i * 2;
    ctx.globalAlpha = (0.52 - i * 0.07) * (1 + flare / 10);
    ctx.fillStyle = "#ffda79";
    ctx.fillRect(PLAYER_X - 9 + wave * 2, y, 16 - i * 2, 1);
    ctx.fillRect(RIFT_X - 9 - wave - flare, y, 8 + wave + flare, 1);
    ctx.fillStyle = "#a0ffff";
    ctx.fillRect(RIFT_X + 1, y, 10 - wave + flare, 1);
    ctx.fillRect(ENEMY_X + 9 + wave, y, 5, 1);
  }
  ctx.restore();
}

// A low-contrast second skyline, behind the existing rooftops and server racks.
export function paintDistantCity(ctx: CanvasRenderingContext2D) {
  ctx.save();
  for (let i = 0; i < 10; i++) {
    const x = 124 + i * 12;
    const y = 18 + (i * 17 + 7) % 23;
    ctx.fillStyle = "#342d66";
    ctx.fillRect(x, y, 10, FLOOR - y);
    ctx.fillRect(x + 2, y - 3, 5, 3);
    ctx.fillStyle = "#24234c";
    ctx.fillRect(x + 7, y, 3, FLOOR - y);
    ctx.fillStyle = "#615d98";
    ctx.fillRect(x, y, 1, FLOOR - y);
    for (let row = 0; row < 7; row++) {
      if ((i + row * 3) % 5 < 2) continue;
      ctx.fillStyle = (i + row) % 4 ? "#497395" : "#c17e8e";
      ctx.fillRect(x + 2, y + 3 + row * 4, 3, 1);
    }
  }
  ctx.restore();
}

// Small warm lights moving on a distant transit line. Keep the traffic
// behind the monitor and above the foreground racks.
export function drawTransit(ctx: CanvasRenderingContext2D, tick: number) {
  ctx.save();
  ctx.fillStyle = "#17152e";
  ctx.fillRect(162, 34, WIDTH - 162, 2);
  ctx.fillRect(170, 36, 2, 10);
  ctx.fillRect(220, 36, 2, 12);
  for (let car = 0; car < 3; car++) {
    const x = WIDTH - Math.floor(tick / 4) % 190 + car * 13;
    if (x + 12 < 162 || x >= WIDTH) continue;
    ctx.fillStyle = "#242145";
    ctx.fillRect(Math.max(162, x), 30, Math.min(12, x + 12 - 162), 4);
    ctx.fillStyle = "#d69778";
    for (let i = x + 1; i < x + 11; i += 3) {
      if (i >= 162) ctx.fillRect(i, 31, 2, 1);
    }
  }
  ctx.restore();
}

// Stepped pools of reflected light on the scenery and the floor. No blur
// passes or full-screen flashes. The actors are drawn over this layer.
export function drawCombatLight(ctx: CanvasRenderingContext2D, x: number, y: number, color: string, strength: number) {
  ctx.save();
  ctx.fillStyle = color;
  const cx = Math.round(x);
  const cy = Math.round(y);
  for (let i = 3; i > 0; i--) {
    const radius = i * 4;
    ctx.globalAlpha = strength * (0.18 - i * 0.035);
    ctx.fillRect(cx - radius, cy - radius + 3, 2 * radius + 1, 2 * radius - 5);
    ctx.fillRect(cx - radius + 3, cy - radius, 2 * radius - 5, 3);
    ctx.fillRect(cx - radius + 3, cy + radius - 2, 2 * radius - 5, 3);
    ctx.globalAlpha = strength * (0.26 - i * 0.055);
    ctx.fillRect(cx - radius - 2, FLOOR + i * 2, 2 * radius + 5, 1);
  }
  ctx.restore();
}
