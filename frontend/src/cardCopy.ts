// cloneNode copies a canvas's dimensions but leaves its bitmap blank.
// Drag, flight and purchase copies must also shed any in-progress deal.
export function cardCopy(source: HTMLElement): HTMLElement {
  const copy = source.cloneNode(true) as HTMLElement;
  const originals = source.querySelectorAll("canvas");
  copy.querySelectorAll("canvas").forEach((canvas, index) => {
    const original = originals[index];
    if (original.width && original.height) canvas.getContext("2d")?.drawImage(original, 0, 0);
  });
  copy.querySelector(".card-dealt-back")?.remove();
  copy.classList.remove("is-tilted", "card-drag");
  copy.inert = true;
  copy.setAttribute("aria-hidden", "true");
  return copy;
}
