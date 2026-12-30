using System;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem.UI;
using UnityEngine.UI;

namespace ARBattle.Game
{
    /// <summary>
    /// Builds uGUI from code, so screens are plain C# with no prefabs to keep in sync.
    /// One look everywhere: black and graphite, neon blue for you, orange for the opponent.
    /// Only glyphs every system font has are used (● ○ × ‹ › ◄ ► ▲ ▼ ≡), so nothing renders as a box.
    /// </summary>
    public static class Ui
    {
        public static readonly Color Background = Hex(0x0A0B0F);
        public static readonly Color Graphite = Hex(0x14171E);
        public static readonly Color Card = Hex(0x1C2029);
        public static readonly Color Line = Hex(0x2C313D);
        public static readonly Color Blue = Hex(0x22D3FF);
        public static readonly Color Orange = Hex(0xFF7A1F);
        public static readonly Color Red = Hex(0xFF3B4E);
        public static readonly Color Good = Hex(0x3DDC84);
        public static readonly Color Ink = Hex(0xF2F4F8);
        public static readonly Color Muted = Hex(0x8A93A6);
        public static readonly Color Accent = Orange;
        public static readonly Color None = new Color(0, 0, 0, 0);

        public static Color Hex(int rgb, float a = 1) =>
            new Color((rgb >> 16 & 255) / 255f, (rgb >> 8 & 255) / 255f, (rgb & 255) / 255f, a);
        public static Color Fade(Color c, float a) => new Color(c.r, c.g, c.b, a);
        public static string Html(Color c) => "#" + ColorUtility.ToHtmlStringRGB(c);

        static Font _font;
        public static Font Font => _font != null ? _font : _font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");

        // ───── generated sprites: rounded corners and circles without any image assets ─────

        static Sprite _rounded, _circle;
        public static Sprite Rounded => _rounded != null ? _rounded : _rounded = MakeSprite(96, 30, true);
        public static Sprite Circle => _circle != null ? _circle : _circle = MakeSprite(128, 64, false);

        static Sprite MakeSprite(int size, int radius, bool sliced)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
            var px = new Color32[size * size];
            for (int y = 0; y < size; y++)
                for (int x = 0; x < size; x++)
                {
                    float fx = x + 0.5f, fy = y + 0.5f;
                    float cx = Mathf.Clamp(fx, radius, size - radius), cy = Mathf.Clamp(fy, radius, size - radius);
                    float d = Mathf.Sqrt((fx - cx) * (fx - cx) + (fy - cy) * (fy - cy));
                    byte a = (byte)(Mathf.Clamp01(radius - d + 0.5f) * 255);
                    px[y * size + x] = new Color32(255, 255, 255, a);
                }
            tex.SetPixels32(px);
            tex.Apply(false, true);
            float b = sliced ? radius : 0;
            return Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100, 0,
                SpriteMeshType.FullRect, new Vector4(b, b, b, b));
        }

        // ───── layout primitives ─────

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

        /// <summary>Fixed-size element pinned to <paramref name="anchor"/> (0..1 on both axes), pivot on the same point.</summary>
        public static RectTransform At(RectTransform r, Vector2 anchor, Vector2 pos, Vector2 size)
        {
            r.anchorMin = r.anchorMax = r.pivot = anchor;
            r.anchoredPosition = pos;
            r.sizeDelta = size;
            return r;
        }

        /// <summary>Full-width band at height <paramref name="anchorY"/>, inset from both sides.</summary>
        public static RectTransform Band(RectTransform r, float anchorY, float y, float height, float inset = 0)
        {
            r.anchorMin = new Vector2(0, anchorY); r.anchorMax = new Vector2(1, anchorY);
            r.pivot = new Vector2(0.5f, anchorY);
            r.anchoredPosition = new Vector2(0, y);
            r.sizeDelta = new Vector2(-inset * 2, height);
            return r;
        }

        /// <summary>Full-screen page with a vertical column, kept out of the notch and gesture bar.</summary>
        public static RectTransform Page(Transform parent, string name, bool opaque = true)
        {
            var r = Stretch(Rect(name, parent));
            if (opaque) r.gameObject.AddComponent<Image>().color = Background;
            var safe = Rect("Safe", r);
            safe.gameObject.AddComponent<SafeArea>();
            var column = Stretch(Rect("Column", safe), 56);
            var v = column.gameObject.AddComponent<VerticalLayoutGroup>();
            v.spacing = 26; v.childAlignment = TextAnchor.UpperCenter;
            v.childControlWidth = v.childControlHeight = true;
            v.childForceExpandWidth = true; v.childForceExpandHeight = false;
            return column;
        }

        public static Text Label(Transform parent, string text, int size = 40, Color? color = null,
            TextAnchor align = TextAnchor.MiddleCenter, FontStyle style = FontStyle.Normal)
        {
            var r = Rect("Label", parent);
            var t = r.gameObject.AddComponent<UnityEngine.UI.Text>();
            t.font = Font; t.text = text; t.fontSize = size; t.color = color ?? Ink;
            t.alignment = align; t.fontStyle = style;
            t.horizontalOverflow = HorizontalWrapMode.Wrap; t.verticalOverflow = VerticalWrapMode.Overflow;
            t.raycastTarget = false;
            r.gameObject.AddComponent<LayoutElement>().minHeight = size * 1.35f;
            return t;
        }

        /// <summary>Label with a dark outline, readable over any camera image.</summary>
        public static Text Overlay(Transform parent, string text, int size, Color? color = null, FontStyle style = FontStyle.Bold)
        {
            var t = Label(parent, text, size, color, TextAnchor.MiddleCenter, style);
            var o = t.gameObject.AddComponent<Outline>();
            o.effectColor = new Color(0, 0, 0, 0.75f);
            o.effectDistance = new Vector2(2, -2);
            return t;
        }

        public static Image Panel(Transform parent, Color color, bool rounded = true, string name = "Panel")
        {
            var r = Rect(name, parent);
            var img = r.gameObject.AddComponent<Image>();
            img.color = color;
            if (rounded) { img.sprite = Rounded; img.type = Image.Type.Sliced; }
            img.raycastTarget = false;
            return img;
        }

        public static Image Dot(Transform parent, float size, Color color, string name = "Dot")
        {
            var r = Rect(name, parent);
            r.sizeDelta = new Vector2(size, size);
            var img = r.gameObject.AddComponent<Image>();
            img.sprite = Circle; img.color = color; img.raycastTarget = false;
            var le = r.gameObject.AddComponent<LayoutElement>();
            le.minWidth = le.preferredWidth = le.minHeight = le.preferredHeight = size;
            return img;
        }

        /// <summary>Circle drawn as a pie, for cooldowns and reloads: 0 empty, 1 full.</summary>
        public static Image Ring(Transform parent, Color color)
        {
            var img = Stretch(Rect("Ring", parent)).gameObject.AddComponent<Image>();
            img.sprite = Circle; img.color = color; img.raycastTarget = false;
            img.type = Image.Type.Filled; img.fillMethod = Image.FillMethod.Radial360;
            img.fillOrigin = (int)Image.Origin360.Top; img.fillClockwise = true; img.fillAmount = 1;
            return img;
        }

        public enum Style { Primary, Accent, Secondary, Ghost, Danger }

        public static Button Button(Transform parent, string text, Action onClick, Style style = Style.Primary, float height = 140)
        {
            var r = Rect("Button", parent);
            var img = r.gameObject.AddComponent<Image>();
            img.sprite = Rounded; img.type = Image.Type.Sliced;
            Color fill, ink;
            switch (style)
            {
                case Style.Primary: fill = Blue; ink = Background; break;
                case Style.Accent: fill = Orange; ink = Background; break;
                case Style.Danger: fill = Red; ink = Ink; break;
                case Style.Ghost: fill = None; ink = Muted; break;
                default: fill = Card; ink = Ink; break;
            }
            img.color = fill;
            var b = r.gameObject.AddComponent<UnityEngine.UI.Button>();
            b.targetGraphic = img;
            var colors = b.colors;
            colors.pressedColor = new Color(0.75f, 0.75f, 0.75f, 1);
            colors.disabledColor = new Color(1, 1, 1, 0.35f);
            b.colors = colors;
            b.onClick.AddListener(() => onClick());
            r.gameObject.AddComponent<LayoutElement>().minHeight = height;
            var label = Label(r, text, style == Style.Ghost ? 36 : 42, ink, TextAnchor.MiddleCenter, style == Style.Ghost ? FontStyle.Normal : FontStyle.Bold);
            Stretch((RectTransform)label.transform, 12);
            return b;
        }

        public static void SetText(UnityEngine.UI.Button b, string text) => b.GetComponentInChildren<UnityEngine.UI.Text>().text = text;

        /// <summary>A big tappable card: accent stripe, title, one line of explanation.</summary>
        public static UnityEngine.UI.Button ModeCard(Transform parent, string title, string subtitle, Color accent, Action onClick)
        {
            var r = Rect("Mode", parent);
            var img = r.gameObject.AddComponent<Image>();
            img.sprite = Rounded; img.type = Image.Type.Sliced; img.color = Card;
            var b = r.gameObject.AddComponent<UnityEngine.UI.Button>();
            b.targetGraphic = img;
            b.onClick.AddListener(() => onClick());
            r.gameObject.AddComponent<LayoutElement>().minHeight = 230;

            var stripe = Panel(r, accent, true, "Stripe").rectTransform;
            stripe.anchorMin = new Vector2(0, 0); stripe.anchorMax = new Vector2(0, 1);
            stripe.pivot = new Vector2(0, 0.5f); stripe.sizeDelta = new Vector2(14, -60); stripe.anchoredPosition = new Vector2(34, 0);

            var t = Label(r, title, 54, Ink, TextAnchor.LowerLeft, FontStyle.Bold).rectTransform;
            t.anchorMin = new Vector2(0, 0.5f); t.anchorMax = new Vector2(1, 1);
            t.offsetMin = new Vector2(84, 0); t.offsetMax = new Vector2(-110, -34);
            var s = Label(r, subtitle, 32, Muted, TextAnchor.UpperLeft).rectTransform;
            s.anchorMin = new Vector2(0, 0); s.anchorMax = new Vector2(1, 0.5f);
            s.offsetMin = new Vector2(84, 30); s.offsetMax = new Vector2(-110, -8);
            var arrow = Label(r, "›", 90, accent, TextAnchor.MiddleCenter, FontStyle.Bold).rectTransform;
            At(arrow, new Vector2(1, 0.5f), new Vector2(-30, 6), new Vector2(80, 120));
            return b;
        }

        /// <summary>Small selectable pill; <paramref name="selected"/> fills it blue.</summary>
        public static UnityEngine.UI.Button Chip(Transform parent, string text, bool selected, Action onClick, float height = 110)
        {
            var b = Button(parent, text, onClick, selected ? Style.Primary : Style.Secondary, height);
            b.GetComponentInChildren<UnityEngine.UI.Text>().fontSize = 38;
            return b;
        }

        public static void Toggle(Transform parent, string text, bool value, Action<bool> changed)
        {
            var row = Row(parent, 120);
            row.GetComponent<HorizontalLayoutGroup>().childForceExpandWidth = false;
            var l = Label(row, text, 38, Ink, TextAnchor.MiddleLeft);
            l.GetComponent<LayoutElement>().flexibleWidth = 1;
            UnityEngine.UI.Button b = null;
            b = Chip(row, value ? "ВКЛ" : "ВЫКЛ", value, () => changed(!value), 100);
            b.GetComponent<LayoutElement>().preferredWidth = 220;
        }

        public static InputField Input(Transform parent, string placeholder, string value = "",
            InputField.ContentType type = InputField.ContentType.Standard)
        {
            var r = Rect("Input", parent);
            var bg = r.gameObject.AddComponent<Image>();
            bg.sprite = Rounded; bg.type = Image.Type.Sliced; bg.color = Card;
            r.gameObject.AddComponent<LayoutElement>().minHeight = 130;
            var text = Label(r, "", 42, Ink, TextAnchor.MiddleLeft);
            text.raycastTarget = true; text.supportRichText = false;
            Stretch((RectTransform)text.transform, 34);
            var hint = Label(r, placeholder, 42, Muted, TextAnchor.MiddleLeft);
            Stretch((RectTransform)hint.transform, 34);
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

        /// <summary>Round avatar: the player's colour with the first letter of the nickname.</summary>
        public static RectTransform Avatar(Transform parent, int avatar, string nickname, float size)
        {
            var dot = Dot(parent, size, AvatarColor(avatar), "Avatar");
            var letter = Label(dot.transform, string.IsNullOrEmpty(nickname) ? "?" : nickname.Substring(0, 1).ToUpperInvariant(),
                (int)(size * 0.48f), Background, TextAnchor.MiddleCenter, FontStyle.Bold);
            Stretch(letter.rectTransform);
            return dot.rectTransform;
        }

        public static Color AvatarColor(int i) => Color.HSVToRGB((i % 8) / 8f, 0.55f, 0.95f);

        public static RectTransform Row(Transform parent, float height = 140, float spacing = 20)
        {
            var r = Rect("Row", parent);
            var h = r.gameObject.AddComponent<HorizontalLayoutGroup>();
            h.spacing = spacing; h.childControlWidth = h.childControlHeight = true; h.childForceExpandWidth = true;
            h.childForceExpandHeight = true; h.childAlignment = TextAnchor.MiddleCenter;
            r.gameObject.AddComponent<LayoutElement>().minHeight = height;
            return r;
        }

        /// <summary>Number with a caption under it, on a card. Used for stats.</summary>
        public static Text Tile(Transform parent, string value, string caption, Color? color = null)
        {
            var bg = Panel(parent, Card, true, "Tile");
            var col = bg.gameObject.AddComponent<VerticalLayoutGroup>();
            col.childAlignment = TextAnchor.MiddleCenter; col.childControlHeight = col.childControlWidth = true;
            col.childForceExpandHeight = false; col.padding = new RectOffset(10, 10, 22, 22);
            var v = Label(bg.transform, value, 56, color ?? Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            Label(bg.transform, caption, 28, Muted);
            return v;
        }

        public static void Space(Transform parent, float height) =>
            Rect("Space", parent).gameObject.AddComponent<LayoutElement>().minHeight = height;

        /// <summary>Takes all free height in a column, pushing what follows to the bottom.</summary>
        public static void Flex(Transform parent) =>
            Rect("Flex", parent).gameObject.AddComponent<LayoutElement>().flexibleHeight = 1;

        public static void Clear(Transform t)
        {
            for (int i = t.childCount - 1; i >= 0; i--) UnityEngine.Object.Destroy(t.GetChild(i).gameObject);
        }

        public static void Haptic(bool strong)
        {
#if UNITY_ANDROID || UNITY_IOS
            if (Prefs.Haptics && strong) Handheld.Vibrate();
#endif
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

    /// <summary>Press-and-hold surface: FIRE keeps shooting while the thumb stays on it.</summary>
    public sealed class Press : MonoBehaviour, IPointerDownHandler, IPointerUpHandler, IPointerExitHandler
    {
        public bool Held { get; private set; }
        public Action Down;

        public void OnPointerDown(PointerEventData e) { Held = true; transform.localScale = Vector3.one * 0.93f; Down?.Invoke(); }
        public void OnPointerUp(PointerEventData e) => Release();
        public void OnPointerExit(PointerEventData e) => Release();
        void OnDisable() => Release();
        void Release() { Held = false; transform.localScale = Vector3.one; }
    }

    /// <summary>Expanding, fading ring: the radar while searching.</summary>
    public sealed class Ripple : MonoBehaviour
    {
        public float Period = 2.2f, Offset;
        Image _img;

        void Awake() => _img = GetComponent<Image>();

        void Update()
        {
            float t = Mathf.Repeat(Time.unscaledTime / Period + Offset, 1);
            transform.localScale = Vector3.one * Mathf.Lerp(0.25f, 1f, t);
            var c = _img.color; c.a = (1 - t) * 0.6f; _img.color = c;
        }
    }

    public sealed class Spin : MonoBehaviour
    {
        public float DegreesPerSecond = -220;
        void Update() => transform.Rotate(0, 0, DegreesPerSecond * Time.unscaledDeltaTime);
    }

    /// <summary>Player choices kept on the phone.</summary>
    public static class Prefs
    {
        static bool Get(string k, bool d) => PlayerPrefs.GetInt(k, d ? 1 : 0) != 0;
        static void Set(string k, bool v) { PlayerPrefs.SetInt(k, v ? 1 : 0); PlayerPrefs.Save(); }

        /// <summary>Shoot by itself while the crosshair is on a locked target: the whole game with one thumb.</summary>
        public static bool AutoFire { get => Get("arbattle.autofire", false); set => Set("arbattle.autofire", value); }
        public static bool Haptics { get => Get("arbattle.haptics", true); set => Set("arbattle.haptics", value); }
        public static int Radius
        {
            get { int r = PlayerPrefs.GetInt("arbattle.radius", 200); return Core.Geo.IsRadiusAllowed(r) ? r : 200; }
            set { PlayerPrefs.SetInt("arbattle.radius", value); PlayerPrefs.Save(); }
        }
        public static string Weapon
        {
            get { var w = PlayerPrefs.GetString("arbattle.weapon", "pulse"); return Core.Weapons.Find(w) != null ? w : "pulse"; }
            set { PlayerPrefs.SetString("arbattle.weapon", value); PlayerPrefs.Save(); }
        }
        public static int BestTraining { get => PlayerPrefs.GetInt("arbattle.bestTraining", 0); set { PlayerPrefs.SetInt("arbattle.bestTraining", value); PlayerPrefs.Save(); } }
    }
}
