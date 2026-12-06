struct VIn {
  @location(0) pos: vec3<f32>,
  @location(1) nrm: vec3<f32>,
  @location(2) col: vec3<f32>,
  @location(3) mat: vec3<f32>,     // specular, emissive, unused
  @location(4) m0: vec4<f32>,
  @location(5) m1: vec4<f32>,
  @location(6) m2: vec4<f32>,
  @location(7) m3: vec4<f32>,
  @location(8) tint: vec4<f32>,    // rgb multiplier, a = extra emissive
};
struct VOut {
  @builtin(position) clip: vec4<f32>,
  @location(0) world: vec3<f32>,
  @location(1) nrm: vec3<f32>,
  @location(2) col: vec3<f32>,
  @location(3) mat: vec2<f32>,
};

@vertex fn vs_main(v: VIn) -> VOut {
  let model = mat4x4<f32>(v.m0, v.m1, v.m2, v.m3);
  let world = model * vec4<f32>(v.pos, 1.0);
  var o: VOut;
  o.clip = frame.view_proj * world;
  o.world = world.xyz;
  // The cofactor of the model matrix keeps normals square to their faces on stretched instances.
  o.nrm = normalize(cross(v.m1.xyz, v.m2.xyz) * v.nrm.x + cross(v.m2.xyz, v.m0.xyz) * v.nrm.y
                    + cross(v.m0.xyz, v.m1.xyz) * v.nrm.z);
  o.col = srgb_to_linear(v.col * v.tint.rgb);
  o.mat = vec2<f32>(v.mat.x, v.mat.y + v.tint.a);
  return o;
}

@fragment fn fs_main(i: VOut) -> @location(0) vec4<f32> {
  if (hidden_from_mirror(i.world, 0.0)) {
    discard;
  }
  let albedo = i.col * surface_detail(i.world, 0.22);
  let c = lit(albedo, i.nrm, i.world, i.mat.x, i.mat.y);
  return vec4<f32>(apply_fog(c, i.world), 1.0);
}
