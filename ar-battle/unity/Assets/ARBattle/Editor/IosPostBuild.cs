#if UNITY_IOS
using System.IO;
using UnityEditor;
using UnityEditor.Callbacks;
using UnityEditor.iOS.Xcode;

namespace ARBattle.EditorTools
{
    /// <summary>Info.plist entries Unity has no setting for.</summary>
    public static class IosPostBuild
    {
        [PostProcessBuild(100)]
        public static void OnPostprocessBuild(BuildTarget target, string path)
        {
            if (target != BuildTarget.iOS) return;
            string plistPath = Path.Combine(path, "Info.plist");
            var plist = new PlistDocument();
            plist.ReadFromFile(plistPath);
            var root = plist.root;
            // Without this, iOS silently blocks the connection to a server on the home network.
            root.SetString("NSLocalNetworkUsageDescription", "Нужно для подключения к игровому серверу в вашей сети Wi-Fi.");
            // Keep what Unity and ARKit already require (arm64, metal) and make sure ARKit is among them.
            var caps = root["UIRequiredDeviceCapabilities"] as PlistElementArray ?? root.CreateArray("UIRequiredDeviceCapabilities");
            if (!caps.values.Exists(v => v.AsString() == "arkit")) caps.AddString("arkit");
            root.SetBoolean("ITSAppUsesNonExemptEncryption", false);
            plist.WriteToFile(plistPath);
        }
    }
}
#endif
