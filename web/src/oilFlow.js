// Positions are recorded in the camera plane before the perspective projection.
const MOUTH = [.5, .76];
const SCREEN_MOUTH = .772;
const STEPS = 120;
const SAMPLES = 19;
const DROPLETS_PER_PACKET = 14;
const PACKETS = 15;
const STRIDE = 8;

const central = [MOUTH, [.501, .68], [.51, .55], [.498, .42], [.502, .31], [.488, .227]];
const left = [MOUTH, [.493, .682], [.471, .52], [.449, .40], [.408, .453], [.383, .53],
  [.325, .556], [.283, .489], [.244, .367], [.192, .244], [.132, .15]];
const right = [MOUTH, [.506, .67], [.526, .51], [.55, .38], [.592, .448], [.636, .544],
  [.691, .566], [.739, .489], [.78, .352], [.827, .213], [.89, .125]];

const clamp = (x, max = 1) => Math.min(max, Math.max(0, x));
const ease = x => {
  const t = clamp(x);
  return t * t * (3 - 2 * t);
};

function curve(knots) {
  return Array.from({ length: STEPS + 1 }, (_, step) => {
    const part = step / STEPS * (knots.length - 1);
    const i = Math.min(Math.floor(part), knots.length - 2);
    const t = part - i;
    const a = knots[Math.max(0, i - 1)];
    const b = knots[i], c = knots[i + 1], d = knots[Math.min(i + 2, knots.length - 1)];
    return b.map((v, j) => v + .5 * t * (c[j] - a[j] + t * (2 * a[j] - 5 * v + 4 * c[j] - d[j] +
      t * (3 * (v - c[j]) + d[j] - a[j]))));
  });
}

function seeded(seed) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

function makeChannel(rand, knots, interval, delay) {
  return {
    path: curve(knots), interval, delay,
    packets: Array.from({ length: PACKETS }, () => ({
      timing: rand() * .66,
      speed: .85 + rand() * .31,
      length: .20 + rand() * .24,
      mass: .64 + rand() * .60,
      depth: rand() - .5,
      sway: rand() - .5,
      height: rand() - .5,
      phase: rand() * Math.PI * 2,
      droplets: Array.from({ length: DROPLETS_PER_PACKET }, () => ({
        release: .19 + rand() ** .67 * .79,
        speed: .18 + rand() * .56,
        direction: rand() * Math.PI * 2,
        size: .0018 + rand() ** 2.45 * .009,
        depth: (rand() - .5) * .5,
        gravity: .53 + rand() * .36,
      })),
    })),
  };
}

function packetPoint(path, packet, progress, born) {
  const mark = clamp(progress) * STEPS;
  const index = Math.min(Math.floor(mark), STEPS - 1);
  const a = path[index], b = path[index + 1], mix = mark - index;
  const section = clamp(progress);
  const spread = ease(section * 2.35);
  const exit = Math.max(0, progress - 1);
  const fold = packet.phase + section * 9.5 + born * .7;
  const x = a[0] + (b[0] - a[0]) * mix + spread *
    (.077 * packet.sway + Math.sin(fold) * .017 + Math.sin(fold * 2.4) * .012) + (b[0] - a[0]) * exit * 52;
  const y = a[1] + (b[1] - a[1]) * mix + spread *
    (.095 * packet.height + Math.cos(fold * 1.24) * .025) + (b[1] - a[1]) * exit * 38 + exit * exit * 1.65;
  const z = .10 + spread * (.81 * packet.depth + .26 * Math.sin(fold * .72));
  return [x, y, z];
}

export function createFountain() {
  const rand = seeded(6108);
  const channels = [
    makeChannel(rand, central, .245, 0),
    makeChannel(rand, left, .255, .12),
    makeChannel(rand, right, .269, .21),
  ];
  // Fixed storage covers all packets and loose droplets, including behind the camera plane.
  const buffer = new Float32Array((24 + channels.length * PACKETS * (SAMPLES + DROPLETS_PER_PACKET + 24)) * STRIDE);
  const sprays = [];

  return (time, width, height) => {
    const spanX = Math.min(1, 1600 / width, 1.6 * height / width);
    const spanY = Math.min(.95, (.93 * width + 280) / height);
    const size = spanY / .95;
    let count = 0;

    function put(x, y, z, radius, angle, stretch, weight, roughness) {
      const perspective = 1 / (1 - z * .25);
      const screenX = MOUTH[0] + (x - MOUTH[0]) * spanX * perspective;
      const screenY = SCREEN_MOUTH + (y - MOUTH[1]) * spanY * perspective;
      if (weight < .018 || screenX < -.075 || screenX > 1.075 || screenY < -.075 || screenY > 1.075) return;
      const i = count * STRIDE;
      buffer[i] = screenX;
      buffer[i + 1] = screenY;
      buffer[i + 2] = radius * size * perspective;
      buffer[i + 3] = angle;
      buffer[i + 4] = stretch;
      buffer[i + 5] = weight;
      buffer[i + 6] = .5 + .44 * z;
      buffer[i + 7] = roughness;
      count += 1;
    }

    // The accumulating oil just above the inner rim keeps the outlet anchored.
    const build = ease(time * 4);
    for (let i = 0; i < 13; i += 1) {
      const u = i / 13;
      if (u > ease(time * 3.8)) break;
      const pulse = .7 + .30 * Math.sin(time * 8.6 - u * 5);
      put(.5 + Math.sin(u * 7 - time * 5) * u * .009, .76 - u * .158,
        .12 + .2 * Math.cos(u * 4 - time * 4), (.011 + pulse * .014) * (1 - u * .40),
        -1.57 + .24 * Math.sin(time * 8.2 - u * 9), 1.64 + u * .50, .47 * build, .33);
    }

    sprays.length = 0;
    for (const [channelIndex, channel] of channels.entries()) {
      const cycle = Math.floor((time - channel.delay) / channel.interval);
      for (let index = Math.max(0, cycle - PACKETS + 1); index <= cycle; index += 1) {
        const packet = channel.packets[index % PACKETS];
        const born = channel.delay + (index + packet.timing) * channel.interval;
        const age = time - born;
        if (age <= 0) continue;
        const travel = (channelIndex === 0 ? 1.05 : 1.48) / packet.speed;
        const front = age / travel;
        if (front < 1.40) {
          const length = packet.length * (.8 + .29 * ease(front * 2));
          const spread = ease(front * 2.8);
          const decay = ease((1.42 - front) * 4);
          for (let sample = 0; sample < SAMPLES; sample += 1) {
            const u = sample / (SAMPLES - 1);
            const part = front - u * length;
            if (part <= 0) break;
            const [x, y, z] = packetPoint(channel.path, packet, part, born);
            const [aheadX, aheadY] = packetPoint(channel.path, packet, part + .018, born);
            const angle = Math.atan2((aheadY - y) * spanY * height, (aheadX - x) * spanX * width);
            const shape = Math.sin(Math.PI * (.07 + u * .91));
            const wave = .72 + .26 * Math.sin(u * 9.6 + packet.phase - age * 5.2);
            const radius = (.0038 + (.011 + .017 * wave) * shape) * packet.mass * (.72 + .31 * spread);
            const opacity = (.14 + .14 * shape) * decay * build;
            put(x, y, z, radius, angle + .4 * Math.sin(u * 7 + packet.phase), 1.22 + .83 * shape,
              opacity, .22 + .40 * u);

            // Thin ends curl and separate from the body of the packet.
            if (sample % 3 === 1 && part > .27) {
              const offset = (.004 + .033 * u * spread) * Math.sin(packet.phase + sample * .71 - front * 8);
              const fringeX = x + Math.cos(angle + Math.PI / 2) * offset / spanX;
              const fringeY = y + Math.sin(angle + Math.PI / 2) * offset / spanY;
              put(fringeX, fringeY, z + .08 * Math.cos(sample + time * 2),
                radius * (.39 + .27 * Math.sin(u * 8 + packet.phase) ** 2), angle + offset * 14,
                1.87 + u * 1.10, opacity * .72, .43);
            }
            if ((sample === 6 || sample === 11) && part > .27 && part < .96) {
              const opening = ease((Math.sin(packet.phase + sample * .91 + front * 6) - .08) * 1.3);
              if (opening <= .12) continue;
              const side = Math.cos(packet.phase + sample) > 0 ? 1 : -1;
              for (let section = 1; section <= 6; section += 1) {
                const u = section / 6;
                const turn = angle + side * (1.29 - .67 * u);
                const offset = u * opening * .049;
                put(x + Math.cos(turn) * offset / spanX, y + Math.sin(turn) * offset / spanY,
                  z + u * .12 * side, radius * (1 - .78 * u), turn,
                  1.44 + u * .68, opacity * (.91 - .40 * u), .19 + .32 * u);
              }
            }
          }
        }
        sprays.push({ channel, packet, born, age, travel, channelIndex });
      }
    }

    const streamCount = count;
    for (const { channel, packet, born, age, travel, channelIndex } of sprays) {
      for (const drop of packet.droplets) {
        const flight = age - drop.release * travel;
        if (flight < 0 || flight > 1.7) continue;
        const [originX, originY, originZ] = packetPoint(channel.path, packet, drop.release, born);
        const side = channelIndex === 0 ? Math.sign(Math.cos(drop.direction)) : channelIndex === 1 ? -1 : 1;
        const vx = (Math.cos(drop.direction) * .69 + side * .43) * drop.speed;
        const vy = (Math.sin(drop.direction) * .68 - .36) * drop.speed;
        const x = originX + vx * flight / spanX;
        const y = originY + (vy + drop.gravity * flight * .5) * flight / spanY;
        const fall = vy + drop.gravity * flight;
        const opacity = ease(flight * 30) * ease((1.055 - SCREEN_MOUTH - (y - MOUTH[1]) * spanY) * 4.5) *
          ease((1.74 - flight) * 3);
        put(x, y, originZ + flight * drop.depth, drop.size, Math.atan2(fall * height, vx * width),
          1 + .68 * Math.hypot(fall, vx), .66 * opacity, .18 + .4 * drop.size / .012);
      }
    }

    return { buffer, count, streamCount };
  };
}
