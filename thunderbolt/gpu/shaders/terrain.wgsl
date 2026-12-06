// Ground and water. The land is painted from three sources: the height mesh (rock, snow, sand), the
// per-level land-use map (forest, towns, bare earth) and analytic patterns (fields, hedges, roads, streets).
// Colours arrive in linear light (gpu/frame.py converts them once per level).
struct Palette {
  low: vec4<f32>,       // rgb, snow line
  high: vec4<f32>,      // rgb, roughness
  water: vec4<f32>,     // deep water rgb, water flag
  params: vec4<f32>,    // half_width, level length, dunes, beach
  field: vec4<f32>,     // field strength, field size m, hedges, urban fraction
  field_a: vec4<f32>,   // ripe crop rgb, number of roads
  field_b: vec4<f32>,   // ploughed earth rgb
  forest: vec4<f32>,    // forest floor rgb, forest fraction
  road: vec4<f32>,      // rgb
  town: vec4<f32>,      // rgb
  map: vec4<f32>,       // land-use map: x0, z0, 1 / width, 1 / depth
  roads: array<vec4<f32>, 16>,   // per road: (along z, base, anchor, half width), (amp a, wave a, amp b, wave b)
};
@group(1) @binding(0) var<uniform> pal: Palette;
@group(1) @binding(1) var land_tex: texture_2d<f32>;   // road distance, forest, town, bare earth
@group(1) @binding(2) var land_samp: sampler;

const CITY_BLOCK_M: f32 = 72.0;         // must match CITY_BLOCK_M in gpu/scenery.py
const CITY_STREET_HALF_M: f32 = 4.5;
const CITY_LOT_CENTRE_M: f32 = 38.0;    // lots sit 16 m either side of the block centre (22 and 54)
const CITY_LOT_OFFSET_M: f32 = 16.0;
const CITY_ROOF_HALF_M: f32 = 9.0;
const FURROW_M: f32 = 3.2;
const ROAD_MAP_RANGE_M: f32 = 32.0;     // must match SDF_RANGE_M in gpu/landuse.py
const ROAD_REACH_M: f32 = 28.0;         // pixels further than this from every road skip the road curves
const ROAD_REACH_SOFT_M: f32 = 6.0;
const WATER_TOP_M: f32 = 0.02;          // the mesh lies flat at the water level where there is water
const MIRROR_WOBBLE: f32 = 0.1;         // screen heights a wave facet shifts its reflection, per unit of slope
const SAND: vec3<f32> = vec3<f32>(0.612, 0.516, 0.279);
const SNOW: vec3<f32> = vec3<f32>(0.78, 0.81, 0.86);

struct VIn { @location(0) pos: vec3<f32>, @location(1) nrm: vec3<f32> };
struct VOut {
  @builtin(position) clip: vec4<f32>,
  @location(0) world: vec3<f32>,
  @location(1) nrm: vec3<f32>,
};

@vertex fn vs_main(v: VIn) -> VOut {
  var o: VOut;
  o.clip = frame.view_proj * vec4<f32>(v.pos, 1.0);
  o.world = v.pos;
  o.nrm = v.nrm;
  return o;
}

// A pattern of this wavelength fades out before it drops below the pixel footprint (no moire).
fn band_weight(wavelength_m: f32, footprint_m: f32) -> f32 {
  return 1.0 - smoothstep(wavelength_m * 0.08, wavelength_m * 0.3, footprint_m);
}

// --- water ----------------------------------------------------------------------------------
// Noise swell gradient: irregular, so the far water never turns into corduroy.
fn swell_slope(p: vec2<f32>, scale: f32, t: f32) -> vec2<f32> {
  let q = p * scale + vec2<f32>(t * 0.03, -t * 0.02);
  let e = 0.35;
  let dx = value_noise(q + vec2<f32>(e, 0.0)) - value_noise(q - vec2<f32>(e, 0.0));
  let dz = value_noise(q + vec2<f32>(0.0, e)) - value_noise(q - vec2<f32>(0.0, e));
  return vec2<f32>(dx, dz) / (2.0 * e);
}

fn water_normal(p: vec2<f32>, t: f32, footprint: f32) -> vec3<f32> {
  var n = vec3<f32>(0.0, 1.0, 0.0);
  let d1 = vec2<f32>(0.8, 0.6);
  let d2 = vec2<f32>(-0.5, 0.86);
  let d3 = vec2<f32>(0.3, -0.95);
  // plane waves stay gentle (real swell slopes are a few degrees); the noise terms carry the texture
  let w1 = cos(dot(p, d1) * 0.16 + t * 1.1) * 0.045 * band_weight(39.0, footprint);
  let w2 = cos(dot(p, d2) * 0.45 + t * 1.8) * 0.07 * band_weight(14.0, footprint);
  let w3 = cos(dot(p, d3) * 1.3 + t * 2.9) * 0.07 * band_weight(4.8, footprint);
  var swell = vec2<f32>(0.0);
  let long_weight = band_weight(80.0, footprint);
  if (long_weight > 0.0) {
    swell = swell_slope(p, 0.012, t) * 0.06 * long_weight;
  }
  let short_weight = band_weight(25.0, footprint);
  if (short_weight > 0.0) {
    swell = swell + swell_slope(p, 0.04, t) * 0.09 * short_weight;
  }
  n.x = -(d1.x * w1 + d2.x * w2 + d3.x * w3) - swell.x;
  n.z = -(d1.y * w1 + d2.y * w2 + d3.y * w3) - swell.y;
  return normalize(n);
}

// What still water would show at this pixel, pushed about by the wave facet the pixel lands on.
fn mirrored_scene(pixel: vec2<f32>, n: vec3<f32>) -> vec3<f32> {
  let size = vec2<f32>(frame.screen.w * frame.screen.y, frame.screen.w);
  let tilt = (frame.view * vec4<f32>(n.x, 0.0, n.z, 0.0)).xz;
  let uv = vec2<f32>(pixel.x / size.x, 1.0 - pixel.y / size.y) + tilt * MIRROR_WOBBLE;
  return textureSampleLevel(mirror_tex, land_samp, clamp(uv, vec2<f32>(0.0), vec2<f32>(1.0)), 0.0).rgb;
}

fn water_colour(p: vec3<f32>, pixel: vec2<f32>) -> vec3<f32> {
  let footprint = ground_footprint(p);
  let n = water_normal(p.xz, frame.cam_pos.w, footprint);
  let v = normalize(frame.cam_pos.xyz - p);
  let l = normalize(frame.sun_dir.xyz);
  let sun = sun_visibility(p, vec3<f32>(0.0, 1.0, 0.0)) * cloud_shade(p);
  let fresnel = pow(1.0 - max(dot(n, v), 0.0), 4.0) * 0.8 + 0.08;
  let sky = mirrored_scene(pixel, n);
  let deep = pal.water.rgb * (frame.sun_colour.w * 0.9 + frame.sun_dir.w * 0.25 * sun);
  let spec = pow(max(dot(n, normalize(l + v)), 0.0), 220.0) * 2.4 * frame.sun_dir.w * sun;
  let drift = vec2<f32>(frame.cam_pos.w * 0.15, 0.0);
  let foam = smoothstep(0.55, 0.9, fbm_faded(p.xz * 0.08 + drift, 12.5, footprint)) * 0.12;
  return mix(deep, sky, fresnel) + frame.sun_colour.rgb * spec + vec3<f32>(foam) * frame.sun_colour.w * (0.5 + 0.5 * sun);
}

// --- land cover -----------------------------------------------------------------------------
// What the land-use map says about a point. Beyond the map the forest and the city carry on as noise cover.
struct Cover {
  forest: f32,
  town: f32,
  dirt: f32,
  inside: f32,     // 1 well inside the mapped area, 0 outside it
  road_m: f32,     // metres to the nearest road, up to ROAD_MAP_RANGE_M
};

fn land_cover(xz: vec2<f32>) -> Cover {
  let uv = (xz - pal.map.xy) * pal.map.zw;
  let c = textureSampleLevel(land_tex, land_samp, uv, 0.0);
  let border = min(min(uv.x, 1.0 - uv.x), min(uv.y, 1.0 - uv.y));
  let inside = smoothstep(0.0, 0.05, border);
  var forest = 0.0;
  if (c.g > 0.02) {
    forest = smoothstep(0.3, 0.7, c.g + (value_noise(xz * 0.11) - 0.5) * 0.35);
  }
  if (inside < 1.0) {
    let noise = fbm(xz / 380.0 + vec2<f32>(5.3, 1.7));
    let far_forest = smoothstep(-0.05, 0.05, noise - (0.47 + (1.0 - 2.0 * pal.forest.w) * 0.2));
    forest = mix(far_forest, forest, inside);
  }
  let town = mix(step(0.5, pal.field.w), c.b, inside);
  return Cover(forest, town, c.a * inside, inside, c.r * ROAD_MAP_RANGE_M);
}

// Paved road cover (x) and its dirt verge (y), drawn from the road curves themselves so edges stay crisp.
fn road_cover(xz: vec2<f32>, across_m: f32, along_m: f32) -> vec2<f32> {
  let count = i32(pal.field_a.w);
  var cover = vec2<f32>(0.0);
  for (var i = 0; i < count; i = i + 1) {
    let a = pal.roads[2 * i];
    let b = pal.roads[2 * i + 1];
    let runs_along_z = a.x > 0.5;
    let u = select(xz.x, xz.y, runs_along_z) - a.z;
    let centre = a.y + b.x * sin(u * b.y) + b.z * sin(u * b.w);
    let slope = b.x * b.y * cos(u * b.y) + b.z * b.w * cos(u * b.w);
    let d = abs(select(xz.y, xz.x, runs_along_z) - centre) / sqrt(1.0 + slope * slope);
    let soft = max(select(along_m, across_m, runs_along_z) * 0.6, 0.35);
    let thin = min(1.0, a.w / soft * 1.3);
    let paved = (1.0 - smoothstep(a.w - soft, a.w + soft, d)) * thin;
    let verge = (1.0 - smoothstep(a.w + 1.0, a.w + 3.5 + soft, d)) * thin;
    cover = max(cover, vec2<f32>(paved, verge));
  }
  return cover;
}

// Patchwork of fields: warped, staggered rows of plots, each with its own crop, furrows and hedge.
fn field_colour(xz: vec2<f32>, pasture: vec3<f32>, footprint: f32) -> vec3<f32> {
  let size = pal.field.y;
  let crop = pal.field_a.rgb;
  let earth = pal.field_b.rgb;
  let warp = vec2<f32>(value_noise(xz / (size * 3.1)), value_noise(xz / (size * 3.1) + vec2<f32>(31.7, 11.3))) - 0.5;
  let w = xz + warp * size * 0.9;
  let q = vec2<f32>(w.x * 0.92 + w.y * 0.39, -w.x * 0.39 + w.y * 0.92) / vec2<f32>(size, size * 1.55);
  let row = floor(q.y);
  let qx = q.x + hash21(vec2<f32>(row, 7.0)) * 0.8;
  let id = vec2<f32>(floor(qx), row);
  let f = vec2<f32>(fract(qx), fract(q.y));
  let edge = min(min(f.x, 1.0 - f.x) * size, min(f.y, 1.0 - f.y) * size * 1.55);
  let pick = hash21(id + vec2<f32>(3.3, 1.1));
  let tone = hash21(id + vec2<f32>(17.9, 4.7));
  var c = mix(crop, earth, step(0.56, pick));
  c = mix(c, pasture, step(0.8, tone)) * (0.8 + 0.4 * tone);
  let along = select(q.x * size, q.y * size * 1.55, pick > 0.5);
  c = c * (1.0 + sin(along * 6.2832 / FURROW_M) * 0.08 * band_weight(FURROW_M, footprint));
  let hedge_soft = max(footprint * 0.6, 0.6);
  let hedge = (1.0 - smoothstep(1.2, 1.2 + hedge_soft, edge)) * pal.field.z * (1.0 - smoothstep(8.0, 40.0, footprint));
  c = mix(c, pal.forest.rgb * 0.8, hedge);
  // far away the plots blur into their average rather than shimmering
  let average = mix(mix(crop, earth, 0.44), pasture, 0.2);
  return mix(average, c, 1.0 - smoothstep(size * 0.5, size * 2.0, footprint));
}

// City ground: a street grid with building plots, painted so the town carries on past the modelled blocks.
fn city_colour(xz: vec2<f32>, ground: vec3<f32>, across_m: f32, footprint: f32) -> vec3<f32> {
  let cell = floor(xz / CITY_BLOCK_M);
  let f = xz - cell * CITY_BLOCK_M;
  let soft = max(across_m * 0.6, 0.4);
  let street_d = min(min(f.x, CITY_BLOCK_M - f.x), min(f.y, CITY_BLOCK_M - f.y));
  let street = 1.0 - smoothstep(CITY_STREET_HALF_M - soft, CITY_STREET_HALF_M + soft, street_d);
  let lot = abs(abs(f - vec2<f32>(CITY_LOT_CENTRE_M)) - vec2<f32>(CITY_LOT_OFFSET_M));
  let roof = 1.0 - smoothstep(CITY_ROOF_HALF_M - soft, CITY_ROOF_HALF_M + soft, max(lot.x, lot.y));
  let tone = hash21(cell * 2.0 + step(vec2<f32>(CITY_LOT_CENTRE_M), f));
  let roof_colour = mix(vec3<f32>(0.075, 0.04, 0.03), vec3<f32>(0.09, 0.09, 0.095), tone) * (0.7 + 0.6 * fract(tone * 7.3));
  var c = mix(ground, roof_colour, roof);
  c = mix(c, pal.road.rgb, street);
  return mix(mix(ground, roof_colour, 0.3), c, 1.0 - smoothstep(18.0, 90.0, footprint));
}

// Small-scale relief the mesh cannot carry: ground clutter everywhere, wind ripples on sand.
fn relief_normal(n: vec3<f32>, xz: vec2<f32>, footprint: f32, dunes: f32) -> vec3<f32> {
  var tilt = vec2<f32>(0.0);
  let bump_weight = band_weight(2.2, footprint);
  if (bump_weight > 0.0) {
    let e = 0.6;
    let q = xz * 0.45;
    let bump = vec2<f32>(value_noise(q + vec2<f32>(e, 0.0)) - value_noise(q - vec2<f32>(e, 0.0)),
                         value_noise(q + vec2<f32>(0.0, e)) - value_noise(q - vec2<f32>(0.0, e)));
    tilt = bump * 0.22 * bump_weight;
  }
  if (dunes > 0.0) {
    // wind ripples come and go in patches and bend with the ground, so they never read as stripes
    let ripple_weight = band_weight(13.0, footprint);
    if (ripple_weight > 0.0) {
      let bend = vec2<f32>(value_noise(xz * 0.016), value_noise(xz * 0.016 + vec2<f32>(4.1, 8.3)));
      let phase = dot(xz, vec2<f32>(0.42, 0.21)) + bend.x * 11.0;
      let patchy = smoothstep(0.35, 0.75, bend.y);
      tilt = tilt + vec2<f32>(0.42, 0.21) * cos(phase) * 0.3 * patchy * dunes * ripple_weight;
    }
    let big = value_noise(xz * 0.011 + vec2<f32>(9.0, 2.0)) - value_noise(xz * 0.011 + vec2<f32>(9.4, 2.3));
    tilt = tilt + vec2<f32>(big) * 0.9 * dunes;
  }
  return normalize(vec3<f32>(n.x - tilt.x, n.y, n.z - tilt.y));
}

fn land_colour(p: vec3<f32>, n: vec3<f32>, footprint: f32) -> vec3<f32> {
  let across_m = distance(p, frame.cam_pos.xyz) / (frame.screen.x * frame.screen.w * 0.5);
  let slope = 1.0 - n.y;
  let gentle = 1.0 - smoothstep(0.06, 0.24, slope);
  let detail = fbm_faded(p.xz * 0.045, 22.0, footprint) - 0.5;
  let patches = value_noise(p.xz * 0.012 + vec2<f32>(3.0, 7.0)) - 0.5;
  let cover = land_cover(p.xz);
  let on_land = step(pal.water.w * 0.3, p.y);

  let ground = pal.low.rgb * (1.0 + detail * 0.22 + patches * 0.18);
  let rock = pal.high.rgb * (1.0 + detail * 0.3);
  let rocky = clamp(smoothstep(0.12, 0.45, slope) + smoothstep(8.0, 60.0, p.y) * 0.4, 0.0, 1.0);
  var albedo = mix(ground, rock, rocky);
  let snow = smoothstep(pal.low.w, pal.low.w + 25.0, p.y) * (1.0 - smoothstep(0.3, 0.7, slope));
  albedo = mix(albedo, SNOW * (1.0 + detail * 0.25), snow);

  let forest = cover.forest * (1.0 - snow * 0.6) * (1.0 - smoothstep(0.35, 0.7, slope));
  albedo = mix(albedo, pal.forest.rgb * (0.85 + detail * 0.5), forest);
  let fields = pal.field.x * gentle * (1.0 - forest) * (1.0 - cover.town) * (1.0 - smoothstep(60.0, 140.0, p.y));
  if (fields > 0.01) {
    albedo = mix(albedo, field_colour(p.xz, ground, footprint) * (1.0 + detail * 0.12), fields);
  }
  if (cover.town > 0.01) {
    var town = pal.town.rgb * (0.85 + detail * 0.35);
    if (pal.field.w > 0.05) {
      town = city_colour(p.xz, town, across_m, footprint);
    }
    albedo = mix(albedo, town, cover.town * gentle);
  }
  let earth = mix(ground, pal.field_b.rgb, 0.5) * 0.8;
  albedo = mix(albedo, earth, cover.dirt * 0.85);
  let road_reach = cover.inside * on_land * (1.0 - smoothstep(ROAD_REACH_M - ROAD_REACH_SOFT_M, ROAD_REACH_M, cover.road_m));
  if (road_reach > 0.0) {
    let road = road_cover(p.xz, across_m, footprint) * road_reach * (1.0 - smoothstep(0.3, 0.6, slope));
    albedo = mix(albedo, earth, road.y * 0.4);
    albedo = mix(albedo, pal.road.rgb * (0.92 + detail * 0.2), road.x);
  }
  let beach = pal.params.w * pal.water.w * (1.0 - smoothstep(1.2, 4.5, p.y));
  albedo = mix(albedo, SAND * (1.0 + detail * 0.15), beach);
  // fine ground clutter so speed reads well close up; fades before it can alias
  let clutter_weight = band_weight(1.7, footprint);
  if (clutter_weight > 0.0) {
    albedo = albedo * (1.0 + (value_noise(p.xz * 0.6) - 0.5) * 0.16 * clutter_weight);
  }
  return albedo;
}

@fragment fn fs_main(i: VOut) -> @location(0) vec4<f32> {
  let p = i.world;
  var colour: vec3<f32>;
  if (hidden_from_mirror(p, WATER_TOP_M)) {
    discard;
  }
  if (pal.water.w > 0.5 && p.y < WATER_TOP_M) {
    colour = water_colour(p, i.clip.xy);
  } else {
    let footprint = ground_footprint(p);
    let n = normalize(i.nrm);
    let albedo = land_colour(p, n, footprint);
    colour = lit(albedo, relief_normal(n, p.xz, footprint, pal.params.z), p, 0.05, 0.0);
  }
  return vec4<f32>(apply_fog(colour, p), 1.0);
}
