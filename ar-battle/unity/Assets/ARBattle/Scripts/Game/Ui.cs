using System;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem.UI;
using UnityEngine.UI;

namespace ARBattle.Game
{
    /// <summary>Builds uGUI from code, so screens are plain C# with no prefabs to keep in sync.</summary>
    public static class Ui
    {
        public static readonly Color Background = new Color(0.07f, 0.08f, 0.11f, 1f);
        public static readonly Color Card = new Color(0.13f, 0.15f, 0.2f, 1f);
        public static readonly Color Accent = new Color(0.95f, 0.33f, 0.24f, 1f);
        public static readonly Color Muted = new Color(0.6f, 0.64f, 0.7f, 1f);
        public static readonly Color Good = new Color(0.3f, 0.85f, 0.45f, 1f);

        static Font _font;
        public static Font Font => _font != null ? _font : _font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");

        public static Canvas CreateCanvas()
        {
            if (UnityEngine.Object.FindAnyObjectByType<EventSystem>() == null)
                new GameObject("EventSystem", typeof(EventSystem), typeof(InputSystemUIInputModule));
            var go = new GameObject("UI", typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            var canvas = go.GetComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            var scaler = go.GetComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1080, 1920);
            scaler.matchWidthOrHeight = 0.5f;
            return canvas;
        }

        public static RectTransform Rect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.transform.SetParent(parent, false);
            return (RectTransform)go.transform;
        }

        public static RectTransform Stretch(RectTransform r, float inset = 0)
        {
            r.anchorMin = Vector2.zero; r.anchorMax = Vector2.one;
            r.offsetMin = new Vector2(inset, inset); r.offsetMax = new Vector2(-inset, -inset);
            return r;
        }

        /// <summary>A full-screen page with a scrolling-free vertical column, respecting the notch.</summary>
        public static RectTransform Page(Transform parent, string name, bool opaque = true)
        {
            var r = Stretch(Rect(name, parent));
            if (opaque) r.gameObject.AddComponent<Image>().color = Background;
            var safe = Rect("Safe", r);
            safe.gameObject.AddComponent<SafeArea>();
            var column = Stretch(Rect("Column", safe), 48);
            var v = column.gameObject.AddComponent<VerticalLayoutGroup>();
            v.spacing = 24; v.childAlignment = TextAnchor.UpperCenter;
            v.childControlWidth = v.childControlHeight = true;
            v.childForceExpandWidth = true; v.childForceExpandHeight = false;
            return column;
        }

        public static Text Label(Transform parent, string text, int size = 44, Color? color = null,
            TextAnchor align = TextAnchor.MiddleCenter, FontStyle style = FontStyle.Normal)
        {
            var r = Rect("Label", parent);
            var t = r.gameObject.AddComponent<Text>();
            t.font = Font; t.text = text; t.fontSize = size; t.color = color ?? Color.white;
            t.alignment = align; t.fontStyle = style;
            t.horizontalOverflow = HorizontalWrapMode.Wrap; t.verticalOverflow = VerticalWrapMode.Overflow;
            t.raycastTarget = false;
            r.gameObject.AddComponent<LayoutElement>().minHeight = size * 1.4f;
            return t;
        }

        public static Button Button(Transform parent, string text, Action onClick, Color? color = null, float height = 140)
        {
            var r = Rect("Button", parent);
            var img = r.gameObject.AddComponent<Image>();
            img.color = color ?? Accent;
            var b = r.gameObject.AddComponent<Button>();
            b.targetGraphic = img;
            b.onClick.AddListener(() => onClick());
            r.gameObject.AddComponent<LayoutElement>().minHeight = height;
            var label = Label(r, text, 46, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            Stretch((RectTransform)label.transform);
            return b;
        }

        public static void SetText(Button b, string text) => b.GetComponentInChildren<Text>().text = text;

        public static InputField Input(Transform parent, string placeholder, string value = "",
            InputField.ContentType type = InputField.ContentType.Standard)
        {
            var r = Rect("Input", parent);
            r.gameObject.AddComponent<Image>().color = Card;
            r.gameObject.AddComponent<LayoutElement>().minHeight = 130;
            var text = Label(r, "", 44, Color.white, TextAnchor.MiddleLeft);
            text.raycastTarget = true; text.supportRichText = false;
            Stretch((RectTransform)text.transform, 28);
            var hint = Label(r, placeholder, 44, Muted, TextAnchor.MiddleLeft, FontStyle.Italic);
            Stretch((RectTransform)hint.transform, 28);
            var f = r.gameObject.AddComponent<InputField>();
            f.textComponent = text; f.placeholder = hint; f.contentType = type; f.text = value;
            return f;
        }

        public static Image Picture(Transform parent, float size, Color color)
        {
            var r = Rect("Picture", parent);
            var img = r.gameObject.AddComponent<Image>();
            img.color = color;
            var le = r.gameObject.AddComponent<LayoutElement>();
            le.minHeight = le.preferredHeight = size; le.preferredWidth = size;
            img.preserveAspect = true;
            return img;
        }

        public static RectTransform Row(Transform parent, float height = 140)
        {
            var r = Rect("Row", parent);
            var h = r.gameObject.AddComponent<HorizontalLayoutGroup>();
            h.spacing = 20; h.childControlWidth = h.childControlHeight = true; h.childForceExpandWidth = true;
            r.gameObject.AddComponent<LayoutElement>().minHeight = height;
            return r;
        }

        public static void Space(Transform parent, float height) =>
            Rect("Space", parent).gameObject.AddComponent<LayoutElement>().minHeight = height;

        public static void Clear(Transform t)
        {
            for (int i = t.childCount - 1; i >= 0; i--) UnityEngine.Object.Destroy(t.GetChild(i).gameObject);
        }
    }

    /// <summary>Keeps content out of the notch and the gesture bar.</summary>
    public sealed class SafeArea : MonoBehaviour
    {
        Rect _applied;

        void Update()
        {
            var s = UnityEngine.Screen.safeArea;
            if (s == _applied || UnityEngine.Screen.width == 0) return;
            _applied = s;
            var r = (RectTransform)transform;
            r.anchorMin = new Vector2(s.xMin / UnityEngine.Screen.width, s.yMin / UnityEngine.Screen.height);
            r.anchorMax = new Vector2(s.xMax / UnityEngine.Screen.width, s.yMax / UnityEngine.Screen.height);
            r.offsetMin = r.offsetMax = Vector2.zero;
        }
    }
}
