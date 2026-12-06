// Shared frame uniforms, noise, haze, shadows and lighting. Prepended to every scene shader by gpu/shaders.py.
struct Frame {
  view_proj: mat4x4<f32>,
  view: mat4x4<f32>,
  proj: mat4x4<f32>,
  inv_view_rot: mat4x4<f32>,
  light_vp: array<mat4x4<f32>, 3>, // shadow cascades, nearest first
  cam_pos: vec4<f32>,       // xyz, time
  sun_dir: vec4<f32>,       // xyz towards the sun, sun intensity
  sun_colour: vec4<f32>,    // rgb, ambient strength
  sky_colour: vec4<f32>,    // hemisphere light from above, cloud amount
  ground_colour: vec4<f32>, // hemisphere light from below, world fade distance
  fog_colour: vec4<f32>,    // rgb, visual range in metres
  params: vec4<f32>,        // haze scale height, water flag, night 0..1, exposure
  screen: vec4<f32>,        // focal scale f, aspect, horizon ndc shift, render height px
  sky_top: vec4<f32>,       // rgb, speed blur 0..1
  sky_bottom: vec4<f32>,    // rgb, 1 while drawing the water's mirror image
  shadow: vec4<f32>,        // view distance covered by each cascade, shadow strength
  shadow_bias: vec4<f32>,   // one texel as a fraction of each cascade's depth range
  grade: vec4<f32>,         // saturation, contrast, vignette, ambient occlusion strength
  tint_shadow: vec4<f32>,
  tint_high: vec4<f32>,
  shadow_texel: vec4<f32>,  // metres of ground per shadow texel, per cascade
};
@group(0) @binding(0) var<uniform> frame: Frame;
@group(0) @binding(1) var shadow_map: texture_depth_2d_array;
@group(0) @binding(2) var shadow_samp: sampler_comparison;
@group(0) @binding(3) var mirror_tex: texture_2d<f32>;   // the world as the water reflects it, upside down

const SHADOW_MAP_PX: f32 = 2048.0;
const SHADOW_CASCADES: i32 = 3;
const DISPLAY_GAMMA: f32 = 2.2;
const WATER_LEVEL_M: f32 = 0.0;
const CLOUD_SHADOW_SCALE: f32 = 0.0011;
const CLOUD_SHADE: f32 = 0.5;          // how much of the sun a cloud takes away

fn srgb_to_linear(c: vec3<f32>) -> vec3<f32> {
  return pow(max(c, vec3<f32>(0.0)), vec3<f32>(DISPLAY_GAMMA));
}

// True for a point the water's mirror image must leave out: the water itself and all that lies under it.
// Haze in that image is worked out from the mirrored camera, which sits under the water: the path is
// the right length, but its height profile is only roughly that of the true path off the surface.
fn hidden_from_mirror(world: vec3<f32>, margin_m: f32) -> bool {
  return frame.sky_bottom.w > 0.5 && world.y < WATER_LEVEL_M + margin_m;
}

fn hash21(p: vec2<f32>) -> f32 {
  var q = fract(p * vec2<f32>(123.34, 456.21));
  q = q + dot(q, q + 45.32);
  return fract(q.x * q.y);
}

fn value_noise(p: vec2<f32>) -> f32 {
  let i = floor(p);
  let f = fract(p);
  let u = f * f * (3.0 - 2.0 * f);
  let a = hash21(i);
  let b = hash21(i + vec2<f32>(1.0, 0.0));
  let c = hash21(i + vec2<f32>(0.0, 1.0));
  let d = hash21(i + vec2<f32>(1.0, 1.0));
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

fn fbm(p0: vec2<f32>) -> f32 {
  var p = p0;
  var v = 0.0;
  var a = 0.5;
  for (var i = 0; i < 4; i = i + 1) {
    v = v + a * value_noise(p);
    p = p * 2.03 + vec2<f32>(17.1, 9.7);
    a = a * 0.5;
  }
  return v;
}

// Ground-plane size of one pixel in metres at a point: long along the view (d^2 / (f h)), d / f across.
fn ground_footprint(world_pos: vec3<f32>) -> f32 {
  let d = distance(world_pos, frame.cam_pos.xyz);
  let focal_px = frame.screen.x * frame.screen.w * 0.5;
  let h = max(abs(frame.cam_pos.y - world_pos.y), 4.0);
  return d * d / (focal_px * h) + d / focal_px;
}

// fbm whose octaves fade out before their cells shrink below the pixel footprint (no distant sparkle).
fn fbm_faded(p0: vec2<f32>, cell_m: f32, footprint_m: f32) -> f32 {
  var p = p0;
  var cell = cell_m;
  var v = 0.0;
  var a = 0.5;
  var total = 0.0;
  for (var i = 0; i < 4; i = i + 1) {
    let w = 1.0 - smoothstep(cell * 0.2, cell * 0.6, footprint_m);
    var octave = 0.5;
    if (w > 0.0) {
      octave = mix(0.5, value_noise(p), w);
    }
    v = v + a * octave;
    total = total + a;
    p = p * 2.03 + vec2<f32>(17.1, 9.7);
    cell = cell * 0.5;
    a = a * 0.5;
  }
  return v / total;
}

// Distance haze that thins with altitude, so far peaks stand clear of a hazy valley floor.
// Mirrored in gpu/atmosphere.py. Everything is pure haze by the world fade distance (the mesh edge).
fn fog_amount(world_pos: vec3<f32>) -> f32 {
  let ray = world_pos - frame.cam_pos.xyz;
  let d = length(ray);
  let scale_height = frame.params.x;
  let rise = ray.y / scale_height;
  var density = exp(-max(frame.cam_pos.y, 0.0) / scale_height);
  if (abs(rise) > 0.001) {
    density = density * (1.0 - exp(-rise)) / rise;
  }
  let haze = 1.0 - exp(-3.0 * d / frame.fog_colour.w * density);
  let edge = smoothstep(frame.ground_colour.w * 0.8, frame.ground_colour.w, d);
  return clamp(max(haze, edge), 0.0, 1.0);
}

// Subtle world-space grime so large flat faces do not read as untextured plastic.
fn surface_detail(world_pos: vec3<f32>, amount: f32) -> f32 {
  let p = vec2<f32>(world_pos.x * 0.33 + world_pos.z * 0.21, world_pos.y * 0.33 + world_pos.z * 0.17);
  return 1.0 + (fbm(p) - 0.5) * amount;
}

// Haze takes the colour of the sky behind it: warm and bright towards the sun, cooler away from it.
fn fog_colour_towards(world_pos: vec3<f32>) -> vec3<f32> {
  let view_dir = normalize(world_pos - frame.cam_pos.xyz);
  let towards_sun = max(dot(view_dir, frame.sun_dir.xyz), 0.0);
  let glow = pow(towards_sun, 6.0) * 0.45 + pow(towards_sun, 2.0) * 0.12;
  return mix(frame.fog_colour.rgb, frame.sun_colour.rgb * 0.85, glow * frame.sun_dir.w);
}

fn apply_fog(colour: vec3<f32>, world_pos: vec3<f32>) -> vec3<f32> {
  return mix(colour, fog_colour_towards(world_pos), fog_amount(world_pos));
}

// --- shadows ------------------------------------------------------------------------------
// Four bilinear comparison taps half a texel apart: a smooth 3x3 texel filter in one cascade.
// Returns (share of the sun that reaches the point, 1 if the point lies inside this cascade).
fn cascade_shadow(world_pos: vec3<f32>, n: vec3<f32>, cascade: i32) -> vec2<f32> {
  let texel_m = frame.shadow_texel[cascade];
  let p = world_pos + n * texel_m * 1.6;
  let lp = frame.light_vp[cascade] * vec4<f32>(p, 1.0);
  let uv = vec2<f32>(lp.x * 0.5 + 0.5, 0.5 - lp.y * 0.5);
  let inside = step(0.004, uv.x) * step(uv.x, 0.996) * step(0.004, uv.y) * step(uv.y, 0.996) * step(lp.z, 1.0);
  let depth = lp.z - frame.shadow_bias[cascade] * 1.5;
  let o = 0.5 / SHADOW_MAP_PX;
  let lit_sum = textureSampleCompareLevel(shadow_map, shadow_samp, uv + vec2<f32>(-o, -o), cascade, depth)
              + textureSampleCompareLevel(shadow_map, shadow_samp, uv + vec2<f32>(o, -o), cascade, depth)
              + textureSampleCompareLevel(shadow_map, shadow_samp, uv + vec2<f32>(-o, o), cascade, depth)
              + textureSampleCompareLevel(shadow_map, shadow_samp, uv + vec2<f32>(o, o), cascade, depth);
  return vec2<f32>(lit_sum * 0.25, inside);
}

fn sun_visibility(world_pos: vec3<f32>, n: vec3<f32>) -> f32 {
  let strength = frame.shadow.w;
  if (strength <= 0.0 || frame.shadow.z <= 0.0) {
    return 1.0;
  }
  let d = distance(world_pos, frame.cam_pos.xyz);
  var lit_amount = 1.0;
  var found = false;
  for (var c = 0; c < SHADOW_CASCADES; c = c + 1) {
    if (!found && d < frame.shadow[c]) {
      let s = cascade_shadow(world_pos, n, c);
      if (s.y > 0.5) {
        lit_amount = s.x;
        found = true;
      }
    }
  }
  let fade = 1.0 - smoothstep(frame.shadow.z * 0.8, frame.shadow.z, d);
  return mix(1.0, lit_amount, strength * fade);
}

// Drifting cloud shadows: soft patches of shade crossing the land, matching the cover drawn in the sky.
fn cloud_shade(world_pos: vec3<f32>) -> f32 {
  if (frame.sun_dir.w <= 0.0) {
    return 1.0;
  }
  let drift = vec2<f32>(frame.cam_pos.w * 0.012, frame.cam_pos.w * 0.005);
  let cloud = fbm(world_pos.xz * CLOUD_SHADOW_SCALE + drift) - (1.0 - frame.sky_colour.w);
  return 1.0 - smoothstep(0.0, 0.3, cloud) * CLOUD_SHADE;
}

fn lit(albedo: vec3<f32>, n_in: vec3<f32>, world_pos: vec3<f32>, specular: f32, emissive: f32) -> vec3<f32> {
  let n = normalize(n_in);
  let l = normalize(frame.sun_dir.xyz);
  let v = normalize(frame.cam_pos.xyz - world_pos);
  let sun = sun_visibility(world_pos, n) * cloud_shade(world_pos);
  let ndl = max(dot(n, l), 0.0) * sun;
  let hemi = mix(frame.ground_colour.rgb, frame.sky_colour.rgb, n.y * 0.5 + 0.5) * frame.sun_colour.w;
  let h = normalize(l + v);
  let spec = pow(max(dot(n, h), 0.0), 40.0) * specular * frame.sun_dir.w * sun;
  let rim = pow(1.0 - max(dot(n, v), 0.0), 3.0) * 0.12 * frame.sun_colour.w;
  var c = albedo * (hemi + frame.sun_colour.rgb * ndl * frame.sun_dir.w);
  c = c + frame.sun_colour.rgb * spec + albedo * rim;
  return c + albedo * emissive * 4.0;
}
