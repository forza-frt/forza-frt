using System;
using System.IO;
using System.Linq;
using ARBattle.Game;
using Unity.XR.CoreUtils;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEditor.XR.Management;
using UnityEditor.XR.Management.Metadata;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.XR;
using UnityEngine.XR.ARFoundation;
using UnityEngine.XR.Management;

namespace ARBattle.EditorTools
{
    /// <summary>
    /// Everything that would otherwise be clicked by hand: player settings, ARCore and ARKit, the scene and the builds.
    /// Command line: Unity -batchmode -quit -projectPath unity -executeMethod ARBattle.EditorTools.ProjectSetup.BuildAndroid (or BuildIOS)
    /// </summary>
    public static class ProjectSetup
    {
        const string ScenePath = "Assets/ARBattle/Scenes/Main.unity";
        const string XrSettingsPath = "Assets/XR/XRGeneralSettingsPerBuildTarget.asset";
        const string ApkPath = "Builds/ARBattle.apk";
        const string XcodePath = "Builds/iOS";

        /// <summary>Applies every setting and rebuilds the scene from code.</summary>
        [MenuItem("AR Battle/Setup project")]
        public static void Setup() => Configure(true);

        /// <summary>
        /// Builds create the scene only when it is missing: regenerating it would give every object new ids
        /// and turn each build into a large meaningless diff.
        /// </summary>
        static void Configure(bool rebuildScene)
        {
            ConfigurePlayer();
            ConfigureXR();
            if (rebuildScene || !File.Exists(ScenePath)) CreateScene();
            else EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
            AssetDatabase.SaveAssets();
            Debug.Log("[ARBattle] Project configured");
        }

        [MenuItem("AR Battle/Build Android APK")]
        public static void BuildAndroid()
        {
            EditorUserBuildSettings.buildAppBundle = false;
            Build(BuildTarget.Android, BuildTargetGroup.Android, ApkPath);
        }

        /// <summary>
        /// Exports the Xcode project. Works on Windows too; turning it into an .ipa needs macOS
        /// (see .github/workflows/ar-battle-ios.yml).
        /// </summary>
        [MenuItem("AR Battle/Export iOS Xcode project")]
        public static void BuildIOS() => Build(BuildTarget.iOS, BuildTargetGroup.iOS, XcodePath);

        static void Build(BuildTarget target, BuildTargetGroup group, string path)
        {
            try
            {
                if (EditorUserBuildSettings.activeBuildTarget != target)
                    EditorUserBuildSettings.SwitchActiveBuildTarget(group, target);
                Configure(false);
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path)));
                var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
                {
                    scenes = new[] { ScenePath },
                    locationPathName = path,
                    target = target,
                    targetGroup = group,
                    options = BuildOptions.None,
                });
                var s = report.summary;
                Debug.Log($"[ARBattle] Build {s.result}: {s.outputPath}, {s.totalSize / (1024 * 1024)} MB, {s.totalErrors} errors");
                if (s.result != BuildResult.Succeeded) Fail("Build " + s.result);
            }
            catch (Exception e)
            {
                Debug.LogException(e);
                Fail(e.Message);
            }
        }

        static void Fail(string message)
        {
            if (Application.isBatchMode) EditorApplication.Exit(1);
            else EditorUtility.DisplayDialog("AR Battle", message, "OK");
        }

        static void ConfigurePlayer()
        {
            PlayerSettings.companyName = "ARBattle";
            PlayerSettings.productName = "AR Battle";
            PlayerSettings.bundleVersion = "0.1.0";
            PlayerSettings.SetApplicationIdentifier(UnityEditor.Build.NamedBuildTarget.Android, "com.arbattle.game");
            PlayerSettings.defaultInterfaceOrientation = UIOrientation.Portrait;
            PlayerSettings.Android.minSdkVersion = AndroidSdkVersions.AndroidApiLevel24; // ARCore "required" minimum
            PlayerSettings.Android.targetSdkVersion = AndroidSdkVersions.AndroidApiLevelAuto;
            PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64; // ARCore ships 64-bit only on new devices
            PlayerSettings.SetScriptingBackend(UnityEditor.Build.NamedBuildTarget.Android, ScriptingImplementation.IL2CPP);
            PlayerSettings.Android.forceInternetPermission = true;
            // ARCore's camera background needs OpenGL ES 3; Vulkan support varies by device.
            PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
            PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { UnityEngine.Rendering.GraphicsDeviceType.OpenGLES3 });
            PlayerSettings.SetManagedStrippingLevel(UnityEditor.Build.NamedBuildTarget.Android, ManagedStrippingLevel.Low);

            // iOS: ARKit needs iOS 11, but recent Xcode only targets 15 and later.
            PlayerSettings.SetApplicationIdentifier(UnityEditor.Build.NamedBuildTarget.iOS, "com.arbattle.game");
            PlayerSettings.iOS.targetOSVersionString = "15.0";
            PlayerSettings.iOS.sdkVersion = iOSSdkVersion.DeviceSDK;
            PlayerSettings.iOS.cameraUsageDescription = "Камера нужна, чтобы видеть соперника и его маркер.";
            PlayerSettings.iOS.locationUsageDescription = "Геолокация нужна только для поиска соперников рядом. Точные координаты никуда не передаются.";
            // Signing happens later: in CI the archive is unsigned, and Sideloadly signs it with the player's Apple ID.
            PlayerSettings.iOS.appleEnableAutomaticSigning = false;
            PlayerSettings.SetScriptingBackend(UnityEditor.Build.NamedBuildTarget.iOS, ScriptingImplementation.IL2CPP);
            PlayerSettings.SetManagedStrippingLevel(UnityEditor.Build.NamedBuildTarget.iOS, ManagedStrippingLevel.Low);
            // A home-network server is ws://, not wss://.
            PlayerSettings.insecureHttpOption = InsecureHttpOption.AlwaysAllowed;

            // Both input backends: the UI uses the Input System, GPS uses the legacy LocationService.
            var settings = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/ProjectSettings.asset").FirstOrDefault();
            if (settings != null)
            {
                var so = new SerializedObject(settings);
                var handler = so.FindProperty("activeInputHandler");
                if (handler != null && handler.intValue != 2) { handler.intValue = 2; so.ApplyModifiedProperties(); }
            }
        }

        static void ConfigureXR()
        {
            Directory.CreateDirectory(Path.GetDirectoryName(XrSettingsPath));
            if (!EditorBuildSettings.TryGetConfigObject(XRGeneralSettings.k_SettingsKey, out XRGeneralSettingsPerBuildTarget perTarget) || perTarget == null)
            {
                perTarget = AssetDatabase.LoadAssetAtPath<XRGeneralSettingsPerBuildTarget>(XrSettingsPath);
                if (perTarget == null)
                {
                    perTarget = ScriptableObject.CreateInstance<XRGeneralSettingsPerBuildTarget>();
                    AssetDatabase.CreateAsset(perTarget, XrSettingsPath);
                }
                EditorBuildSettings.AddConfigObject(XRGeneralSettings.k_SettingsKey, perTarget, true);
            }

            AssignLoader(perTarget, BuildTargetGroup.Android, "UnityEngine.XR.ARCore.ARCoreLoader");
            AssignLoader(perTarget, BuildTargetGroup.iOS, "UnityEngine.XR.ARKit.ARKitLoader");
            EditorUtility.SetDirty(perTarget);

            // The app cannot run without ARKit, so the App Store and sideloading tools only offer it to capable iPhones.
            var arkit = UnityEditor.XR.ARKit.ARKitSettings.GetOrCreateSettings();
            arkit.requirement = UnityEditor.XR.ARKit.ARKitSettings.Requirement.Required;
            arkit.faceTracking = false;
            EditorUtility.SetDirty(arkit);
            EnableArKitForBuild();

            // ARCore itself is required, but depth is not used: requiring it would hide the app from most phones.
            var arcore = UnityEditor.XR.ARCore.ARCoreSettings.GetOrCreateSettings();
            arcore.requirement = UnityEditor.XR.ARCore.ARCoreSettings.Requirement.Required;
            arcore.depth = UnityEditor.XR.ARCore.ARCoreSettings.Requirement.Optional;
            EditorUtility.SetDirty(arcore);
        }

        const string ArKitDefine = "UNITY_XR_ARKIT_LOADER_ENABLED";

        /// <summary>
        /// The ARKit package learns that its loader is on from an editor-window coroutine, which never runs in batch mode.
        /// A command-line build then leaves out libUnityARKit.a and compiles ARKit as stubs: the app starts, but no AR
        /// session ever runs and iOS never even asks for the camera. Do the package's own check by hand instead.
        /// </summary>
        static void EnableArKitForBuild()
        {
            var ios = UnityEditor.Build.NamedBuildTarget.iOS;
            var defines = PlayerSettings.GetScriptingDefineSymbols(ios).Split(';', StringSplitOptions.RemoveEmptyEntries).ToList();
            if (!defines.Contains(ArKitDefine))
            {
                defines.Add(ArKitDefine);
                PlayerSettings.SetScriptingDefineSymbols(ios, string.Join(";", defines));
            }

            var processor = typeof(UnityEditor.XR.ARKit.ARKitSettings).Assembly.GetType("UnityEditor.XR.ARKit.ARKitBuildProcessor");
            var field = processor?.GetField("loaderEnabled", System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
            if (field == null) throw new InvalidOperationException("ARKit package changed: ARKitBuildProcessor.loaderEnabled not found");
            field.SetValue(null, true);
        }

        static void AssignLoader(XRGeneralSettingsPerBuildTarget perTarget, BuildTargetGroup group, string loader)
        {
            if (!perTarget.HasSettingsForBuildTarget(group)) perTarget.CreateDefaultSettingsForBuildTarget(group);
            if (!perTarget.HasManagerSettingsForBuildTarget(group)) perTarget.CreateDefaultManagerSettingsForBuildTarget(group);
            var general = perTarget.SettingsForBuildTarget(group);
            general.InitManagerOnStart = true;
            XRPackageMetadataStore.AssignLoader(general.AssignedSettings, loader, group);
            EditorUtility.SetDirty(general);
        }

        static void CreateScene()
        {
            Directory.CreateDirectory(Path.GetDirectoryName(ScenePath));
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            var session = new GameObject("AR Session", typeof(ARSession), typeof(ARInputManager));

            var originGo = new GameObject("XR Origin", typeof(XROrigin));
            var origin = originGo.GetComponent<XROrigin>();
            var offset = new GameObject("Camera Offset");
            offset.transform.SetParent(originGo.transform, false);
            var camGo = new GameObject("Main Camera", typeof(Camera), typeof(AudioListener),
                typeof(ARCameraManager), typeof(ARCameraBackground), typeof(TrackedPoseDriver));
            camGo.tag = "MainCamera";
            camGo.transform.SetParent(offset.transform, false);
            var cam = camGo.GetComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = Color.black;
            cam.nearClipPlane = 0.1f;
            cam.farClipPlane = 50f;
            var pose = camGo.GetComponent<TrackedPoseDriver>();
            pose.positionInput = new InputActionProperty(new InputAction("Position", binding: "<HandheldARInputDevice>/devicePosition"));
            pose.rotationInput = new InputActionProperty(new InputAction("Rotation", binding: "<HandheldARInputDevice>/deviceRotation"));
            origin.Camera = cam;
            origin.CameraFloorOffsetObject = offset;

            var markers = camGo.AddComponent<MarkerCamera>();
            markers.CameraManager = camGo.GetComponent<ARCameraManager>();
            markers.Camera = cam;

            var app = new GameObject("App").AddComponent<AppRoot>();
            app.Session = session.GetComponent<ARSession>();
            app.Markers = markers;
            app.ArCamera = cam;

            EditorSceneManager.SaveScene(scene, ScenePath);
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
        }

        [MenuItem("AR Battle/Export markers for printing")]
        public static void ExportMarkers()
        {
            const string dir = "Markers";
            Directory.CreateDirectory(dir);
            for (int id = 0; id < Core.Vision.MarkerDictionary.Count; id++)
            {
                var tex = MarkerTexture.Create(id, 100);
                File.WriteAllBytes(Path.Combine(dir, $"marker_{id:00}.png"), tex.EncodeToPNG());
                UnityEngine.Object.DestroyImmediate(tex);
            }
            Debug.Log("[ARBattle] Markers written to " + Path.GetFullPath(dir) + ". Print each black square 18 cm wide.");
        }
    }
}
