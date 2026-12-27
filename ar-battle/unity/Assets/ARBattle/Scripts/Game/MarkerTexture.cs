using ARBattle.Core.Vision;
using UnityEngine;

namespace ARBattle.Game
{
    public static class MarkerTexture
    {
        /// <summary>Marker with a one-cell white margin: the detector needs light around the black border.</summary>
        public static Texture2D Create(int id, int cellPx = 1)
        {
            int cells = MarkerDictionary.Cells + 2, size = cells * cellPx;
            var tex = new Texture2D(size, size, TextureFormat.RGB24, false) { filterMode = FilterMode.Point, wrapMode = TextureWrapMode.Clamp };
            ushort code = MarkerDictionary.Codes[id];
            var px = new Color32[size * size];
            for (int y = 0; y < size; y++)
                for (int x = 0; x < size; x++)
                {
                    int col = x / cellPx - 1, row = cells - 1 - y / cellPx - 1; // texture rows go bottom-up
                    bool white;
                    if (col < 0 || row < 0 || col >= MarkerDictionary.Cells || row >= MarkerDictionary.Cells) white = true;
                    else if (col == 0 || row == 0 || col == MarkerDictionary.Cells - 1 || row == MarkerDictionary.Cells - 1) white = false;
                    else white = MarkerDictionary.Get(code, row - 1, col - 1);
                    px[y * size + x] = white ? new Color32(255, 255, 255, 255) : new Color32(0, 0, 0, 255);
                }
            tex.SetPixels32(px);
            tex.Apply();
            return tex;
        }
    }
}
