using System;
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

namespace Tensora.Studio
{
    public sealed class TensoraStudioLook : EditorWindow
    {
        const string ShaderName = "TENSORA/Studio Look";
        const string SourceId = "TensoraOriginalMaterial";
        const string Output = "Assets/TensoraStudioMaterials";
        static readonly string[] Maps = { "baseColorTexture", "_BaseColorTexture", "_BaseColorMap", "_BaseMap", "_MainTex" };
        static readonly string[] Colors = { "baseColorFactor", "_BaseColorFactor", "_BaseColor", "_Color" };
        [SerializeField, Range(0,1)] float shadowRelief;

        [MenuItem("Tools/TENSORA/Studio Look")]
        static void Open() { GetWindow<TensoraStudioLook>("Studio Look"); }

        void OnSelectionChange() { Repaint(); }

        static GameObject Selected()
        {
            var root = Selection.activeGameObject;
            if (EditorApplication.isPlayingOrWillChangePlaymode || Selection.gameObjects.Length != 1 ||
                !root || !root.scene.IsValid() || EditorUtility.IsPersistent(root) ||
                PrefabStageUtility.GetPrefabStage(root) != null) return null;
            return root;
        }

        void OnGUI()
        {
            var root = Selected();
            EditorGUILayout.HelpBox(root ? "Selected hierarchy: " + root.name :
                "Select one imported character root in an editable scene.", MessageType.Info);
            shadowRelief = EditorGUILayout.Slider("Shadow relief", shadowRelief, 0f, 1f);
            EditorGUILayout.LabelField("0 = Studio    0.53 = Soft    1 = Texture");
            using (new EditorGUI.DisabledScope(!root))
            {
                if (GUILayout.Button("Apply to original slots")) Change(root, false, shadowRelief);
                if (GUILayout.Button("Restore original materials")) Change(root, true, 0f);
                if (GUILayout.Button("Frame in orthographic Scene view"))
                {
                    var view = SceneView.lastActiveSceneView;
                    if (view) { view.orthographic = true; view.FrameSelected(); }
                    else Debug.LogWarning("Open a Scene view first.");
                }
            }
            EditorGUILayout.HelpBox("Apply creates new .mat files in " + Output +
                ". Restore before reapplying. For fine adjustments, edit the generated material.", MessageType.None);
        }

        static string Role(Material source, Renderer renderer, bool hasColors)
        {
            string key = source.name.Trim().ToLowerInvariant();
            switch (key)
            {
                case "body": case "portrait": case "gnm head": case "eyes": case "irises":
                case "pupils": case "lips": case "mouth": return key;
                case "corneal surface": case "clear cornea": return "cornea";
            }
            // Untextured face primitives can share the importer's default material.
            if (hasColors && renderer.sharedMaterials.Length == 1)
            {
                string part = renderer.name.Trim().ToLowerInvariant();
                if (part == "eyes" || part == "mouth") return part;
            }
            return null;
        }

        static Material ConvertSlot(Material original, Renderer renderer, Mesh mesh, Shader shader,
                                    float relief, HashSet<Texture> checkedMaps)
        {
            bool hasColors = mesh.HasVertexAttribute(VertexAttribute.Color);
            string role = Role(original, renderer, hasColors);
            if (role == null) return null;
            bool cornea = role == "cornea";
            bool eye = role == "eyes" || role == "irises" || role == "pupils";
            bool palette = hasColors && (eye || role == "mouth");
            string map = Array.Find(Maps, p => original.HasProperty(p) && original.GetTexture(p) != null);
            var photo = map == null ? null : original.GetTexture(map);
            if (!cornea && !photo && !palette)
            {
                Debug.LogWarning("No base color texture or face palette for " + original.name + ". Slot skipped.", renderer);
                return null;
            }
            GlobalObjectId id = GlobalObjectId.GetGlobalObjectIdSlow(original);
            if (!EditorUtility.IsPersistent(original) || GlobalObjectId.GlobalObjectIdentifierToObjectSlow(id) != original)
            {
                Debug.LogWarning("Save the source material as an asset before applying Studio Look.", renderer);
                return null;
            }
            if (photo && checkedMaps.Add(photo))
            {
                var importer = AssetImporter.GetAtPath(AssetDatabase.GetAssetPath(photo)) as TextureImporter;
                string size = photo.width + " x " + photo.height;
                if (importer)
                {
                    int width, height;
                    importer.GetSourceTextureWidthAndHeight(out width, out height);
                    if (!importer.sRGBTexture || photo.width != width || photo.height != height ||
                        importer.textureCompression != TextureImporterCompression.Uncompressed)
                        Debug.LogWarning("Check base color sRGB, compression and Max Size. Imported " + size +
                            ", source " + width + " x " + height + ".", photo);
                }
                else Debug.LogWarning("Embedded base color " + size +
                    ". Verify sRGB, orientation and full resolution in the GLB importer.", photo);
            }
            var result = new Material(shader);
            result.SetOverrideTag(SourceId, id.ToString());
            result.SetFloat("_ShadowRelief", Mathf.Clamp01(relief));
            result.SetFloat("_Palette", palette ? 1f : 0f);
            result.SetFloat("_Eye", eye ? 1f : 0f);
            string color = Array.Find(Colors, p => original.HasProperty(p));
            if (color != null) result.SetColor("_Tint", original.GetColor(color));
            if (photo)
            {
                result.SetTexture("_Photo", photo);
                result.SetTextureScale("_Photo", original.GetTextureScale(map));
                result.SetTextureOffset("_Photo", original.GetTextureOffset(map));
            }
            if (cornea)
            {
                result.SetFloat("_Cornea", 1f);
                result.SetInt("_Cull", (int)CullMode.Back);
                result.SetInt("_Src", (int)BlendMode.SrcAlpha);
                result.SetInt("_Dst", (int)BlendMode.OneMinusSrcAlpha);
                result.SetInt("_Write", 0);
                result.SetOverrideTag("RenderType", "Transparent");
                result.renderQueue = (int)RenderQueue.Transparent;
            }
            if (!AssetDatabase.IsValidFolder(Output)) AssetDatabase.CreateFolder("Assets", "TensoraStudioMaterials");
            AssetDatabase.CreateAsset(result, AssetDatabase.GenerateUniqueAssetPath(Output + "/" + role + ".mat"));
            return result;
        }

        static Material RestoreSlot(Material current, Renderer renderer)
        {
            GlobalObjectId id;
            if (!GlobalObjectId.TryParse(current.GetTag(SourceId, false, ""), out id)) return null;
            var source = GlobalObjectId.GlobalObjectIdentifierToObjectSlow(id) as Material;
            if (!source) Debug.LogWarning("Original asset missing. Studio slot left in place.", renderer);
            return source;
        }

        static void Change(GameObject root, bool restore, float relief)
        {
            Shader shader = Shader.Find(ShaderName);
            if (!restore && (!shader || !shader.isSupported || ShaderUtil.ShaderHasError(shader)))
            {
                Debug.LogError("Studio shader unavailable. Check the Console and the active URP/HDRP pipeline.");
                return;
            }
            var checkedMaps = new HashSet<Texture>();
            int count = 0;
            foreach (var renderer in root.GetComponentsInChildren<Renderer>(true))
            {
                var skinned = renderer as SkinnedMeshRenderer;
                if (!skinned && !(renderer is MeshRenderer)) continue;
                Mesh mesh = skinned ? skinned.sharedMesh : renderer.GetComponent<MeshFilter>()?.sharedMesh;
                if (!restore && (!mesh || !mesh.HasVertexAttribute(VertexAttribute.Normal))) continue;
                var slots = renderer.sharedMaterials;
                bool changed = false;
                for (int i = 0; i < slots.Length; ++i)
                {
                    var old = slots[i];
                    if (!old || (!restore && old.GetTag(SourceId, false, "").Length != 0)) continue;
                    var next = restore ? RestoreSlot(old, renderer) :
                        ConvertSlot(old, renderer, mesh, shader, relief, checkedMaps);
                    if (!next) continue;
                    slots[i] = next;
                    changed = true;
                    ++count;
                }
                if (!changed) continue;
                Undo.RecordObject(renderer, restore ? "Restore TENSORA materials" : "Apply TENSORA materials");
                renderer.sharedMaterials = slots;
                PrefabUtility.RecordPrefabInstancePropertyModifications(renderer);
            }
            Debug.Log("TENSORA " + (restore ? "restored " : "applied ") + count + " material slots.", root);
        }
    }
}
