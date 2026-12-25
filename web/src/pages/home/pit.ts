/** The physics of the ball pit: round bodies with gravity, bounce, friction and spin, between two walls and a floor. The top is open. */
export interface Ball {
  x: number; y: number; vx: number; vy: number; r: number; mass: number
  /** Turn in radians, and how fast it turns. */
  a: number; w: number
  /** Balls with a name turn themselves upright, so it can be read. */
  named: boolean
  /** Only balls in the same row touch: 0 is the back row, 1 the front. */
  row: 0 | 1
  /** Squeezed by the last hit: how much, and in which direction. */
  soft: number; toward: number
  /** Seconds until it is dropped in. */
  wait: number
  /** Where it was before this step. */
  px?: number; py?: number
}
export interface Pit { width: number; height: number; corner: number; balls: Ball[]; held?: { ball: Ball; x: number; y: number } }

const GRAVITY = 1900, BOUNCE = .62, GRIP = .12, FASTEST = 2300, STEPS = 6

function hit(b: Ball, nx: number, ny: number, deep: number, o?: Ball) {
  const mb = 1 / b.mass, mo = o ? 1 / o.mass : 0, all = mb + mo
  const push = Math.max(0, deep - .3) * .45 / all
  b.x += nx * push * mb; b.y += ny * push * mb
  if (o) { o.x -= nx * push * mo; o.y -= ny * push * mo }
  // Speed of b against the other at the point where they touch, along the line between them and across it
  const tx = -ny, ty = nx
  const rx = b.vx - (o?.vx ?? 0), ry = b.vy - (o?.vy ?? 0)
  const into = rx * nx + ry * ny
  if (into >= 0) return
  const j = -(1 + (into < -70 ? BOUNCE : 0)) * into / all
  const slip = rx * tx + ry * ty - b.w * b.r - (o ? o.w * o.r : 0)
  const f = Math.max(-GRIP * j, Math.min(GRIP * j, -slip / (3 * all)))
  b.vx += (nx * j + tx * f) * mb; b.vy += (ny * j + ty * f) * mb
  b.w -= 2 * f * mb / b.r
  if (o) { o.vx -= (nx * j + tx * f) * mo; o.vy -= (ny * j + ty * f) * mo; o.w -= 2 * f * mo / o.r }
  const soft = Math.min(.16, -into / 5200)
  if (into < -160) for (const s of o ? [b, o] : [b]) if (soft > s.soft) { s.soft = soft; s.toward = Math.atan2(ny, nx) }
}

/** Moves everything on by dt seconds. Returns the speed of the fastest ball, so the caller can rest when nothing moves. */
export function step(pit: Pit, dt: number) {
  const { balls, width, height, corner, held } = pit, h = dt / STEPS
  for (const b of balls) if (b.wait > 0) b.wait -= dt
  const live = balls.filter(b => b.wait <= 0)
  for (let s = 0; s < STEPS; s++) {
    for (const b of live) {
      b.vy += GRAVITY * h
      if (held?.ball === b) { b.vx = (held.x - b.x) * 20; b.vy = (held.y - b.y) * 20 }
      if (b.named) b.w += (-150 * Math.sin(b.a) - 6 * b.w) * h
      else b.w *= 1 - .6 * h
      const v = Math.hypot(b.vx, b.vy)
      // A slow ball loses the rest of its speed sooner, so the pit comes to rest
      if (v < 60) { b.vx *= 1 - 5 * h; b.vy *= 1 - 5 * h }
      if (v > FASTEST) { b.vx *= FASTEST / v; b.vy *= FASTEST / v }
      b.px = b.x; b.py = b.y
      b.x += b.vx * h; b.y += b.vy * h; b.a += b.w * h
      b.soft *= 1 - 9 * h
    }
    for (let i = 0; i < live.length; i++) {
      const b = live[i]
      for (let k = i + 1; k < live.length; k++) {
        const o = live[k]
        if (o.row !== b.row) continue
        const dx = b.x - o.x, reach = b.r + o.r
        if (dx > reach || dx < -reach) continue
        const dy = b.y - o.y, d2 = dx * dx + dy * dy
        if (d2 >= reach * reach || d2 === 0) continue
        const d = Math.sqrt(d2)
        hit(b, dx / d, dy / d, reach - d, o)
      }
      if (b.x < b.r) hit(b, 1, 0, b.r - b.x)
      if (b.x > width - b.r) hit(b, -1, 0, b.x + b.r - width)
      if (b.y > height - b.r) hit(b, 0, -1, b.y + b.r - height)
      // The two round corners at the bottom
      const cx = b.x < corner ? corner : b.x > width - corner ? width - corner : 0, cy = height - corner
      if (cx && b.y > cy && b.r < corner) {
        const dx = cx - b.x, dy = cy - b.y, d = Math.hypot(dx, dy)
        if (d > corner - b.r) hit(b, dx / d, dy / d, d - corner + b.r)
      }
    }
    // A ball held up by others keeps only the speed it really moved with. Without this a pile trembles for ever.
    for (const b of live) if (b.vx * b.vx + b.vy * b.vy < 170 * 170 && held?.ball !== b) {
      const k = 1 - 1.5 * h
      b.vx = (b.x - b.px!) / h * k; b.vy = (b.y - b.py!) / h * k
    }
  }
  return live.length < balls.length ? FASTEST : live.reduce((n, b) => Math.max(n, Math.hypot(b.vx, b.vy), Math.abs(b.w) * 24), 0)
}
