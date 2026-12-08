using SPTarkov.Server.Core.Models.Spt.Mod;

namespace Hawks.C7Lsw;

public record ModMetadata : IModMetadata
{
    public string ModGuid { get; init; } = "team.aminus.c7-lsw";
    public string Name { get; init; } = "Hawks's Colt Canada C7 LSW";
    public string Author { get; init; } = "Hawks and viniHNS";
    public List<string>? Contributors { get; init; }
    public SemanticVersioning.Version Version { get; init; } = new("0.1.3");
    public SemanticVersioning.Range SptVersion { get; init; } = new("~4.1.6");
    public List<string>? Incompatibilities { get; init; }
    public Dictionary<string, SemanticVersioning.Range>? ModDependencies { get; init; }
    public string? Url { get; init; }
    public string License { get; init; } = "Source and third-party assets retain their respective rights";
    public bool HasPrepatcher { get; init; } = false;
}
