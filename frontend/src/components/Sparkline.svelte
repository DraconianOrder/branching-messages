<script lang="ts">
  // Frontier size over the last rounds, plus "now". Small and quiet.
  interface Point {
    label: string;
    value: number;
    now?: boolean;
  }
  let { points }: { points: Point[] } = $props();

  const W = 260;
  const H = 64;
  const PAD = { l: 22, r: 14, t: 14, b: 18 };

  const geo = $derived.by(() => {
    const vals = points.map((p) => p.value);
    const max = Math.max(1, ...vals);
    const min = Math.min(0, ...vals);
    const n = points.length;
    const x = (i: number) => (n <= 1 ? W / 2 : PAD.l + (i * (W - PAD.l - PAD.r)) / (n - 1));
    const y = (v: number) => PAD.t + (1 - (v - min) / (max - min || 1)) * (H - PAD.t - PAD.b);
    return { pts: points.map((p, i) => ({ ...p, x: x(i), y: y(p.value) })) };
  });
</script>

<svg viewBox="0 0 {W} {H}" width={W} height={H} role="img" aria-label={"Frontier size: " + points.map((p) => `${p.label} ${p.value}`).join(", ")}>
  <line x1={PAD.l} x2={W - PAD.r} y1={H - PAD.b} y2={H - PAD.b} class="base" />
  {#if geo.pts.length > 1}
    <polyline points={geo.pts.map((p) => `${p.x},${p.y}`).join(" ")} class="line" />
  {/if}
  {#each geo.pts as p, i (i)}
    <circle cx={p.x} cy={p.y} r={p.now ? 4.5 : 3} class:now={p.now} />
    <text x={p.x} y={p.y - 7} class="val" text-anchor="middle">{p.value}</text>
    <text x={p.x} y={H - 4} class="lab" text-anchor="middle">{p.label}</text>
  {/each}
</svg>

<style>
  svg {
    display: block;
    overflow: visible;
    max-width: 100%;
    height: auto;
  }
  .base {
    stroke: var(--rule);
  }
  .line {
    fill: none;
    stroke: var(--muted);
    stroke-width: 1.5;
  }
  circle {
    fill: var(--surface);
    stroke: var(--muted);
    stroke-width: 1.5;
  }
  circle.now {
    fill: var(--hl);
    stroke: var(--text);
  }
  .val {
    font-family: var(--font-mono);
    font-size: 10px;
    fill: var(--text);
  }
  .lab {
    font-family: var(--font-ui);
    font-size: 9px;
    fill: var(--faint);
  }
</style>
