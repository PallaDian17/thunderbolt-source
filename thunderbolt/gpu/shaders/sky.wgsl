struct VOut { @builtin(position) clip: vec4<f32>, @location(0) ndc: vec2<f32> };

@vertex fn vs_main(@builtin(vertex_index) i: u32) -> VOut {
  var p = array<vec2<f32>, 3>(vec2<f32>(-1.0, -1.0), vec2<f32>(3.0, -1.0), vec2<f32>(-1.0, 3.0));
  var o: VOut;
  o.clip = vec4<f32>(p[i], 0.99999, 1.0);
  o.ndc = p[i];
  return o;
}

@fragment fn fs_main(i: VOut) -> @location(0) vec4<f32> {
  let f = frame.screen.x;
  let aspect = frame.screen.y;
  let shift = frame.screen.z;
  let dir_view = normalize(vec3<f32>(i.ndc.x * aspect / f, (i.ndc.y - shift) / f, 1.0));
  let dir = normalize((frame.inv_view_rot * vec4<f32>(dir_view, 0.0)).xyz);
  let up = clamp(dir.y, -1.0, 1.0);
  let night = frame.params.z;
  var col = mix(frame.sky_bottom.rgb, frame.sky_top.rgb, pow(max(up, 0.0), 0.55));
  // horizon haze band
  col = mix(col, frame.fog_colour.rgb, (1.0 - smoothstep(0.0, 0.18, abs(up))) * 0.75);
  // below the horizon the terrain covers us; keep a fog tone so gaps never flash
  if (up < 0.0) {
    col = frame.fog_colour.rgb;
  }
  // sun: disc, corona and warm glow
  let sun = normalize(frame.sun_dir.xyz);
  let cosang = dot(dir, sun);
  let disc = smoothstep(0.9993, 0.9997, cosang);
  let corona = pow(max(cosang, 0.0), 180.0) * 0.6;
  let glow = pow(max(cosang, 0.0), 10.0) * 0.35;
  col = col + frame.sun_colour.rgb * (disc * 6.0 + corona + glow) * frame.sun_dir.w * step(0.0, up + 0.02);
  // clouds: fbm on a plane above the camera, drifting with time
  if (up > 0.015) {
    let plane = dir.xz / (up + 0.08) * 2.2 + vec2<f32>(frame.cam_pos.w * 0.015, frame.cam_pos.z * 0.0004);
    let d = fbm(plane) - (1.0 - frame.sky_colour.w);
    let cloud = smoothstep(0.0, 0.32, d) * smoothstep(0.0, 0.25, up);
    let lit_cloud = mix(frame.sun_colour.rgb * 0.55 + vec3<f32>(0.25), frame.sun_colour.rgb * 1.1, pow(max(cosang, 0.0), 3.0));
    let cloud_col = mix(frame.fog_colour.rgb, lit_cloud, frame.sun_dir.w) * frame.sun_colour.w;
    col = mix(col, cloud_col, cloud * 0.85);
  }
  // stars at night
  if (night > 0.3 && up > 0.0) {
    let s = hash21(floor(dir.xz / max(up, 0.05) * 240.0));
    let star = step(0.9975, s) * smoothstep(0.0, 0.15, up) * night;
    col = col + vec3<f32>(star * 2.0);
  }
  return vec4<f32>(col, 1.0);
}
