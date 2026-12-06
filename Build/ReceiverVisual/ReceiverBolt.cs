#if !RECEIVER_PREFAB_AUTHORING
using BepInEx;
#endif
using System.Collections;
using UnityEngine;
using UnityEngine.Animations;

namespace Hawks.ArReceiverVisual
{
#if !RECEIVER_PREFAB_AUTHORING
    [BepInPlugin("hawks.ar-receiver-visual", "Hawks's AR Receiver Visuals", "1.0.1")]
    public sealed class ReceiverVisualPlugin : BaseUnityPlugin { }
#endif

    public sealed class ReceiverBolt : MonoBehaviour
    {
        [SerializeField] private Transform[] boltVisuals = System.Array.Empty<Transform>();

        private Part[] parts;
        private Transform upper;
        private Coroutine attachRoutine;

        private sealed class Part
        {
            public MeshRenderer Source;
            public MeshFilter Mesh;
            public MeshRenderer Attached;
        }

        private void Awake()
        {
            parts = new Part[boltVisuals.Length];
            for (int i = 0; i < parts.Length; i++)
            {
                Transform visual = boltVisuals[i];
                if (!visual)
                    continue;
                var renderer = visual.GetComponent<MeshRenderer>();
                var mesh = visual.GetComponent<MeshFilter>();
                if (!renderer || !mesh)
                    continue;
                parts[i] = new Part
                {
                    Source = renderer,
                    Mesh = mesh,
                };
            }
        }

        private void OnEnable() => SyncReceiver(force: true);

        private void OnDisable()
        {
            if (attachRoutine != null)
                StopCoroutine(attachRoutine);
            attachRoutine = null;
            RetireVisuals();
            upper = null;
        }

        private void OnTransformChildrenChanged() => SyncReceiver(force: false);

        private Transform MountedUpper() => transform.childCount == 0
            ? null : transform.GetChild(transform.childCount - 1);

        private void SyncReceiver(bool force)
        {
            if (parts == null)
                return;
            var mounted = MountedUpper();
            if (!force && mounted == upper)
                return;
            RetireVisuals();
            upper = mounted;
            foreach (var part in parts)
            {
                if (part?.Source)
                    part.Source.enabled = upper;
            }
            // EFT destroys icon preview children synchronously. Let that call
            // unwind before creating any new Transform hierarchy.
            if (upper && isActiveAndEnabled && attachRoutine == null)
                attachRoutine = StartCoroutine(AttachAfterHierarchyChange());
        }

        private void RetireVisuals()
        {
            if (parts == null)
                return;
            foreach (var part in parts)
            {
                if (part == null)
                    continue;
                if (part.Attached)
                {
                    part.Attached.enabled = false;
                    Destroy(part.Attached.gameObject);
                }
                part.Attached = null;
            }
        }

        private IEnumerator AttachAfterHierarchyChange()
        {
            yield return null;
            attachRoutine = null;
            var mounted = MountedUpper();
            if (!mounted || mounted != upper || !isActiveAndEnabled)
                yield break;
            AttachVisuals(mounted);
        }

        private void AttachVisuals(Transform mounted)
        {
            foreach (var part in parts)
            {
                if (part == null || !part.Source || !part.Mesh)
                    continue;

                var source = part.Source;
                var visual = new GameObject(source.name + "_receiver_visual");
                visual.layer = source.gameObject.layer;
                visual.transform.SetParent(mounted, false);
                visual.transform.SetPositionAndRotation(source.transform.position, source.transform.rotation);
                visual.AddComponent<MeshFilter>().sharedMesh = part.Mesh.sharedMesh;
                var renderer = visual.AddComponent<MeshRenderer>();
                renderer.sharedMaterials = source.sharedMaterials;
                renderer.shadowCastingMode = source.shadowCastingMode;
                renderer.receiveShadows = source.receiveShadows;
                renderer.lightProbeUsage = source.lightProbeUsage;
                renderer.reflectionProbeUsage = source.reflectionProbeUsage;
                renderer.probeAnchor = source.probeAnchor;
                renderer.motionVectorGenerationMode = source.motionVectorGenerationMode;
                renderer.renderingLayerMask = source.renderingLayerMask;
                if (source.HasPropertyBlock())
                {
                    var properties = new MaterialPropertyBlock();
                    source.GetPropertyBlock(properties);
                    renderer.SetPropertyBlock(properties);
                }

                var constraint = visual.AddComponent<ParentConstraint>();
                constraint.AddSource(new ConstraintSource { sourceTransform = source.transform, weight = 1 });
                constraint.locked = true;
                constraint.constraintActive = true;
                part.Attached = renderer;
                source.enabled = false;
            }
        }
    }
}
