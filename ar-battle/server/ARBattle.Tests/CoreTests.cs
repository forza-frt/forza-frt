using ARBattle.Core;
using ARBattle.Core.Protocol;
using ARBattle.Core.Vision;

namespace ARBattle.Tests;

public class CodecTests
{
    [Fact]
    public void Client_messages_round_trip()
    {
        var fire = new Fire { Seq = 7, Target = new TargetEvidence { MarkerId = 4, AimX = 0.1f, AimY = -0.2f, RangeM = 3.5f, AgeMs = 30 } };
        var back = Assert.IsType<Fire>(Codec.DecodeFromClient(Codec.Encode(fire)));
        Assert.Equal(7, back.Seq);
        Assert.Equal(fire.Target, back.Target);
    }

    [Fact]
    public void Server_messages_round_trip()
    {
        var m = new MatchState { MatchId = "x", You = 1, Phase = MatchPhase.Live, Fighters = [new FighterState { Health = 60, Card = new PlayerCard { Nickname = "Ann" } }] };
        var back = Assert.IsType<MatchState>(Codec.DecodeFromServer(Codec.Encode(m)));
        Assert.Equal(MatchPhase.Live, back.Phase);
        Assert.Equal("Ann", back.Fighters[0].Card.Nickname);
    }

    [Theory]
    [InlineData("")]
    [InlineData("not json")]
    [InlineData("[]")]
    [InlineData("{\"t\":\"Nope\"}")]
    [InlineData("{\"t\":\"Welcome\",\"d\":{}}")]                     // a server message sent by a client
    [InlineData("{\"t\":\"Fire\",\"d\":{\"Seq\":\"many\"}}")]
    [InlineData("{\"t\":\"Fire\",\"d\":{\"Seq\":99999999999}}")]
    [InlineData("{\"t\":\"Fire\",\"d\":{\"$type\":\"System.IO.FileInfo\"}}")]
    public void Garbage_from_a_client_is_dropped(string json)
    {
        var m = Codec.DecodeFromClient(json);
        Assert.True(m == null || m is Fire, $"decoded {m?.GetType().Name}");
    }

    [Fact]
    public void Missing_body_decodes_to_defaults() =>
        Assert.IsType<CancelFind>(Codec.DecodeFromClient("{\"t\":\"CancelFind\"}"));
}

public class ProgressionTests
{
    [Fact]
    public void Even_match_moves_rating_by_16() => Assert.Equal(16, Progression.RatingDelta(1000, 1000, 1));

    [Fact]
    public void Rating_change_is_zero_sum_for_equal_players() =>
        Assert.Equal(0, Progression.RatingDelta(1000, 1000, 1) + Progression.RatingDelta(1000, 1000, 0));

    [Fact]
    public void Upset_pays_more() => Assert.True(Progression.RatingDelta(900, 1200, 1) > Progression.RatingDelta(1200, 900, 1));

    [Fact]
    public void Levels_follow_xp()
    {
        Assert.Equal(1, Progression.LevelFor(0));
        Assert.Equal(2, Progression.LevelFor(Progression.XpPerLevel));
        Assert.Equal(150, Progression.XpFor(true, 5));
    }
}

public class GeoTests
{
    [Fact]
    public void One_thousandth_of_a_degree_of_latitude_is_about_111_m() =>
        Assert.InRange(Geo.DistanceM(56.95, 24.1, 56.951, 24.1), 110, 112);

    [Fact]
    public void Null_island_and_out_of_range_are_invalid()
    {
        Assert.False(Geo.IsValid(0, 0));
        Assert.False(Geo.IsValid(91, 0));
        Assert.True(Geo.IsValid(56.95, 24.1));
    }

    [Fact]
    public void Coarsening_keeps_about_10_m() => Assert.Equal(56.9496, Geo.Coarsen(56.94964));
}

public class MarkerTests
{
    /// <summary>Draws a marker exactly as MarkerTexture.Create prints it, in camera row order (top-down).</summary>
    static byte[] Render(int id, int cell, int w, int h, int ox, int oy, bool rotate = false)
    {
        var img = new byte[w * h];
        Array.Fill(img, (byte)200);
        ushort code = MarkerDictionary.Codes[id];
        int size = (MarkerDictionary.Cells + 2) * cell;
        for (int y = 0; y < size; y++)
            for (int x = 0; x < size; x++)
            {
                int sx = rotate ? y : x, sy = rotate ? size - 1 - x : y;
                int col = sx / cell - 1, row = sy / cell - 1, n = MarkerDictionary.Cells;
                bool white = col < 0 || row < 0 || col >= n || row >= n ||
                             (col > 0 && row > 0 && col < n - 1 && row < n - 1 && MarkerDictionary.Get(code, row - 1, col - 1));
                img[(oy + y) * w + ox + x] = (byte)(white ? 230 : 25);
            }
        return img;
    }

    [Fact]
    public void Dictionary_codes_are_far_apart_in_every_rotation()
    {
        var c = MarkerDictionary.Codes;
        for (int i = 0; i < c.Length; i++)
        {
            ushort r = c[i];
            for (int turn = 1; turn < 4; turn++) { r = MarkerDictionary.Rotate(r); Assert.True(MarkerDictionary.Dist(c[i], r) >= MarkerDictionary.MinDistance, $"marker {i} turn {turn}"); }
            for (int j = i + 1; j < c.Length; j++) Assert.True(MarkerDictionary.Dist(c[i], c[j]) >= MarkerDictionary.MinDistance);
        }
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void Every_marker_is_detected_with_its_size(bool rotated)
    {
        const int cell = 12, w = 320, h = 240;
        var found = new List<MarkerDetection>();
        for (int id = 0; id < MarkerDictionary.Count; id++)
        {
            found.Clear();
            new MarkerDetector().Detect(Render(id, cell, w, h, 60, 40, rotated), w, h, w, found);
            var d = Assert.Single(found);
            Assert.Equal(id, d.Id);
            Assert.InRange(d.SidePx, MarkerDictionary.Cells * cell - 3, MarkerDictionary.Cells * cell + 3);
            float centre = 60 + (MarkerDictionary.Cells + 2) * cell / 2f;
            Assert.InRange(d.Center.X, centre - 2, centre + 2);
        }
    }

    [Fact]
    public void Blank_image_has_no_markers()
    {
        var img = new byte[320 * 240];
        Array.Fill(img, (byte)128);
        var found = new List<MarkerDetection>();
        new MarkerDetector().Detect(img, 320, 240, 320, found);
        Assert.Empty(found);
    }
}
