// Universal Material Importer Unity Editor helper.
// This file is auto-copied into <YourUnityProject>/Assets/Editor/UniversalMaterialImporter/ by
// unity/generate_material.py and invoked with:
//   Unity.exe -batchmode -quit -projectPath <project> -executeMethod UniversalMaterialImporter.Editor.UniversalMaterialImporterUnity.RunJob
// It reads the job JSON from $UNIVERSAL_MATERIAL_IMPORTER_JOB and writes the result to $UNIVERSAL_MATERIAL_IMPORTER_RESULT.

using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace UniversalMaterialImporter.Editor
{
    public static class UniversalMaterialImporterUnity
    {
        [Serializable]
        public class TexEntry
        {
            public string kind;
            public string asset_path;
        }

        [Serializable]
        public class ScalarEntry
        {
            public string name;
            public float value;
        }

        [Serializable]
        public class ColorEntry
        {
            public string name;
            public float r;
            public float g;
            public float b;
            public float a;
        }

        [Serializable]
        public class VectorEntry
        {
            public string name;
            public float x;
            public float y;
            public float z;
            public float w;
        }

        [Serializable]
        public class Job
        {
            public string type;
            public string asset_name;
            public string asset_folder;
            public string materials_path;
            public string material_asset_path;
            public string shaders_path;
            public bool force;
            public TexEntry[] textures;
            public ScalarEntry[] scalars;
            public ColorEntry[] colors;
            public VectorEntry[] vectors;
            public string emissive_shader_urp;
            public string emissive_shader_builtin;
            public string galaxy_shader_urp;
            public string galaxy_shader_builtin;
        }

        [Serializable]
        public class Result
        {
            public bool ok;
            public string asset_path;
            public string shader;
            public string pipeline;
            public bool saved;
            public string[] warnings;
            public string error;
        }

        public static void RunJob()
        {
            string jobPath = Environment.GetEnvironmentVariable("UNIVERSAL_MATERIAL_IMPORTER_JOB");
            string resultPath = Environment.GetEnvironmentVariable("UNIVERSAL_MATERIAL_IMPORTER_RESULT");
            Result result = new Result();
            result.ok = false;
            result.warnings = new string[0];
            List<string> warnings = new List<string>();
            try
            {
                if (string.IsNullOrEmpty(jobPath))
                    throw new Exception("UNIVERSAL_MATERIAL_IMPORTER_JOB environment variable is required");
                if (!File.Exists(jobPath))
                    throw new Exception("Job file not found: " + jobPath);

                AssetDatabase.Refresh();

                string json = File.ReadAllText(jobPath, Encoding.UTF8);
                Job job = JsonUtility.FromJson<Job>(json);
                if (job == null)
                    throw new Exception("Could not parse job JSON: " + jobPath);

                string pipeline = DetectPipeline();
                result.pipeline = pipeline;
                result.asset_path = job.material_asset_path;
                if (pipeline == "HDRP")
                    throw new Exception("HDRP projects are not supported yet. Use URP (Universal Render Pipeline) or the Built-in render pipeline.");

                string materialFull = AssetToFull(job.material_asset_path);
                if (File.Exists(materialFull) && !job.force)
                    throw new Exception("Asset already exists: " + job.material_asset_path + " (pass --force to replace)");
                if (File.Exists(materialFull) && job.force)
                    AssetDatabase.DeleteAsset(job.material_asset_path);

                Dictionary<string, Texture2D> textures = LoadTextures(job, warnings);

                Shader shader = ResolveShader(job, pipeline, warnings);
                if (shader == null)
                    throw new Exception("Could not resolve a shader for material type '" + job.type + "' in the " + pipeline + " pipeline.");

                Directory.CreateDirectory(Path.GetDirectoryName(materialFull));
                AssetDatabase.Refresh();
                Material mat = new Material(shader);
                mat.name = job.asset_name;

                if (job.type == "pbr")
                    ApplyPbr(mat, job, textures, pipeline);
                else if (job.type == "glass")
                    ApplyGlass(mat, job, pipeline);
                else if (job.type == "emissive" || job.type == "galaxy")
                    ApplyAllParams(mat, job);
                else
                    throw new Exception("Unknown material type: " + job.type);

                AssetDatabase.CreateAsset(mat, job.material_asset_path);
                EditorUtility.SetDirty(mat);
                AssetDatabase.SaveAssets();
                AssetDatabase.Refresh();

                result.shader = mat.shader != null ? mat.shader.name : "";
                result.saved = File.Exists(materialFull) && AssetDatabase.LoadAssetAtPath<Material>(job.material_asset_path) != null;
                result.ok = result.saved;
                Debug.Log("UNIVERSAL_MATERIAL_IMPORTER Unity material " + job.material_asset_path + " pipeline=" + pipeline +
                          " shader=" + result.shader + " saved=" + result.saved);
            }
            catch (Exception ex)
            {
                result.ok = false;
                result.error = ex.ToString();
                Debug.LogError("UNIVERSAL_MATERIAL_IMPORTER Unity job failed: " + result.error);
            }

            result.warnings = warnings.ToArray();
            if (!string.IsNullOrEmpty(resultPath))
            {
                try
                {
                    string dir = Path.GetDirectoryName(resultPath);
                    if (!string.IsNullOrEmpty(dir))
                        Directory.CreateDirectory(dir);
                    File.WriteAllText(resultPath, JsonUtility.ToJson(result, true), new UTF8Encoding(false));
                }
                catch (Exception ex)
                {
                    Debug.LogError("UNIVERSAL_MATERIAL_IMPORTER could not write result file: " + ex);
                }
            }
        }

        static string ProjectRoot()
        {
            return Path.GetDirectoryName(Application.dataPath);
        }

        static string AssetToFull(string assetPath)
        {
            return Path.Combine(ProjectRoot(), assetPath.Replace('/', Path.DirectorySeparatorChar));
        }

        static string DetectPipeline()
        {
            RenderPipelineAsset rp = GraphicsSettings.currentRenderPipeline;
            if (rp == null)
                return "BuiltIn";
            string tn = rp.GetType().FullName ?? "";
            if (tn.IndexOf("Universal", StringComparison.OrdinalIgnoreCase) >= 0)
                return "URP";
            if (tn.IndexOf("HDRenderPipeline", StringComparison.OrdinalIgnoreCase) >= 0)
                return "HDRP";
            return "BuiltIn";
        }

        static void ConfigureTexture(string assetPath, string kind, List<string> warnings)
        {
            TextureImporter importer = AssetImporter.GetAtPath(assetPath) as TextureImporter;
            if (importer == null)
            {
                warnings.Add("Texture importer not found for " + assetPath + "; leaving its import settings unchanged.");
                return;
            }
            bool changed = false;
            bool wantSrgb = kind == "basecolor";
            if (importer.sRGBTexture != wantSrgb)
            {
                importer.sRGBTexture = wantSrgb;
                changed = true;
            }
            if (kind == "normal")
            {
                if (importer.textureType != TextureImporterType.NormalMap)
                {
                    importer.textureType = TextureImporterType.NormalMap;
                    changed = true;
                }
            }
            else if (importer.textureType != TextureImporterType.Default)
            {
                importer.textureType = TextureImporterType.Default;
                changed = true;
            }
            if (kind == "metallic_smoothness" || kind == "basecolor")
            {
                if (importer.alphaSource != TextureImporterAlphaSource.FromInput)
                {
                    importer.alphaSource = TextureImporterAlphaSource.FromInput;
                    changed = true;
                }
            }
            if (importer.alphaIsTransparency)
            {
                importer.alphaIsTransparency = false;
                changed = true;
            }
            if (changed)
                importer.SaveAndReimport();
        }

        static Dictionary<string, Texture2D> LoadTextures(Job job, List<string> warnings)
        {
            Dictionary<string, Texture2D> loaded = new Dictionary<string, Texture2D>();
            if (job.textures == null)
                return loaded;
            foreach (TexEntry tex in job.textures)
            {
                if (tex == null || string.IsNullOrEmpty(tex.asset_path))
                    continue;
                ConfigureTexture(tex.asset_path, tex.kind, warnings);
                Texture2D t = AssetDatabase.LoadAssetAtPath<Texture2D>(tex.asset_path);
                if (t == null)
                    throw new Exception("Could not load texture: " + tex.asset_path);
                loaded[tex.kind] = t;
            }
            return loaded;
        }

        static Shader EnsureShader(string sourceFile, string shadersAssetPath, string fileName, List<string> warnings)
        {
            if (string.IsNullOrEmpty(sourceFile) || !File.Exists(sourceFile))
                throw new Exception("Shader source not found: " + sourceFile);
            string destAssetPath = shadersAssetPath.TrimEnd('/') + "/" + fileName;
            string destFull = AssetToFull(destAssetPath);
            string content = File.ReadAllText(sourceFile, Encoding.UTF8);
            if (!File.Exists(destFull) || File.ReadAllText(destFull, Encoding.UTF8) != content)
            {
                Directory.CreateDirectory(Path.GetDirectoryName(destFull));
                File.WriteAllText(destFull, content, new UTF8Encoding(false));
                AssetDatabase.ImportAsset(destAssetPath, ImportAssetOptions.ForceUpdate);
            }
            AssetDatabase.Refresh();
            Shader shader = AssetDatabase.LoadAssetAtPath<Shader>(destAssetPath);
            if (shader == null)
            {
                warnings.Add("Shader import did not produce a Shader asset yet for " + destAssetPath + "; retrying import.");
                AssetDatabase.ImportAsset(destAssetPath, ImportAssetOptions.ForceUpdate);
                shader = AssetDatabase.LoadAssetAtPath<Shader>(destAssetPath);
            }
            if (shader == null)
                throw new Exception("Could not load shader: " + destAssetPath);
            return shader;
        }

        static Shader ResolveShader(Job job, string pipeline, List<string> warnings)
        {
            bool urp = pipeline == "URP";
            if (job.type == "pbr" || job.type == "glass")
            {
                string shaderName = urp ? "Universal Render Pipeline/Lit" : "Standard";
                Shader s = Shader.Find(shaderName);
                if (s == null)
                    throw new Exception("Shader not found: " + shaderName + " (pipeline " + pipeline + ")");
                return s;
            }
            if (job.type == "emissive")
            {
                string src = urp ? job.emissive_shader_urp : job.emissive_shader_builtin;
                string fileName = urp ? "UniversalMaterialImporterEmissive_URP.shader" : "UniversalMaterialImporterEmissive_BuiltIn.shader";
                return EnsureShader(src, job.shaders_path, fileName, warnings);
            }
            if (job.type == "galaxy")
            {
                string src = urp ? job.galaxy_shader_urp : job.galaxy_shader_builtin;
                string fileName = urp ? "UniversalMaterialImporterGalaxy_URP.shader" : "UniversalMaterialImporterGalaxy_BuiltIn.shader";
                return EnsureShader(src, job.shaders_path, fileName, warnings);
            }
            return null;
        }

        static Color FindColor(Job job, string name, Color fallback)
        {
            if (job.colors != null)
            {
                foreach (ColorEntry c in job.colors)
                    if (c != null && c.name == name)
                        return new Color(c.r, c.g, c.b, c.a);
            }
            return fallback;
        }

        static float FindScalar(Job job, string name, float fallback)
        {
            if (job.scalars != null)
            {
                foreach (ScalarEntry s in job.scalars)
                    if (s != null && s.name == name)
                        return s.value;
            }
            return fallback;
        }

        static Vector2 FindVector2(Job job, string name, Vector2 fallback)
        {
            if (job.vectors != null)
            {
                foreach (VectorEntry v in job.vectors)
                    if (v != null && v.name == name)
                        return new Vector2(v.x, v.y);
            }
            return fallback;
        }

        static void SetXform(Material mat, string prop, Vector2 tiling, Vector2 offset)
        {
            if (!mat.HasProperty(prop))
                return;
            mat.SetTextureScale(prop, tiling);
            mat.SetTextureOffset(prop, offset);
        }

        static void ApplyAllParams(Material mat, Job job)
        {
            if (job.colors != null)
            {
                foreach (ColorEntry c in job.colors)
                    if (c != null && mat.HasProperty(c.name))
                        mat.SetColor(c.name, new Color(c.r, c.g, c.b, c.a));
            }
            if (job.scalars != null)
            {
                foreach (ScalarEntry s in job.scalars)
                    if (s != null && mat.HasProperty(s.name))
                        mat.SetFloat(s.name, s.value);
            }
            if (job.vectors != null)
            {
                foreach (VectorEntry v in job.vectors)
                    if (v != null && mat.HasProperty(v.name))
                        mat.SetVector(v.name, new Vector4(v.x, v.y, v.z, v.w));
            }
        }

        static void ApplyPbr(Material mat, Job job, Dictionary<string, Texture2D> textures, string pipeline)
        {
            Color tint = FindColor(job, "tint", Color.white);
            float normalIntensity = FindScalar(job, "normal_intensity", 1.0f);
            Vector2 tiling = FindVector2(job, "tiling", Vector2.one);
            Vector2 offset = FindVector2(job, "offset", Vector2.zero);

            Texture2D baseTex;
            Texture2D normalTex;
            Texture2D msTex;
            Texture2D aoTex;
            textures.TryGetValue("basecolor", out baseTex);
            textures.TryGetValue("normal", out normalTex);
            textures.TryGetValue("metallic_smoothness", out msTex);
            textures.TryGetValue("occlusion", out aoTex);

            if (pipeline == "URP")
            {
                mat.SetColor("_BaseColor", tint);
                if (baseTex != null)
                    mat.SetTexture("_BaseMap", baseTex);
                if (normalTex != null)
                {
                    mat.SetTexture("_BumpMap", normalTex);
                    mat.SetFloat("_BumpScale", normalIntensity);
                    mat.EnableKeyword("_NORMALMAP");
                }
                if (msTex != null)
                {
                    mat.SetTexture("_MetallicGlossMap", msTex);
                    mat.SetFloat("_Metallic", 1.0f);
                    mat.SetFloat("_Smoothness", 1.0f);
                    mat.EnableKeyword("_METALLICSPECGLOSSMAP");
                    if (mat.HasProperty("_WorkflowMode"))
                        mat.SetFloat("_WorkflowMode", 1.0f);
                }
                if (aoTex != null)
                {
                    mat.SetTexture("_OcclusionMap", aoTex);
                    mat.SetFloat("_OcclusionStrength", 1.0f);
                    mat.EnableKeyword("_OCCLUSIONMAP");
                }
                SetXform(mat, "_BaseMap", tiling, offset);
                SetXform(mat, "_BumpMap", tiling, offset);
                SetXform(mat, "_MetallicGlossMap", tiling, offset);
                SetXform(mat, "_OcclusionMap", tiling, offset);
            }
            else
            {
                mat.SetColor("_Color", tint);
                if (baseTex != null)
                    mat.SetTexture("_MainTex", baseTex);
                if (normalTex != null)
                {
                    mat.SetTexture("_BumpMap", normalTex);
                    mat.SetFloat("_BumpScale", normalIntensity);
                    mat.EnableKeyword("_NORMALMAP");
                }
                if (msTex != null)
                {
                    mat.SetTexture("_MetallicGlossMap", msTex);
                    mat.SetFloat("_Metallic", 1.0f);
                    mat.SetFloat("_GlossMapScale", 1.0f);
                    mat.SetFloat("_Glossiness", 1.0f);
                    mat.EnableKeyword("_METALLICGLOSSMAP");
                }
                if (aoTex != null)
                {
                    mat.SetTexture("_OcclusionMap", aoTex);
                    mat.SetFloat("_OcclusionStrength", 1.0f);
                }
                SetXform(mat, "_MainTex", tiling, offset);
                SetXform(mat, "_BumpMap", tiling, offset);
                SetXform(mat, "_MetallicGlossMap", tiling, offset);
                SetXform(mat, "_OcclusionMap", tiling, offset);
            }
        }

        static void ApplyGlass(Material mat, Job job, string pipeline)
        {
            Color tint = FindColor(job, "tint", new Color(0.8f, 0.9f, 1.0f, 0.25f));
            float roughness = FindScalar(job, "roughness", 0.1f);
            float opacity = FindScalar(job, "opacity", tint.a);
            Color baseColor = new Color(tint.r, tint.g, tint.b, opacity);
            float smoothness = Mathf.Clamp01(1.0f - roughness);

            if (pipeline == "URP")
            {
                mat.SetFloat("_Surface", 1.0f);
                mat.SetFloat("_Blend", 0.0f);
                mat.SetFloat("_AlphaClip", 0.0f);
                mat.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
                mat.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
                mat.SetFloat("_ZWrite", 0.0f);
                if (mat.HasProperty("_Cull"))
                    mat.SetFloat("_Cull", 0.0f);
                mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                mat.DisableKeyword("_ALPHATEST_ON");
                mat.SetOverrideTag("RenderType", "Transparent");
                mat.renderQueue = (int)RenderQueue.Transparent;
                mat.SetColor("_BaseColor", baseColor);
                mat.SetFloat("_Metallic", 0.0f);
                mat.SetFloat("_Smoothness", smoothness);
            }
            else
            {
                mat.SetFloat("_Mode", 3.0f);
                mat.SetOverrideTag("RenderType", "Transparent");
                mat.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
                mat.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
                mat.SetFloat("_ZWrite", 0.0f);
                if (mat.HasProperty("_Cull"))
                    mat.SetFloat("_Cull", 0.0f);
                mat.DisableKeyword("_ALPHATEST_ON");
                mat.EnableKeyword("_ALPHABLEND_ON");
                mat.DisableKeyword("_ALPHAPREMULTIPLY_ON");
                mat.renderQueue = (int)RenderQueue.Transparent;
                mat.SetColor("_Color", baseColor);
                mat.SetFloat("_Metallic", 0.0f);
                mat.SetFloat("_Glossiness", smoothness);
            }
        }
    }
}
