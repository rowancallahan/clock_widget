# Cloud methods (Blender 5.x, Cycles)

- **Principled Volume + noise density**: density from Noise Texture (high detail) x height/radial falloff, anisotropy 0.6-0.8 (forward scatter gives silver linings; Jacob's ladder needs real volume + sun shadow). Needs volume bounces > 0 (`max_bounces`/volume bounces) for a bright, soft look.
  https://docs.blender.org/manual/en/dev/render/shader_nodes/shader/volume_principled.html
  https://docs.blender.org/manual/en/4.5/render/materials/components/volume.html
- **VDB clouds**: bake a density grid (e.g. OpenVDB from Houdini/Blender smoke), feed via Principled Volume "Density Attribute" = `density`. Best quality, heavy files; not used here.
  https://docs.blender.org/manual/en/dev/render/shader_nodes/shader/volume_principled.html
- **Cheap sky-dome clouds (draft)**: no volume; noise-driven surface blobs / world texture. Cheapest route; test timing yourself.
  https://digitalproduction.com/2025/05/12/free-blender-clouds-shader-floats-into-your-scene.md
  https://vkg5.github.io/blog/shaders-procedural-clouds-01
