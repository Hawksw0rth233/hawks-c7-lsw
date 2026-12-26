using System.Text.Json.Nodes;
using SPTarkov.DI.Annotations;
using SPTarkov.Server.Core.Migration;

namespace Hawks.C7Lsw;

[Injectable(InjectionType.Transient, int.MaxValue)]
public sealed class C7NativeAssemblyMigration : AbstractProfileMigration
{
    private static readonly string Upper = C7Mod.PartId("upper").ToString();
    private static readonly string Front = C7Mod.PartId("front").ToString();
    private static readonly string Post = C7Mod.PartId("front_post").ToString();
    private static readonly string Clamp = C7Mod.PartId("clamp").ToString();
    private static readonly string Barrel = C7Mod.PartId("barrel").ToString();
    private static readonly string Handguard = C7Mod.PartId("handguard").ToString();
    private const string M4Front = "5ae30e795acfc408fb139a0b";

    public override string MigrationName => "hawks.c7.native-clamp-anchor";

    public override bool CanMigrate(JsonObject profile, IEnumerable<IProfileMigration> previouslyRanMigrations) =>
        profile["spt"]?["migrations"]?[MigrationName] is null
        && ItemCollections(profile).Any(items => items.OfType<JsonObject>().Any(item =>
            Read(item, "_tpl") == Upper || Read(item, "_tpl") == Front || Read(item, "_tpl") == Post || Read(item, "_tpl") == Clamp));

    public override JsonObject Migrate(JsonObject profile)
    {
        foreach (var collection in ItemCollections(profile).ToArray())
        {
            var items = collection.OfType<JsonObject>().ToArray();
            foreach (var item in items.Where(item => Read(item, "_tpl") == Upper))
                item["_tpl"] = C7Mod.M4Upper;

            var fronts = items.Where(item => Read(item, "_tpl") == Front)
                .Select(item => Read(item, "_id")).ToHashSet();
            foreach (var post in items.Where(item => Read(item, "_tpl") == Post))
            {
                if (Read(post, "slotId") == "mod_sight_front" && fronts.Contains(Read(post, "parentId")))
                    collection.Remove(post);
                else
                    post["_tpl"] = Front;
            }

            foreach (var clamp in items.Where(item => Read(item, "_tpl") == Clamp))
            {
                var oldParent = items.FirstOrDefault(item => Read(item, "_id") == Read(clamp, "parentId"));
                if (oldParent is not null && Read(oldParent, "_tpl") == M4Front && Read(clamp, "slotId") == "mod_mount")
                {
                    clamp["slotId"] = "mod_align_front";
                    continue;
                }
                var barrel = oldParent is not null && Read(oldParent, "_tpl") == Handguard
                    ? items.FirstOrDefault(item => Read(item, "_tpl") == Barrel
                        && Read(item, "parentId") == Read(oldParent, "parentId"))
                    : oldParent;
                if (barrel is null || Read(barrel, "_tpl") != Barrel)
                    continue;
                var barrelId = Read(barrel, "_id");
                var front = items.FirstOrDefault(item => Read(item, "parentId") == barrelId
                    && Read(item, "slotId") == "mod_gas_block" && Read(item, "_tpl") is var id
                    && (id == Front || id == M4Front));
                if (front is not null)
                {
                    clamp["parentId"] = Read(front, "_id");
                    clamp["slotId"] = Read(front, "_tpl") == M4Front ? "mod_align_front" : "mod_mount";
                }
            }
        }
        return profile;
    }

    private static string? Read(JsonObject item, string key) => item[key]?.GetValue<string>();

    private static IEnumerable<JsonArray> ItemCollections(JsonNode node)
    {
        if (node is JsonArray array)
        {
            if (array.OfType<JsonObject>().Any(item => item.ContainsKey("_id") && item.ContainsKey("_tpl")))
                yield return array;
            foreach (var child in array.OfType<JsonNode>())
                foreach (var items in ItemCollections(child))
                    yield return items;
        }
        else if (node is JsonObject obj)
        {
            foreach (var (_, child) in obj)
            {
                if (child is null)
                    continue;
                foreach (var items in ItemCollections(child))
                    yield return items;
            }
        }
    }
}
