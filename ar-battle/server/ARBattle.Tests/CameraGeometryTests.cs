using ARBattle.Core.Vision;

namespace ARBattle.Tests;

public class CameraGeometryTests
{
    // Portrait phone with a landscape sensor: the screen's up is the sensor's left, plus a crop to the
    // screen's aspect ratio, the shape ARCore's display matrix has.
    static readonly DisplayTransform Portrait = new(0, -0.75f, 0.875f, -1, 0, 1);

    public static TheoryData<float, float, float, float, float, float> Matrices => new()
    {
        { 1, 0, 0, 0, 1, 0 },
        { 0, -0.75f, 0.875f, -1, 0, 1 },
        { -1, 0, 1, 0, -1, 1 },
        { 0, 1, 0, 1, 0, 0 },
        { 0.8f, 0, 0.1f, 0, 1, 0 },
    };

    [Theory]
    [MemberData(nameof(Matrices))]
    public void Texture_to_viewport_inverts_the_shader_mapping(float a, float b, float c, float d, float e, float f)
    {
        var m = new DisplayTransform(a, b, c, d, e, f);
        foreach (var (u, v) in new[] { (0f, 0f), (1f, 0f), (0.3f, 0.8f), (0.5f, 0.5f), (1f, 1f) })
        {
            var back = m.TextureToViewport(m.ViewportToTexture(new Vec2(u, v)));
            Assert.Equal(u, back.X, 4);
            Assert.Equal(v, back.Y, 4);
        }
    }

    [Fact]
    public void Portrait_screen_centre_sees_the_sensor_centre()
    {
        var vp = Portrait.TextureToViewport(CameraGeometry.ImageToTexture(320, 240, 640, 480, false));
        Assert.Equal(0.5f, vp.X, 4);
        Assert.Equal(0.5f, vp.Y, 4);
    }

    [Fact]
    public void Portrait_sensor_top_row_is_the_screen_right_edge()
    {
        // tex.y = 1 - u, so the sensor's top row (tex.y = 0) is u = 1.
        var vp = Portrait.TextureToViewport(CameraGeometry.ImageToTexture(320, 0, 640, 480, false));
        Assert.Equal(1f, vp.X, 4);
    }

    [Fact]
    public void Flip_mirrors_rows_only()
    {
        var a = CameraGeometry.ImageToTexture(160, 120, 640, 480, false);
        var b = CameraGeometry.ImageToTexture(160, 120, 640, 480, true);
        Assert.Equal(a.X, b.X);
        Assert.Equal(1 - a.Y, b.Y, 5);
    }

    [Fact]
    public void Degenerate_matrix_passes_points_through()
    {
        var p = new DisplayTransform(0, 0, 0, 0, 0, 0).TextureToViewport(new Vec2(0.2f, 0.7f));
        Assert.Equal(0.2f, p.X);
        Assert.Equal(0.7f, p.Y);
    }

    [Fact]
    public void Marker_range_follows_its_apparent_size()
    {
        // 18 cm marker 72 px wide at 500 px focal length: 1.25 m.
        Assert.Equal(1.25f, CameraGeometry.DepthM(500, 0.18f, 72), 4);
        Assert.True(float.IsNaN(CameraGeometry.DepthM(500, 0.18f, 0)));
        // 60° off axis the ray is twice as long as the depth; nearly sideways it is capped.
        Assert.Equal(2.5f, CameraGeometry.RayDistanceM(1.25f, 0.5f), 4);
        Assert.Equal(1.25f / 0.2f, CameraGeometry.RayDistanceM(1.25f, 0.01f), 4);
    }
}
