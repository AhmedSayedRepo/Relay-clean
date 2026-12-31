// Small motions for what changes on a page that refreshes by itself.
// Quick and one at a time; styles.css switches them all off for reduced motion.
import { useEffect, useState } from "react";
import { Icon } from "./components/Brand";

const COUNT_MS = 600;

export function reducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/** Counts from `from` to `to`; with no `from` (a normal load) it is just `to`. */
export function useCountUp(from: number | null, to: number): number {
  const [frame, setFrame] = useState<{ to: number; value: number } | null>(null);
  const moves = from !== null && Number.isFinite(from) && from !== to && !reducedMotion();
  useEffect(() => {
    if (!moves || from === null) return;
    let id = 0;
    const start = performance.now();
    const step = (now: number) => {
      const done = Math.min(1, Math.max(0, (now - start) / COUNT_MS));
      const value = done === 1 ? to : Math.round((from + (to - from) * (1 - (1 - done) ** 3)) * 100) / 100;
      setFrame({ to, value });
      if (done < 1) id = window.requestAnimationFrame(step);
    };
    id = window.requestAnimationFrame(step);
    return () => window.cancelAnimationFrame(id);
  }, [moves, from, to]);
  if (!moves) return to;
  return frame && frame.to === to ? frame.value : from;
}

/** A count that rolls into place when a refresh changes it. */
export function Rolled({ value, was }: { value: number; was: number | null }) {
  if (was === null || was === value) return <>{value}</>;
  return <span key={value} className="rolled">{value}</span>;
}

/** An SMS just confirmed a receipt: the two meet and become one tick. */
export function MatchMark() {
  return (
    <span className="match-mark" aria-hidden="true">
      <span className="match-half match-receipt"><Icon name="receipt" size={15} /></span>
      <span className="match-half match-sms"><Icon name="bankSms" size={15} /></span>
      <span className="match-done"><Icon name="check" size={17} /></span>
    </span>
  );
}
