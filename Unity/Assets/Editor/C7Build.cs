using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

public static class C7Build
{
    [Serializable]
    private sealed class Geometry
    {
        public float[] vertices, normals, uvs;
        public Surface[] surfaces;
    }

    [Serializable]
    private sealed class Surface
    {
        public string material;
        public int[] indices;
    }

    public static void Run()
    {
        const string input = "Assets/Input";
        const string output = "Assets/Generated";
        Directory.CreateDirectory(output);
        AssetDatabase.Refresh();
        var assets = new List<string>();
        var materials = new HashSet<string>();
        foreach (string file in Directory.GetFiles(input, "*.json").OrderBy(path => path))
        {
            string key = Path.GetFileNameWithoutExtension(file);
            var data = JsonUtility.FromJson<Geometry>(File.ReadAllText(file));
            var mesh = new Mesh { name = key, indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            int count = data.vertices.Length / 3;
            mesh.vertices = Enumerable.Range(0, count).Select(i =>
                new Vector3(data.vertices[3*i], data.vertices[3*i+1], data.vertices[3*i+2])).ToArray();
            mesh.normals = Enumerable.Range(0, count).Select(i =>
                new Vector3(data.normals[3*i], data.normals[3*i+1], data.normals[3*i+2])).ToArray();
            mesh.uv = Enumerable.Range(0, count).Select(i => new Vector2(data.uvs[2*i], data.uvs[2*i+1])).ToArray();
            mesh.subMeshCount = data.surfaces.Length;
            for (int i = 0; i < data.surfaces.Length; ++i)
            {
                mesh.SetTriangles(data.surfaces[i].indices, i);
                materials.Add(data.surfaces[i].material);
            }
            mesh.RecalculateBounds();
            mesh.RecalculateTangents();
            var path = output + "/" + key + ".asset";
            AssetDatabase.DeleteAsset(path);
            AssetDatabase.CreateAsset(mesh, path);
            assets.Add(path);
            File.WriteAllLines("../Work/" + key + "-materials.txt", data.surfaces.Select(s => s.material));
        }
        foreach (string key in materials.OrderBy(name => name))
        {
            string source = key switch
            {
                "c7_lsw_handguard_polymer" or "c7_lsw_handle_polymer"
                    or "c7_lsw_foregrip_polymer" => "c7_lsw_handguard",
                _ => key,
            };
            var albedo = AssetDatabase.LoadAssetAtPath<Texture2D>(input + "/" + source + "_BaseColor.png");
            string normalPath = input + "/" + source + "_Normal_OpenGL.png";
            if (albedo == null || AssetImporter.GetAtPath(normalPath) is not TextureImporter normal)
                throw new InvalidOperationException("Missing texture for " + key);
            normal.textureType = TextureImporterType.NormalMap;
            normal.maxTextureSize = 2048;
            normal.SaveAndReimport();
            var material = new Material(Shader.Find("Standard")) { name = key, mainTexture = albedo };
            material.SetTexture("_BumpMap", AssetDatabase.LoadAssetAtPath<Texture2D>(normalPath));
            material.EnableKeyword("_NORMALMAP");
            string path = output + "/" + key + ".mat";
            AssetDatabase.DeleteAsset(path);
            AssetDatabase.CreateAsset(material, path);
            assets.Add(path);
        }
        AssetDatabase.SaveAssets();
        string target = Path.GetFullPath("../Staging/bundles");
        var build = new AssetBundleBuild { assetBundleName = "hawks_c7_lsw_meshes.bundle", assetNames = assets.ToArray() };
        if (BuildPipeline.BuildAssetBundles(target, new[] { build }, BuildAssetBundleOptions.ChunkBasedCompression,
                BuildTarget.StandaloneWindows64) == null)
            throw new InvalidOperationException("C7 mesh bundle build failed.");
    }
}
