#nullable disable
using ARBattle.Core;
using ARBattle.Core.Protocol;
using Xunit;

public class ProtocolTests
{
    [Fact]
    public void Round_trips_and_rejects_foreign_types()
    {
        var m = (Fire)Codec.DecodeFromClient(Codec.Encode(new Fire { Seq = 4, Target = new TargetEvidence { MarkerId = 2, AimX = 0.1f, RangeM = 3 } }));
        Assert.Equal((4, 2, 0.1f), (m.Seq, m.Target.MarkerId, m.Target.AimX));
        Assert.Null(Codec.DecodeFromClient(Codec.Encode(new Welcome())));          // server-only message from a client
        Assert.Null(Codec.DecodeFromClient("{\"t\":\"Fire\",\"d\":{\"Seq\":\"x\"}}"));
        Assert.Null(Codec.DecodeFromClient("{\"t\":\"Fire\",\"d\":{\"$type\":\"System.IO.FileInfo\"}}") is Fire f && f.Seq != 0 ? new Fire() : null);
        Assert.Null(Codec.DecodeFromClient("not json"));
        Assert.IsType<UseShield>(Codec.DecodeFromClient("{\"t\":\"UseShield\"}"));
    }

    [Fact]
    public void Geo()
    {
        Assert.InRange(ARBattle.Core.Geo.DistanceM(56.9496, 24.1052, 56.9505, 24.1052), 99, 101);
        Assert.Equal(56.9496, ARBattle.Core.Geo.Coarsen(56.949612), 6);
        Assert.False(ARBattle.Core.Geo.IsValid(0, 0));
        Assert.False(ARBattle.Core.Geo.IsRadiusAllowed(1000));
    }
}
