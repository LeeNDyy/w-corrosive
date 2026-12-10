const pointVertex = `
attribute vec4 point;
attribute vec4 material;
uniform vec2 viewport;
uniform float maxPoint;
varying vec4 shape;
varying vec2 liquid;

void main() {
  gl_Position = vec4(point.x * 2.0 - 1.0, 1.0 - point.y * 2.0, 0.0, 1.0);
  float diameter = point.z * viewport.y * 2.45 * material.x;
  gl_PointSize = clamp(diameter, 2.0, maxPoint);
  shape = vec4(cos(point.w), sin(point.w), material.x, material.y);
  liquid = material.zw;
}`;

const densityFragment = `
precision mediump float;
varying vec4 shape;
varying vec2 liquid;

void main() {
  vec2 p = (gl_PointCoord - 0.5) * 2.45;
  vec2 axis = shape.xy;
  vec2 offset = vec2(dot(p, axis), dot(p, vec2(-axis.y, axis.x)) * shape.z);
  float k = max(0.0, 1.0 - dot(offset, offset));
  float d = k * k * shape.w * 0.37;
  float front = d * (0.25 + 0.82 * liquid.x * liquid.x);
  gl_FragColor = vec4(d, front, front * liquid.x, front * liquid.y);
}`;

const quadVertex = `
attribute vec2 vertex;
varying vec2 uv;
void main() {
  gl_Position = vec4(vertex, 0.0, 1.0);
  uv = vertex * 0.5 + 0.5;
}`;

const oilFragment = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 uv;
uniform sampler2D field;
uniform sampler2D environment;
uniform vec2 pixel;
uniform float lightBoost;

float volume(vec4 fragment) {
  float thickness = sqrt(fragment.r * 1.7);
  float depth = fragment.b / max(0.024, fragment.g);
  return thickness * (0.69 + 0.31 * depth);
}

vec3 reflection(vec3 direction, float spread) {
  vec2 map = vec2(0.5 + direction.x * .46, 0.24 + direction.y * .57);
  vec2 patch = vec2(spread, spread * .67);
  vec3 horizon = texture2D(environment, map).rgb * .48
    + texture2D(environment, map - patch).rgb * .26
    + texture2D(environment, map + patch).rgb * .26;
  return horizon * vec3(1.0, .985, .955);
}

void main() {
  vec4 d = texture2D(field, uv);
  float opacity = smoothstep(0.016, 0.058, d.r);
  if (opacity < 0.01) discard;

  vec2 across = vec2(pixel.x * 3.0, 0.0);
  vec2 above = vec2(0.0, pixel.y * 3.0);
  float ne = volume(texture2D(field, uv + across + above));
  float nw = volume(texture2D(field, uv - across + above));
  float se = volume(texture2D(field, uv + across - above));
  float sw = volume(texture2D(field, uv - across - above));
  float dx = .5 * (volume(texture2D(field, uv + across)) - volume(texture2D(field, uv - across))) +
    .25 * (ne + se - nw - sw);
  float dy = .5 * (volume(texture2D(field, uv + above)) - volume(texture2D(field, uv - above))) +
    .25 * (ne + nw - se - sw);
  float height = volume(d);
  float roughness = clamp(d.a / max(d.g, .012), .14, .7);
  vec3 n = normalize(vec3(-dx * 4.0, -dy * 4.0, .75 + .21 * height));
  vec3 view = normalize(vec3((.5 - uv.x) * .23, (.52 - uv.y) * .18, 1.0));
  vec3 ray = reflect(-view, n);
  float fresnel = .052 + .66 * pow(1.0 - max(dot(n, view), 0.0), 4.0);
  vec3 ambient = reflection(ray, .021 + roughness * .045);
  vec3 sky = normalize(vec3(-0.41, 0.73, 0.70));
  vec3 sun = normalize(vec3(0.75, -0.18, 0.72));
  float wet = pow(max(dot(n, sky), 0.0), 12.0 - roughness * 5.0);
  float warm = pow(max(dot(n, sun), 0.0), 20.0 - roughness * 8.0);
  vec3 body = vec3(.014, .012, .010) + (.04 + .96 * fresnel) * ambient;
  body += lightBoost * (wet * vec3(.60, .614, .64) + warm * vec3(.41, .294, .188));
  body += fresnel * vec3(.108, .10, .086);
  gl_FragColor = vec4(body, opacity);
}`;

function makeProgram(gl, vertex, fragment) {
  const shaders = [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]].map(([type, code]) => {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, code);
    gl.compileShader(shader);
    return shader;
  });
  const program = gl.createProgram();
  for (const shader of shaders) gl.attachShader(program, shader);
  gl.linkProgram(program);
  for (const shader of shaders) gl.deleteShader(shader);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return null;
  }
  return program;
}

export function makeOilSurface(canvas, onLightReady) {
  const gl = canvas.getContext('webgl', {
    alpha: true, premultipliedAlpha: false, antialias: false, depth: false,
  });
  if (!gl) return null;
  const density = makeProgram(gl, pointVertex, densityFragment);
  const surface = makeProgram(gl, quadVertex, oilFragment);
  if (!density || !surface) {
    if (density) gl.deleteProgram(density);
    if (surface) gl.deleteProgram(surface);
    return null;
  }

  const maxPoint = gl.getParameter(gl.ALIASED_POINT_SIZE_RANGE)[1];
  const viewUniform = gl.getUniformLocation(density, 'viewport');
  const maxPointUniform = gl.getUniformLocation(density, 'maxPoint');
  const lightUniform = gl.getUniformLocation(surface, 'lightBoost');
  const pixelUniform = gl.getUniformLocation(surface, 'pixel');
  const environmentUniform = gl.getUniformLocation(surface, 'environment');
  const point = gl.getAttribLocation(density, 'point');
  const material = gl.getAttribLocation(density, 'material');
  const vertex = gl.getAttribLocation(surface, 'vertex');
  const particles = gl.createBuffer();
  const quad = gl.createBuffer();
  const target = gl.createFramebuffer();
  const texture = gl.createTexture();
  const environment = gl.createTexture();
  gl.bindBuffer(gl.ARRAY_BUFFER, quad);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  for (const image of [texture, environment]) {
    gl.bindTexture(gl.TEXTURE_2D, image);
    for (const [parameter, value] of [
      [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
      [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
    ]) gl.texParameteri(gl.TEXTURE_2D, parameter, value);
  }
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE,
    new Uint8Array([117, 107, 95, 255]));
  const panorama = new Image();
  panorama.onload = () => {
    if (gl.isContextLost()) return;
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, environment);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, panorama);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.activeTexture(gl.TEXTURE0);
    onLightReady();
  };
  panorama.src = '/oilfield-dusk.webp';
  gl.bindFramebuffer(gl.FRAMEBUFFER, target);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
  gl.clearColor(0, 0, 0, 0);
  let width, height;

  return {
    paint({ buffer, count }, boost) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, target);
      if (width !== canvas.width || height !== canvas.height) {
        width = canvas.width;
        height = canvas.height;
        gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        gl.viewport(0, 0, width, height);
      }
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      gl.useProgram(density);
      gl.uniform2f(viewUniform, width, height);
      gl.uniform1f(maxPointUniform, maxPoint);
      gl.bindBuffer(gl.ARRAY_BUFFER, particles);
      gl.bufferData(gl.ARRAY_BUFFER, buffer.subarray(0, count * 8), gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(point);
      gl.vertexAttribPointer(point, 4, gl.FLOAT, false, 32, 0);
      gl.enableVertexAttribArray(material);
      gl.vertexAttribPointer(material, 4, gl.FLOAT, false, 32, 16);
      gl.drawArrays(gl.POINTS, 0, count);
      gl.disableVertexAttribArray(point);
      gl.disableVertexAttribArray(material);

      gl.disable(gl.BLEND);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(surface);
      gl.uniform2f(pixelUniform, 1 / width, 1 / height);
      gl.uniform1f(lightUniform, boost);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, environment);
      gl.uniform1i(environmentUniform, 1);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.bindBuffer(gl.ARRAY_BUFFER, quad);
      gl.enableVertexAttribArray(vertex);
      gl.vertexAttribPointer(vertex, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.disableVertexAttribArray(vertex);
    },
    dispose() {
      panorama.onload = null;
      gl.deleteTexture(environment);
      gl.deleteTexture(texture);
      gl.deleteFramebuffer(target);
      gl.deleteBuffer(quad);
      gl.deleteBuffer(particles);
      gl.deleteProgram(density);
      gl.deleteProgram(surface);
    },
  };
}

export function makeOilSprites(canvas) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  const sprite = document.createElement('canvas');
  sprite.width = sprite.height = 64;
  const brush = sprite.getContext('2d');
  brush.beginPath();
  brush.arc(32, 32, 29, 0, Math.PI * 2);
  const light = brush.createRadialGradient(21, 17, 1, 32, 32, 32);
  light.addColorStop(0, '#afa093');
  light.addColorStop(.24, '#443930');
  light.addColorStop(.53, '#15120f');
  light.addColorStop(.88, '#0f0d0b');
  light.addColorStop(1, '#4b3b32');
  brush.fillStyle = light;
  brush.fill();
  return {
    paint({ buffer, count }, boost) {
      const { width, height } = canvas;
      ctx.clearRect(0, 0, width, height);
      ctx.filter = boost > 1 ? 'brightness(1.24)' : 'none';
      for (let i = 0; i < count * 8; i += 8) {
        const [x, y, radius, angle, stretch, weight] = buffer.subarray(i, i + 6);
        const r = Math.max(.65, radius * height);
        ctx.save();
        ctx.translate(x * width, y * height);
        ctx.rotate(angle);
        ctx.globalAlpha = Math.min(1, weight * 1.85);
        ctx.drawImage(sprite, -r * stretch, -r, r * 2 * stretch, r * 2);
        ctx.restore();
      }
    },
    dispose() {},
  };
}
