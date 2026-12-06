// Depth-only passes for the shadow cascades. Standalone: it does not use the shared frame uniforms.
struct Light { vp: mat4x4<f32> };
@group(0) @binding(0) var<uniform> light: Light;

@vertex fn vs_mesh(@location(0) pos: vec3<f32>, @location(4) m0: vec4<f32>, @location(5) m1: vec4<f32>,
                   @location(6) m2: vec4<f32>, @location(7) m3: vec4<f32>) -> @builtin(position) vec4<f32> {
  return light.vp * (mat4x4<f32>(m0, m1, m2, m3) * vec4<f32>(pos, 1.0));
}

@vertex fn vs_terrain(@location(0) pos: vec3<f32>) -> @builtin(position) vec4<f32> {
  return light.vp * vec4<f32>(pos, 1.0);
}
