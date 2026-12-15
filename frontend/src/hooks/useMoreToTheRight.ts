import { useEffect, useState, type RefObject } from "react";

// Whether `ref`'s row scrolls on to the right of what it shows - for a hint
// that a swiping row (the hand on a phone) has more in it. `key` changes
// whenever the row's content does.
export function useMoreToTheRight(ref: RefObject<HTMLElement | null>, key: unknown): boolean {
  const [more, setMore] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => setMore(el.scrollLeft + el.clientWidth < el.scrollWidth - 4);
    check();
    el.addEventListener("scroll", check, { passive: true });
    const observer = new ResizeObserver(check);
    observer.observe(el);
    return () => {
      el.removeEventListener("scroll", check);
      observer.disconnect();
    };
  }, [ref, key]);
  return more;
}
