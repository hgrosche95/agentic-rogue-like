// Sprites sit on the same baseline in the decision and its aftermath.
const sprites = {
  chest: [
    "..kkkkkkkkkk..", ".kyyooooooyyk.", "kywoooooooowyk", "kyobbbbbbbboyk",
    "kyobbbbbbbboyk", "kYYYYYYYYYYYYk", "kbbbkYYYYkbbbk", "kyobkykkykboyk",
    "kyobkkyykkboyk", "kyobbbbbbbboyk", "kyyyyyyyyyyyyk", ".kkkkkkkkkkkk.",
  ],
  path: [
    "......kk......", ".....kyok.....", ".kkkkkkkkkkk..", ".kyyyyyyyyyyk.",
    ".kboooooooooyk", ".kkkkkkkkkkk..", ".....kyok.....", "..kkkkkkkkkkk.",
    ".kcccccccccck.", "kcddddddddddk.", ".kkkkkkkkkkkk.", ".....kyok.....",
    ".....kyok.....", "....kkbbkk....",
  ],
  traveler: [
    "...kkkkk.....", "..kvvvvpk....", ".kvppppppk...", ".kpkcckckk...",
    ".kppkkkkpkyk.", "..krrrrkkoyyk", ".kvprrppkyoyk", "kvvppprpkybbk",
    "kvpppppkkoyyk", "kpppppkkkbbbk", ".kkdkkdkkkkk.", "..kkk.kkk....",
  ],
  altar: [
    "......w.......", ".....wrr......", "....wrrrr.....", ".....rrr......",
    "......r.......", "..............", "k............k", "krkkkkkkkkkkrk",
    "krrrrrrrrrrrrk", ".kppppppppppk.", "..kvdrrrrdvk..", "..kvdprrpdvk..",
    "..kvdppppdvk..", ".kvvvvvvvvvvk.", "kkkkkkkkkkkkkk",
  ],
  cart: [
    ".kk...kk......", ".kykkkyok..kk.", ".koyyoooykkok.", "kkbbbbbbbbyyk.",
    "kyyyyyyyyyyyyk", "kobbobbobbobok", ".kyyyyyyyyyyk.", "..kkkbbkkk....",
    ".kyoykkyoyk...", ".kokokkokok...", ".kyoykkyoyk...", "..kkk..kkk....",
  ],
  hermit: [
    "....kkkk....yy", "...kvvvpk..kok", "..kvvvvppk.ko.", ".kvppppppk.ko.",
    ".kpkcycykk.ko.", "..kwwwwwk..ko.", ".kvkwwwkpk.ko.", ".kvpkwkppkkyo.",
    ".kvppwpppkyyo.", ".kvppppppk.ko.", "kvvpppppppkko.", "kkkkkkkkkkkko.",
  ],
  mirror: [
    "....kkkkkk....", "..kkyyyyyykk..", ".kyyccwwccyyk.", ".kyccwwkcccyk.",
    ".kycwwkccddyk.", ".kywwcckkddyk.", ".kywcckddkdyk.", ".kycckddddkyk.",
    ".kyckddddddyk.", ".kycdddddddyk.", ".kyyddddddyyk.", "..kkyyyyyykk..",
    "....kobbok....", "..kkyyyyyykk..",
  ],
  clearing: [
    "......cc......", ".....cyyc.....", "......cc......", "..............",
    ".cc.......ccc.", ".cgc.....cggc.", "..cgg...cggc..", "...cgg.gggc...",
    ".gg..gggg..gg.", "..gggggggggg..", "....gggggg....", ".dddddddddddd.",
  ],
  rift: [
    "......ww......", ".....wccw.....", "....wcvvcw....", "...wcvppvcw...",
    "..wcvppppvcw..", "..wcvpkkpvcw..", ".wcvppkkppvcw.", ".wcvpkkkkpvcw.",
    "..wcvpkkpvcw..", "..wcvppppvcw..", "...wcvppvcw...", "....wcvvcw....",
    ".....wccw.....", "......ww......",
  ],
};

export type Motif = keyof typeof sprites;
export type Anomaly = { motif: Motif; state: "idle" | "active" | "gain" | "loss" | "mixed" | "neutral" };

// The API supplies free text, including generated events without a fixed room id.
export function motifFor(description: string): Motif {
  const match = description.match(/\b(chest|shortcut|travell?er|altar|cart|hermit|mirror|clearing)\b/i);
  const word = match?.[0].toLowerCase();
  if (word === "shortcut") return "path";
  if (word === "traveller") return "traveler";
  return word && Object.hasOwn(sprites, word) ? word as Motif : "rift";
}

const colors: Record<string, string> = {
  k: "#110e23", p: "#493372", v: "#9967e3", w: "#fff5db", r: "#fc4566",
  c: "#79fff1", d: "#337299", g: "#46be90", y: "#ffca62", o: "#bd6535", b: "#683336",
};
const light = { idle: "#ba8aff", active: "#ffe08a", gain: "#74ffd0", loss: "#ff5975", mixed: "#ffc565", neutral: "#9db4e9" };

export function drawAnomaly(g: CanvasRenderingContext2D, scene: Anomaly, frame: number) {
  const rect = (x: number, y: number, w: number, h: number, color: string) => {
    g.fillStyle = color;
    g.fillRect(x, y, w, h);
  };
  const accent = light[scene.state];
  const active = scene.state === "active";
  const resolved = !active && scene.state !== "idle";
  // A flooded transit station below the skyline.
  rect(0, 0, 240, 56, "#171331");
  for (let i = 0; i < 7; i++) rect(0, 6 + i * 5, 240, 5, accent + "0c");
  for (let i = 0; i < 42; i++) rect((i * 43) % 240, (i * 17) % 24, 1, 1, "#e0baff88");
  for (let x = 0; x < 240; x += 8) {
    const y = 12 + (x * 3) % 19;
    rect(x, y, 7, 26, "#292145");
    rect(x + 2, y - 3, 1, 3, "#292145");
    for (let j = y + 2; j < 36; j += 4) rect(x + 2, j, 2, 1, j % 3 ? "#544782" : "#ffa874");
  }
  rect(0, 35, 240, 21, "#141127");
  for (const x of [18, 52, 184, 218]) {
    rect(x, 0, 6, 40, "#100d20");
    rect(x + 1, 4, 1, 31, "#483565");
    rect(x - 2, 32, 10, 8, "#211938");
    rect(x + 2, 8, 2, 7, accent);
    rect(x - 3, 6, 12, 12, accent + "18");
  }
  rect(0, 0, 240, 3, "#0b091c");
  rect(0, 40, 240, 2, "#614876");
  for (let i = 0; i < 28; i++) rect((i * 29 + frame % 4) % 240, 44 + i % 11, 6, 1, "#463161");
  for (let i = 0; i < 6; i++) {
    rect(130 + i * 2, 43 + i * 2, 35 - i * 4, 1, accent + "55");
    rect(123 + i * 3, 7 + i * 3, 48 - i * 6, 33 - i * 3, accent + "0b");
  }
  const sprite = (rows: string[], x: number, bottom: number, scale: number) => {
    rows.forEach((row, j) => [...row].forEach((pixel, i) => {
      if (pixel !== ".") rect(x + i * scale, bottom + (j - rows.length) * scale, scale, scale, colors[pixel]);
    }));
  };
  sprite(sprites[scene.motif], 133, 40, 2);
  // A scout with a handheld scanner. A lit scan line links the focused reply to the object.
  sprite(["..kkkkk..", ".kwwwwwk.", "kwwwkkkck", ".kwkcckck", "..kkookk.", ".kwwwwkk.", "kppkwwkyk",
    "kppkwkkck", ".kkwwwkk.", ".kwwwwwk.", "..kdkkdk.", "..kk.kkk."], active ? 79 : 76, 40, 2);
  if (active) {
    rect(97, 30, 34, 1, accent);
    rect(131, 10, 31, 1, accent);
    rect(131, 10, 1, 30, accent);
    rect(162, 10, 1, 30, accent);
    rect(132, 12 + frame % 9 * 3, 30, 1, accent + "99");
  }
  for (let i = 0; i < (resolved ? 18 : 8); i++) {
    const rise = (frame * 2 + i * 11) % 32;
    rect(121 + (i * 17) % 52, 38 - rise, 1, i % 2 + 1, accent);
  }
}
