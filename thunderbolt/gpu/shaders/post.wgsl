// Full-screen passes: bloom, ambient occlusion, the composite (blur, tonemap, grade) and the final
// anti-aliased output with the pygame HUD on top.
struct VOut { @builtin(position) clip: vec4<f32>, @location(0) uv: vec2<f32> };

@vertex fn vs_main(@builtin(vertex_index) i: u32) -> VOut {
  var p = array<vec2<f32>, 3>(vec2<f32>(-1.0, -1.0), vec2<f32>(3.0, -1.0), vec2<f32>(-1.0, 3.0));
  var o: VOut;
  o.clip = vec4<f32>(p[i], 0.0, 1.0);
  o.uv = vec2<f32>(p[i].x * 0.5 + 0.5, 0.5 - p[i].y * 0.5);
  return o;
}

@group(1) @binding(0) var scene_tex: texture_2d<f32>;   // the pass input
@group(1) @binding(1) var scene_samp: sampler;
@group(1) @binding(2) var bloom_tex: texture_2d<f32>;
@group(1) @binding(3) var ui_tex: texture_2d<f32>;
@group(1) @binding(4) var depth_tex: texture_depth_2d;
@group(1) @binding(5) var ao_tex: texture_2d<f32>;

const LUMA: vec3<f32> = vec3<f32>(0.2126, 0.7152, 0.0722);
const GAMMA: f32 = 2.2;
const AO_SAMPLES: i32 = 8;
const AO_RADIUS_M: f32 = 2.4;
const AO_MAX_RADIUS_PX: f32 = 48.0;
const AO_BIAS: f32 = 0.14;            // ignores the slope of a flat surface seen at a grazing angle
const AO_STRENGTH: f32 = 1.7;
const AO_FADE_FROM_M: f32 = 250.0;    // depth is too coarse for contact shading beyond this
const AO_FADE_TO_M: f32 = 600.0;
const GOLDEN_ANGLE: f32 = 2.399963;
const BLOOM_STRENGTH: f32 = 0.55;
const SPEED_STREAK: f32 = 0.07;       // length of the speed streaks at the screen edge, in screen heights
const SPEED_TAPS: i32 = 6;
const FXAA_SPAN: f32 = 8.0;
const FXAA_REDUCE_MUL: f32 = 0.125;
const FXAA_REDUCE_MIN: f32 = 0.0078125;
const FXAA_EDGE_MIN: f32 = 0.03;      // flatter neighbourhoods than this are left alone ...
const FXAA_EDGE_SHARE: f32 = 0.08;    // ... as are ones this small a share of their brightest pixel
const GRAIN: f32 = 0.018;

// --- bloom ----------------------------------------------------------------------------------
@fragment fn fs_bright(i: VOut) -> @location(0) vec4<f32> {
  let c = textureSample(scene_tex, scene_samp, i.uv).rgb;
  let lum = dot(c, LUMA);
  let k = max(lum - 1.0, 0.0) / max(lum, 1e-4);
  return vec4<f32>(c * k, 1.0);
}

fn blur(uv: vec2<f32>, dir: vec2<f32>) -> vec3<f32> {
  let texel = dir / vec2<f32>(textureDimensions(scene_tex));
  var acc = textureSample(scene_tex, scene_samp, uv).rgb * 0.227;
  let w = array<f32, 4>(0.194, 0.121, 0.054, 0.016);
  for (var k = 1; k <= 4; k = k + 1) {
    let o = texel * f32(k) * 1.5;
    acc = acc + textureSample(scene_tex, scene_samp, uv + o).rgb * w[k - 1];
    acc = acc + textureSample(scene_tex, scene_samp, uv - o).rgb * w[k - 1];
  }
  return acc;
}
@fragment fn fs_blur_h(i: VOut) -> @location(0) vec4<f32> { return vec4<f32>(blur(i.uv, vec2<f32>(1.0, 0.0)), 1.0); }
@fragment fn fs_blur_v(i: VOut) -> @location(0) vec4<f32> { return vec4<f32>(blur(i.uv, vec2<f32>(0.0, 1.0)), 1.0); }

// --- ambient occlusion (half resolution, from depth alone) ------------------------------------
fn view_position(px: vec2<i32>, dims: vec2<f32>) -> vec3<f32> {
  let z = frame.proj[3][2] / (textureLoad(depth_tex, px, 0) - frame.proj[2][2]);
  let uv = (vec2<f32>(px) + 0.5) / dims;
  let ndc = vec2<f32>(uv.x * 2.0 - 1.0, 1.0 - uv.y * 2.0);
  return vec3<f32>(ndc.x * frame.screen.y / frame.screen.x, (ndc.y - frame.screen.z) / frame.screen.x, 1.0) * z;
}

// Surface normal in view space from the depth of the neighbours, taking the nearer side at edges.
fn view_normal(px: vec2<i32>, p: vec3<f32>, last: vec2<i32>, dims: vec2<f32>) -> vec3<f32> {
  let right = view_position(min(px + vec2<i32>(2, 0), last), dims);
  let left = view_position(max(px - vec2<i32>(2, 0), vec2<i32>(0)), dims);
  let down = view_position(min(px + vec2<i32>(0, 2), last), dims);
  let up = view_position(max(px - vec2<i32>(0, 2), vec2<i32>(0)), dims);
  let dx = select(right - p, p - left, abs(left.z - p.z) < abs(right.z - p.z));
  let dy = select(down - p, p - up, abs(up.z - p.z) < abs(down.z - p.z));
  return normalize(cross(dx, dy));
}

@fragment fn fs_occlusion(i: VOut) -> @location(0) vec4<f32> {
  let size = vec2<i32>(textureDimensions(depth_tex));
  let dims = vec2<f32>(size);
  let last = size - vec2<i32>(1);
  let px = min(vec2<i32>(i.clip.xy * 2.0), last);
  if (textureLoad(depth_tex, px, 0) >= 0.99999) {
    return vec4<f32>(1.0);
  }
  let p = view_position(px, dims);
  let reach = 1.0 - smoothstep(AO_FADE_FROM_M, AO_FADE_TO_M, p.z);
  if (reach <= 0.0) {
    return vec4<f32>(1.0);
  }
  let n = view_normal(px, p, last, dims);
  let radius_px = min(AO_RADIUS_M * frame.screen.x * dims.y * 0.5 / p.z, AO_MAX_RADIUS_PX);
  let spin = fract(52.9829189 * fract(dot(i.clip.xy, vec2<f32>(0.06711056, 0.00583715)))) * 6.2832;
  var occluded = 0.0;
  for (var k = 0; k < AO_SAMPLES; k = k + 1) {
    let angle = f32(k) * GOLDEN_ANGLE + spin;
    let r = sqrt((f32(k) + 0.5) / f32(AO_SAMPLES)) * radius_px;
    let tap = clamp(px + vec2<i32>(vec2<f32>(cos(angle), sin(angle)) * r), vec2<i32>(0), last);
    let v = view_position(tap, dims) - p;
    let dist = length(v) + 1e-4;
    let in_range = 1.0 - smoothstep(AO_RADIUS_M * 0.7, AO_RADIUS_M * 1.8, dist);
    occluded = occluded + max(dot(v, n) / dist - AO_BIAS, 0.0) * in_range;
  }
  let ao = clamp(1.0 - occluded / f32(AO_SAMPLES) * AO_STRENGTH, 0.0, 1.0);
  return vec4<f32>(mix(1.0, ao, reach * smoothstep(1.0, 3.0, radius_px)));
}

// 4x4 box blur from four bilinear taps: hides the sampling pattern.
@fragment fn fs_occlusion_blur(i: VOut) -> @location(0) vec4<f32> {
  let texel = 1.0 / vec2<f32>(textureDimensions(scene_tex));
  var acc = 0.0;
  for (var y = -1; y <= 1; y = y + 2) {
    for (var x = -1; x <= 1; x = x + 2) {
      acc = acc + textureSampleLevel(scene_tex, scene_samp, i.uv + vec2<f32>(f32(x), f32(y)) * texel, 0.0).r;
    }
  }
  return vec4<f32>(acc * 0.25);
}

// --- composite --------------------------------------------------------------------------------
fn aces(x: vec3<f32>) -> vec3<f32> {
  let a = 2.51; let b = 0.03; let c = 2.43; let d = 0.59; let e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), vec3<f32>(0.0), vec3<f32>(1.0));
}

// The scene, streaked outwards from the vanishing point when the missile is moving fast.
fn scene_colour(uv: vec2<f32>) -> vec3<f32> {
  let speed = frame.sky_top.w;
  if (speed < 0.01) {
    return textureSampleLevel(scene_tex, scene_samp, uv, 0.0).rgb;
  }
  let from_centre = uv - vec2<f32>(0.5, 0.5 - frame.screen.z * 0.5);
  let edge = smoothstep(0.18, 0.8, length(from_centre * vec2<f32>(frame.screen.y, 1.0)));
  let step_uv = from_centre * (speed * SPEED_STREAK * edge / f32(SPEED_TAPS - 1));
  var acc = vec3<f32>(0.0);
  for (var k = 0; k < SPEED_TAPS; k = k + 1) {
    acc = acc + textureSampleLevel(scene_tex, scene_samp, uv - step_uv * f32(k), 0.0).rgb;
  }
  return acc / f32(SPEED_TAPS);
}

// Saturation, contrast and a split tone (one tint for the darks, one for the lights), on display values.
fn grade(display: vec3<f32>) -> vec3<f32> {
  let lum = dot(display, LUMA);
  var c = mix(vec3<f32>(lum), display, frame.grade.x);
  c = (c - vec3<f32>(0.5)) * frame.grade.y + vec3<f32>(0.5);
  c = c * mix(frame.tint_shadow.rgb, frame.tint_high.rgb, smoothstep(0.0, 1.0, lum));
  return clamp(c, vec3<f32>(0.0), vec3<f32>(1.0));
}

// Writes display-encoded (gamma) colour, which is what the anti-aliasing pass wants to work on.
@fragment fn fs_composite(i: VOut) -> @location(0) vec4<f32> {
  let ao = mix(1.0, textureSampleLevel(ao_tex, scene_samp, i.uv, 0.0).r, frame.grade.w);
  let bloom = textureSampleLevel(bloom_tex, scene_samp, i.uv, 0.0).rgb;
  let hdr = scene_colour(i.uv) * ao + bloom * BLOOM_STRENGTH;
  var col = grade(pow(aces(hdr * frame.params.w), vec3<f32>(1.0 / GAMMA)));
  let d = distance(i.uv, vec2<f32>(0.5, 0.5));
  col = col * (1.0 - smoothstep(0.45, 0.95, d) * (frame.grade.z + frame.params.z * 0.25));
  return vec4<f32>(col, 1.0);
}

// --- final: FXAA, grain, HUD --------------------------------------------------------------------
fn display_at(uv: vec2<f32>) -> vec3<f32> {
  return textureSampleLevel(scene_tex, scene_samp, uv, 0.0).rgb;
}

fn fxaa(uv: vec2<f32>) -> vec3<f32> {
  let texel = 1.0 / vec2<f32>(textureDimensions(scene_tex));
  let mid = display_at(uv);
  let nw = dot(display_at(uv + vec2<f32>(-1.0, -1.0) * texel), LUMA);
  let ne = dot(display_at(uv + vec2<f32>(1.0, -1.0) * texel), LUMA);
  let sw = dot(display_at(uv + vec2<f32>(-1.0, 1.0) * texel), LUMA);
  let se = dot(display_at(uv + vec2<f32>(1.0, 1.0) * texel), LUMA);
  let m = dot(mid, LUMA);
  let lo = min(m, min(min(nw, ne), min(sw, se)));
  let hi = max(m, max(max(nw, ne), max(sw, se)));
  if (hi - lo < max(FXAA_EDGE_MIN, hi * FXAA_EDGE_SHARE)) {
    return mid;
  }
  var dir = vec2<f32>(-((nw + ne) - (sw + se)), (nw + sw) - (ne + se));
  let reduce = max((nw + ne + sw + se) * 0.25 * FXAA_REDUCE_MUL, FXAA_REDUCE_MIN);
  dir = clamp(dir / (min(abs(dir.x), abs(dir.y)) + reduce), vec2<f32>(-FXAA_SPAN), vec2<f32>(FXAA_SPAN)) * texel;
  let narrow = 0.5 * (display_at(uv + dir * (1.0 / 3.0 - 0.5)) + display_at(uv + dir * (2.0 / 3.0 - 0.5)));
  let wide = narrow * 0.5 + 0.25 * (display_at(uv - dir * 0.5) + display_at(uv + dir * 0.5));
  let wide_luma = dot(wide, LUMA);
  return select(wide, narrow, wide_luma < lo || wide_luma > hi);
}

@fragment fn fs_final(i: VOut) -> @location(0) vec4<f32> {
  var display = fxaa(i.uv);
  let lum = dot(display, LUMA);
  display = display + vec3<f32>((hash21(i.uv * 1024.0 + vec2<f32>(frame.cam_pos.w * 60.0, 0.0)) - 0.5) * GRAIN * (0.3 + lum));
  let col = pow(max(display, vec3<f32>(0.0)), vec3<f32>(GAMMA));
  // pygame HUD on top (straight alpha, sRGB encoded)
  let ui = textureSampleLevel(ui_tex, scene_samp, i.uv, 0.0);
  return vec4<f32>(mix(col, srgb_to_linear(ui.rgb), ui.a), 1.0);
}

// 2D scenes: just the pygame canvas, no scene behind it.
@fragment fn fs_ui_only(i: VOut) -> @location(0) vec4<f32> {
  let ui = textureSample(ui_tex, scene_samp, i.uv);
  return vec4<f32>(srgb_to_linear(ui.rgb), 1.0);
}
