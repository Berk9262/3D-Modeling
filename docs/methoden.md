# Methodenkatalog für 3D-Figuren und Spielszenen

[Zum Qualitätsstandard und Prüfprotokoll](qualitaet.md) · [Werkzeuge und Voraussetzungen](werkzeuge.md)

Dieser Katalog dient zur Auswahl. Die genannten Verfahren sind Alternativen, Ergänzungen und Forschungsbegriffe. Einige erfordern bestimmte Renderer, Hardware, Plugins oder eigene Implementierungen. Die Erwähnung im Katalog garantiert keine Unterstützung in Blender oder Godot. Die Prompts installieren und aktivieren nichts. Namen anderer Engines dienen zum Vergleich. Ziel des Spielworkflows bleibt Godot 4 mit Jolt.

| Ausgangslage | Zuerst ausprobieren | Danach entscheiden |
| --- | --- | --- |
| Low-Poly-Gegner verschwindet im Kampf | Silhouette, Helligkeitskontrast, Rim Light, kurze Effekte | Aus Spielentfernung mit mehreren Gegnern vergleichen |
| Nahaufnahme wirkt flach | Roughness, Bevel, gerichtetes Licht, Materialdetails | Unter zweiter Beleuchtung prüfen |
| Angriff wirkt leicht | Ausholen, schneller Kontakt, verzögerter Nachlauf, synchroner Ton | Trefferbild einzeln und bei Spieltempo prüfen |
| Handy wird langsam | Bildzeit messen, transparente Flächen verkleinern, LOD und Instancing vergleichen | Teuersten gemessenen Engpass zuerst beheben |

## Licht und indirekte Beleuchtung

- **Lichttransport.** Global Illumination (GI), Real-time GI, Baked GI, Lightmaps, Light Probes, Irradiance Volumes, Dynamic Diffuse Global Illumination (DDGI), Radiance Cache, Surfel GI, Voxel GI (VXGI), Screen-Space GI (SSGI), Lumen-style Hybrid GI, Multi-Bounce Indirect Light und Color Bleeding. Prüfe bewegliche Figuren beim Übergang von hell nach dunkel auf Light Leaking.
- **Umgebung.** Sky Light, Skylight Occlusion, Bent Normals, Spherical Harmonics (SH) Lighting, Image-Based Lighting (IBL), HDRI Environment Lighting, Physical Sun & Sky und Time-of-Day Lighting.
- **Gestaltung.** Directional Light, Point, Spot, Rect und Area Lights, LTC Area Lights, IES Light Profiles, Light Functions, Gobos, Cookies, Emissive Lighting, Practical Lights, Motivated Lighting, Three-Point Lighting, Rim Light, Bounce Card, Fill Light und Light Portals. Halte Lichtstärke und Farbtemperatur mit den verfügbaren Einheiten fest, etwa Lux, Lumen, Candela und Kelvin.
- **Viele Lichtquellen.** Clustered Forward oder Deferred Lighting, Tiled Lighting, Many-Light Sampling, ReSTIR und MegaLights-style Stochastic Lighting. Vergleiche Bildzeit und Flimmern in Bewegung.

## Schatten und Verdeckung

- Shadow Maps, Cascaded Shadow Maps (CSM), Cascade Blending, Virtual Shadow Maps, PCF Soft Shadows, PCSS (Percentage-Closer Soft Shadows), Contact Shadows, Screen-Space Shadows, Distance Field Shadows, Capsule Shadows, Ray-Traced Shadows und Cloud Shadows. Prüfe mit Shadow Bias und Slope Bias den Abstand zwischen Fuß und Schatten.
- Ambient Occlusion (AO), SSAO, HBAO+, GTAO, Ray-Traced AO (RTAO), Distance Field AO, Baked AO, Specular Occlusion, Micro-Shadowing und Horizon-Based Occlusion. Vergleiche Falten und Augenhöhlen mit und ohne AO auf doppelte Abdunklung.

## Reflexionen

Screen-Space Reflections (SSR), Hi-Z SSR, Stochastic SSR, Reflection Probes, Reflection Captures, Box-Projected oder Parallax-Corrected Cubemaps, Planar Reflections, Ray-Traced Reflections, Hybrid Reflections (SSR + RT Fallback), Glossy Reflections, Fresnel, Specular Highlights und Specular Anti-Aliasing. Schwenke die Kamera, bis die reflektierte Quelle den Bildrand verlässt.

## Ray Tracing und Path Tracing

Hardware Ray Tracing, Ray Queries, Inline Ray Tracing, Bounding Volume Hierarchy (BVH), TLAS und BLAS, RT Global Illumination (RTGI), RT Reflections, RT Shadows, RT Translucency, RT Caustics, Path Tracing, Denoising, SVGF, Temporal Denoiser, NRD-style Denoising, Importance Sampling und Blue Noise Sampling. Prüfe dünne Kanten und schnelle Effekte auf Rauschen und Nachbilder.

## Materialien und Oberflächen

- **Grundmaterial.** Physically Based Rendering (PBR), Metallic/Roughness Workflow, Albedo oder Base Color, Normal Maps, Detail Normal Maps, Roughness Maps, Height Maps, Parallax Occlusion Mapping (POM), Displacement, Tessellation und Micro-Displacement.
- **Schichten.** Triplanar Mapping, Layered Materials, Material Blending, Vertex Color Blending, Height-Based Blending, Clear Coat, Anisotropy, Sheen, Thin-Film Iridescence, Subsurface Scattering (SSS), Screen-Space Subsurface Scattering, Translucency, Two-Sided Foliage Shading, Transmission, Multi-Scatter Energy Compensation und GGX / Microfacet BRDF.
- **Texturen.** Detail Textures, Texture Atlases, Trim Sheets, Tileable Textures, Texture Bombing, Anti-Tiling, Stochastic Texturing, Decals, Deferred Decals und Mesh Decals.
- **Gebrauchsspuren.** Wear & Tear, Edge Wear, Weathering, Grime / Dirt Masks, Curvature Maps, Wetness, Rain Puddles, Snow Accumulation, Moss / Age Layers und Procedural Materials. Lege Abrieb an Griffen und Kontaktflächen an. Prüfe das Ergebnis nach dem GLB-Import.

## Geometrie und Detail

- Level of Detail (LOD), HLOD, Virtual Geometry (Nanite-style), Meshlets, Cluster Culling, GPU-Driven Rendering, Indirect Draw, Instancing, Hierarchical Instanced Meshes, Impostors, Octahedral Impostors, Billboards und Mesh Simplification.
- Bevel, Chamfer Edges, Weighted Normals, Smoothing Groups, Silhouette Detail, Kitbashing und Modular Assets.
- Frustum Culling, Occlusion Culling, Hi-Z Occlusion, Distance Culling, Streaming, Virtual Texturing, Runtime Virtual Texturing, Mipmapping und Texture Streaming. Prüfe ausgestreckte Waffen und Effekte an den Grenzen des sichtbaren Bereichs.

## Atmosphäre, Wasser und Natur

- Physical Sky Atmosphere, Rayleigh Scattering, Mie Scattering, Aerial Perspective, Height Fog, Exponential Height Fog, Volumetric Fog, Froxel Fog, God Rays, Light Shafts, Crepuscular Rays, Volumetric Clouds, Cloud Shadows, Sky Dome, Star Field, Night Sky, Moonlight, Weather System, Rain / Snow Particles, Wind System, Dust / Haze und Heat Shimmer.
- FFT Ocean, Gerstner Waves, Water Caustics, Underwater Fog, Refraction, Foam, Shoreline Waves, Flow Maps, Depth-Based Water Color, Water Reflections, Wet Surfaces und Ripples.
- Foliage Wind Animation, Vertex Wind, Pivot Painter, Grass Instancing, Grass Interaction, Tree Impostors, Foliage Translucency, Leaf Backlighting, Alpha-to-Coverage, Dithered LOD Transition, Procedural Scattering, Biome Rules, Ground Cover, Rocks & Debris Scattering, Terrain Blending und Landscape Layers. Prüfe Fußkontakt und Sichtbarkeit von Angriffssignalen im Gelände.

## Kamera und Nachbearbeitung

HDR Rendering, Tone Mapping, ACES, Filmic Tone Curve, AgX, Color Grading, LUTs, Auto-Exposure / Eye Adaptation, EV100 Exposure, Local Exposure, Bloom, Lens Flare, Anamorphic Flare, Depth of Field (DoF), Bokeh, Motion Blur, Per-Object Motion Blur, Chromatic Aberration, Vignette, Film Grain, Lens Distortion, Sharpening, Physical Camera (Aperture, Shutter, ISO), Cine Camera, Focal Length, Sensor Size, Camera Shake und White Balance. Vergleiche den hellsten Magieblitz und das Bild unmittelbar danach.

## Kantenglättung und Auflösung

TAA, Temporal Super Resolution (TSR), DLSS, FSR, XeSS, MSAA, FXAA, SMAA, Temporal Reprojection, Jitter, Motion Vectors, Dynamic Resolution und Frame Generation. Prüfe Haare, Kettenglieder und Partikel bei Kamerafahrt und protokolliere interne und ausgegebene Auflösung.

## Animation und Charaktere

Skeletal Animation, Control Rig, Inverse Kinematics (IK), Full-Body IK, Foot IK, Foot Placement, Motion Matching, Animation Blending, Blend Spaces, State Machines, Root Motion, Motion Warping, Procedural Animation, Additive Animation, Ragdoll, Physical Animation, Cloth Simulation, Hair / Groom, Strand Hair, Facial Animation, Blend Shapes, Morph Targets, Eye Shading, Skin Shading, Secondary Motion und Retargeting. Vergleiche Start, Extrempose, Kontakt und Rückkehr in Blender und im Spiel.

## Effekte und Physik

Particle Systems, GPU Particles, Niagara-style VFX, Flipbook Textures, Soft Particles, Fluid Simulation, Smoke / Fire Simulation, Destruction, Fracture, Rigid Body Physics, Vehicle Physics, Soft Body, Debris, Impact Effects und Screen-Space Effects. Trenne sichtbare Wirkung, Kollisionsform und Spiellogik beim Test.

## Spielgefühl

Hit Stop, Screen Shake, Camera Lag / Smoothing, Camera Look-Ahead, Coyote Time, Input Buffering, Animation Canceling, Juice, Haptics / Rumble, Responsive Controls, Easing Curves, Squash & Stretch, Anticipation und Follow-Through. Miss die Zeit zwischen Eingabe und erster sichtbarer Reaktion. Prüfe, ob die Bewegung auch ohne Kamerawackeln lesbar bleibt.

## Audio

Spatial Audio, HRTF, Occlusion / Obstruction, Reverb Zones, Convolution Reverb, Ambisonics, Procedural Audio, Adaptive Music, Dynamic Mixing, Footstep Surface Detection, Doppler Effect und Ambient Soundscapes. Vergleiche Schritte auf zwei Untergründen und prüfe den Treffer auch über kleine Lautsprecher.

## Welt und Komposition

World Partition, Open World Streaming, Procedural Content Generation (PCG), Data Layers, Level Instances, Landscape Sculpting, Spline Tools, Road Generation, Set Dressing, Environmental Storytelling, Composition, Leading Lines, Value Hierarchy, Color Scripting, Silhouette Readability, Scale Reference und Clutter / Props. Prüfe die Figur vor einem ruhigen und einem unruhigen Hintergrund.

## Performance

Frame Budget, GPU Profiling, Draw Call Batching, Async Compute, Shader Caching, PSO Precaching, Variable Rate Shading, Overdraw Reduction, Memory Streaming, Bindless Rendering und Render Graph. Trenne CPU- und GPU-Zeit, Kaltstart und laufenden Betrieb. Wiederhole die Messung mit derselben Szene und identischer Kamerafahrt.
