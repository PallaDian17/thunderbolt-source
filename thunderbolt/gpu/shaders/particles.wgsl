struct PIn {
  @builtin(vertex_index) vi: u32,
  @location(0) pos: vec3<f32>,
  @location(1) size: f32,
  @location(2) col: vec4<f32>,      // rgb, alpha
  @location(3) params: vec2<f32>,   // softness, additive (0/1)
};
struct VOut {
  @builtin(position) clip: vec4<f32>,
  @location(0) uv: vec2<f32>,
  @location(1) col: vec4<f32>,
  @location(2) params: vec2<f32>,
  @location(3) world: vec3<f32>,
};

const NEAR_FADE_FROM_M: f32 = 1.5;
const NEAR_FADE_TO_M: f32 = 8.0;
const GLOW_GAIN: f32 = 2.2;       // light is drawn this much brighter than its colour, so it blooms
const COVER_GAIN: f32 = 2.0;      // a fully covering light hides this many times its own glow

@vertex fn vs_main(p: PIn) -> VOut {
  var corners = array<vec2<f32>, 6>(
    vec2<f32>(-1.0, -1.0), vec2<f32>(1.0, -1.0), vec2<f32>(1.0, 1.0),
    vec2<f32>(-1.0, -1.0), vec2<f32>(1.0, 1.0), vec2<f32>(-1.0, 1.0));
  let c = corners[p.vi];
  let view_pos = frame.view * vec4<f32>(p.pos, 1.0);
  let offset = vec4<f32>(c * p.size, 0.0, 0.0);
  var o: VOut;
  o.clip = frame.proj * (view_pos + offset);
  o.uv = c;
  // puffs right in front of the lens fade out instead of filling the screen
  o.col = vec4<f32>(p.col.rgb, p.col.a * smoothstep(NEAR_FADE_FROM_M, NEAR_FADE_TO_M, view_pos.z - p.size));
  o.params = p.params;
  o.world = p.pos;
  return o;
}

@fragment fn fs_main(i: VOut) -> @location(0) vec4<f32> {
  let r = length(i.uv);
  if (r > 1.0) { discard; }
  let soft = mix(0.6, 3.0, i.params.x);
  var a = pow(1.0 - r, soft) * i.col.a;
  let fog = fog_amount(i.world);
  var rgb = srgb_to_linear(i.col.rgb);
  if (i.params.y > 0.5) {
    // fire, sparks and lamps add their light and fade with fog. params.y is 1 + cover: a flame also hides
    // that share of what is behind it, or it would vanish against bright sand, snow and sky
    let glow = a * (1.0 - fog);
    return vec4<f32>(rgb * glow * GLOW_GAIN, min(1.0, glow * COVER_GAIN * (i.params.y - 1.0)));
  }
  rgb = mix(rgb * (frame.sun_colour.w * 0.8 + frame.sun_dir.w * 0.5), fog_colour_towards(i.world), fog);
  return vec4<f32>(rgb * a, a);
}
