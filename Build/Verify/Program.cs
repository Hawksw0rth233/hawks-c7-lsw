using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.Loader;
using SPTarkov.Common.Models.Logging;
using SPTarkov.Server.Core.DI;
using SPTarkov.Server.Core.Helpers.Items;
using SPTarkov.Server.Core.Models.Common;
using SPTarkov.Server.Core.Models.Eft.Common.Tables;
using SPTarkov.Server.Core.Models.Spt.Mod;
using SPTarkov.Server.Core.Models.Spt.Tables;
using SPTarkov.Server.Core.Services.Items;
using SPTarkov.Server.Core.Services.Modding;
using SPTarkov.Server.Core.Services.Modding.Custom;
using SPTarkov.Server.Core.Utils;
using SPTarkov.Server.Core.Utils.Cloners;
using SPTarkov.Server.Core.Utils.Json;
using Path = System.IO.Path;

const string runtime = "E:/SPT 4.1.6/SPT_Runtime";
const string donor = "5447a9cd4bdc2dbd208b4567";
const string peacekeeper = "5935c25fb3acc3127c3d8cd9";
const string type7 = "68a63bc422b1e0bd360afe61";
const string fallbackStock = "5d44069ca4b9361ebd26fc37";
const string a2Tube = "5a33ca0fc4a282000d72292f";
var staging = Path.GetFullPath(args[0]);
AssemblyLoadContext.Default.Resolving += (context, name) =>
{
    var dll = Path.Combine(runtime, name.Name + ".dll");
    return File.Exists(dll) ? context.LoadFromAssemblyPath(dll) : null;
};
var json = new JsonUtil([new SptJsonConverterRegistrator()]);
T Read<T>(string name) => json.DeserializeFromFile<T>(Path.Combine(runtime, "SPT_Data/database", name))!;
static void Require(bool condition, string issue)
{
    if (!condition) throw new InvalidOperationException(issue);
}
static void WriteProperty(object target, string key, object value) =>
    target.GetType().GetProperty(key)!.SetValue(target, value);
ISptLogger<T> Log<T>() => DispatchProxy.Create<ISptLogger<T>, QuietLog>();
var templates = (TemplateTable)RuntimeHelpers.GetUninitializedObject(typeof(TemplateTable));
WriteProperty(templates, "Items", Read<Dictionary<MongoId, TemplateItem>>("templates/items.json"));
WriteProperty(templates, "Handbook", Read<HandbookBase>("templates/handbook.json"));
WriteProperty(templates, "Prices", Read<Dictionary<MongoId, double>>("templates/prices.json"));
var baseClass = new ItemBaseClassService(Log<ItemBaseClassService>(), templates, null!);
var cloner = new SPTarkov.Server.Core.Utils.Cloners.FastCloner();
var items = new ItemHelper(Log<ItemHelper>(), templates, null!, null!, baseClass, null!, null!, null!, cloner);
var cache = new ModItemCacheService(Log<ModItemCacheService>(), []);
var bots = (BotTable)RuntimeHelpers.GetUninitializedObject(typeof(BotTable));
var types = typeof(BotTable).GetProperty("Types")!;
var botMap = (System.Collections.IDictionary)Activator.CreateInstance(types.PropertyType)!;
var read = typeof(JsonUtil).GetMethods().Single(method => method.Name == "DeserializeFromFile" &&
    method.GetParameters().Length == 1 && method.IsGenericMethodDefinition);
foreach (var name in new[] { "bear", "usec", "assault" })
{
    var botFile = Path.Combine(runtime, "SPT_Data/database/bots/types", name + ".json");
    botMap.Add(name, read.MakeGenericMethod(types.PropertyType.GenericTypeArguments[1]).Invoke(json, [botFile]));
}
WriteProperty(bots, "Types", botMap);
var locales = new LocaleTable { Global = [], Menu = [], Languages = [] };
var service = new CustomItemService(Log<CustomItemService>(), templates, locales, bots, items, null!, baseClass, cache, cloner);
bool withBackport = !args.Contains("--without-content-backport");
if (withBackport)
{
    var stockCatalog = Path.Combine(runtime, "user/mods/WTT-ContentBackport/db/CustomItems/Stock_config.json");
    using var catalog = System.Text.Json.JsonDocument.Parse(File.ReadAllText(stockCatalog));
    var stockData = catalog.RootElement.GetProperty(type7);
    var stockPrefab = stockData.GetProperty("overrideProperties").GetProperty("Prefab").GetProperty("path").GetString()!;
    var donorStock = templates.Items[fallbackStock];
    var donorHandbook = templates.Handbook.Items.Single(entry => entry.Id == fallbackStock);
    var result = service.CreateItemFromClone(new NewItemFromCloneDetails
    {
        ItemTplToClone = fallbackStock, NewId = type7, NewItemName = "wtt_type_7",
        ParentId = donorStock.Parent, HandbookParentId = donorHandbook.ParentId!,
        HandbookPriceRoubles = stockData.GetProperty("handbookPriceRoubles").GetDouble(),
        FleaPriceRoubles = stockData.GetProperty("fleaPriceRoubles").GetDouble(),
        Locales = new(),
    });
    Require(result.Success, "Type 7 stock fixture failed to register");
    var props = templates.Items[type7].Properties!;
    props.Prefab = props.Prefab! with { Path = stockPrefab };
}
var globals = Read<GlobalTable>("globals.json");
var masteryBefore = globals.Configuration.Mastering.ToDictionary(group => group.Name,
    group => (Templates: group.Templates.ToArray(), group.Level2, group.Level3));
var traders = new TradersTable();
var traderType = typeof(TradersTable).BaseType!.GenericTypeArguments[1];
var trader = RuntimeHelpers.GetUninitializedObject(traderType);
var assort = Read<TraderAssort>($"traders/{peacekeeper}/assort.json");
WriteProperty(trader, "Assort", assort);
typeof(TradersTable).GetMethod("Add")!.Invoke(traders, [new MongoId(peacekeeper), trader]);
var donorProps = templates.Items[donor].Properties!;
if (args.Contains("--without-optional-charge"))
    donorProps.Slots = donorProps.Slots!.Where(slot => slot.Name != "mod_charge_001").ToList();
var originalFrontPrefab = templates.Items["5ae30e795acfc408fb139a0b"].Properties!.Prefab!.Path;
var originalItems = templates.Items.Keys.ToHashSet();
var module = AssemblyLoadContext.Default.LoadFromAssemblyPath(Path.Combine(staging, "Hawks.C7Lsw.dll"));
var modType = module.GetType("Hawks.C7Lsw.C7Mod")!;
var log = DispatchProxy.Create(typeof(ISptLogger<>).MakeGenericType(modType), typeof(QuietLog));
var mod = (IOnLoad)Activator.CreateInstance(modType, service, templates, globals, traders, bots, log)!;
await mod.OnLoadAsync(default);

var created = templates.Items.Keys.Except(originalItems).ToHashSet();
Require(created.Count == 10, "Incorrect number of C7 templates");
var preset = globals.ItemPresets.Values.Single(p => p.Encyclopedia is { } encyclopedia && created.Contains(encyclopedia));
Require(preset.Items!.Count == 16, "Incomplete C7 preset");
var root = preset.Items.Single(item => item.ParentId is null);
var receiver = templates.Items[root.Template].Properties!;
var native = templates.Items[donor].Properties!;
const string rpk16 = "5beed0f50db834001c062b12";
Require(templates.Items[root.Template].Parent == templates.Items[rpk16].Parent &&
    receiver.WeapClass == "machinegun" &&
    templates.Handbook.Items.Single(entry => entry.Id == root.Template).ParentId ==
    templates.Handbook.Items.Single(entry => entry.Id == rpk16).ParentId, "Incorrect light machine gun classification");
var groups = globals.Configuration.Mastering;
Require(groups.Single(group => group.Templates.Contains(root.Template)).Name == "M4",
    "C7 must share the M4 mastery track");
foreach (var group in groups)
{
    var previousGroup = masteryBefore[group.Name];
    var expected = group.Name == "M4" ? previousGroup.Templates.Append(root.Template) : previousGroup.Templates;
    Require(group.Templates.SequenceEqual(expected) && group.Level2 == previousGroup.Level2 &&
        group.Level3 == previousGroup.Level3, "Unexpected mastery change in " + group.Name);
}
Console.WriteLine("Verified machine gun parent, weapon class, handbook category and shared M4 mastery.");
Require(receiver.Slots!.Any(s => s.Name == "mod_charge_001") == donorProps.Slots!.Any(s => s.Name == "mod_charge_001"),
    "C7 optional charging-handle slot diverges from the loaded M4");
Require(receiver.BFirerate == 667 && receiver.SingleFireRate == native.SingleFireRate, "Incorrect fire cadence");
Require(receiver.WeapFireType!.SequenceEqual(native.WeapFireType!), "Native fire modes changed");
Require(receiver.DefMagType == "6761765f1f08ed5e8800b7a6", "Factory C-Mag is not native");
Require(Math.Abs(receiver.CoolFactorGun!.Value / native.CoolFactorGun!.Value - 1.10) < 1e-6,
    "C7 receiver cooling has the wrong multiplier");
Require(receiver.RecoilForceUp == Math.Round(native.RecoilForceUp!.Value * .95) &&
    receiver.RecoilForceBack == Math.Round(native.RecoilForceBack!.Value * .95),
    "C7 receiver recoil has the wrong reduction");
static void ValidateAssembly(IEnumerable<Item> assembly, TemplateTable templates)
{
    var byId = assembly.ToDictionary(item => item.Id);
    foreach (var entry in byId.Values.Where(item => item.SlotId is not (null or "hideout")))
    {
        var owner = byId[new MongoId(entry.ParentId!)];
        var slot = templates.Items[owner.Template].Properties!.Slots!.Single(s => s.Name == entry.SlotId);
        Require(slot.Properties!.Filters!.Any(f => f.Filter!.Contains(entry.Template)), "Slot rejects factory item: " + slot.Name);
    }
    foreach (var entry in byId.Values)
    foreach (var slot in templates.Items[entry.Template].Properties!.Slots ?? [])
        if (slot.Required == true)
            Require(byId.Values.Any(child => child.ParentId == entry.Id.ToString() && child.SlotId == slot.Name),
                "Missing required slot: " + slot.Name);
}
ValidateAssembly(preset.Items, templates);
var upper = preset.Items.Single(i => i.ParentId == root.Id.ToString() && i.SlotId == "mod_reciever");
Require(upper.Template == "55d355e64bdc2d962f8b4569", "The factory build does not use the native M4 upper");
var barrel = preset.Items.Single(i => i.ParentId == upper.Id.ToString() && i.SlotId == "mod_barrel");
var barrelStats = templates.Items[barrel.Template].Properties!;
Require(barrelStats.CoolFactor == 1.40 && barrelStats.HeatFactor == .81,
    "C7 heavy barrel thermal stats have the wrong values");
var handguard = preset.Items.Single(i => i.ParentId == upper.Id.ToString() && i.SlotId == "mod_handguard");
var frontParts = new[] { "mod_gas_block", "mod_bipod" };
var barrelChildren = preset.Items.Where(i => i.ParentId == barrel.Id.ToString()).ToArray();
Require(frontParts.All(slot => barrelChildren.Any(i => i.SlotId == slot)), "Gas block and bipod must belong to the barrel");
var front = barrelChildren.Single(i => i.SlotId == "mod_gas_block");
var retiredPost = (MongoId)modType.GetMethod("PartId", BindingFlags.NonPublic | BindingFlags.Static)!
    .Invoke(null, ["front_post"])!;
Require(!templates.Items.ContainsKey(retiredPost) &&
    !templates.Items[front.Template].Properties!.Slots!.Any(slot => slot.Name == "mod_sight_front"),
    "The integrated sight still has a removable post");
Require(barrelStats.Slots!.Single(slot => slot.Name == "mod_gas_block").Required == true,
    "The C7 barrel must require a gas block");
var clamp = preset.Items.Single(i => i.ParentId == front.Id.ToString() && i.SlotId == "mod_mount");
var nativeFront = templates.Items["5ae30e795acfc408fb139a0b"].Properties!;
Require(nativeFront.Prefab!.Path == originalFrontPrefab &&
    nativeFront.Slots!.Single(s => s.Name == "mod_align_front").Properties!.Filters!
        .Any(f => f.Filter!.Contains(clamp.Template)), "Native M4 triangle gas block cannot take the rail clamp");
var clampSlots = templates.Items[clamp.Template].Properties!.Slots!;
Require(clampSlots.Select(s => s.Name).SequenceEqual(["mod_tactical", "mod_tactical_001"]) &&
    clampSlots.All(s => s.Properties!.Filters!.Any(f => f.Filter!.Count > 0)), "Missing tactical slots");
Require(!templates.Items[handguard.Template].Properties!.Slots!.Any(s =>
    s.Name is "mod_gas_block" or "mod_bipod" or "mod_mount_c7_clamp"), "Handguard exposes a barrel slot");
var handguardCandidates = templates.Items[upper.Template].Properties!.Slots!
    .Single(s => s.Name == "mod_handguard").Properties!.Filters!.SelectMany(f => f.Filter!)
    .Where(id => id != handguard.Template && templates.Items.ContainsKey(id)).ToArray();
Require(handguardCandidates.Length > 1, "No alternate handguards loaded");
var arReceivers = native.Slots!.Single(slot => slot.Name == "mod_reciever").Properties!.Filters!
    .SelectMany(filter => filter.Filter!).Where(id => !created.Contains(id) && templates.Items.ContainsKey(id)).ToArray();
var c7GasBlocks = templates.Items[barrel.Template].Properties!.Slots!.Single(slot => slot.Name == "mod_gas_block")
    .Properties!.Filters!.SelectMany(filter => filter.Filter!).ToHashSet();
foreach (var arReceiver in arReceivers)
{
    var arSlots = templates.Items[arReceiver].Properties!.Slots!;
    Require(arSlots.Single(slot => slot.Name == "mod_handguard").Properties!.Filters!
        .Any(filter => filter.Filter!.Contains(handguard.Template)), "C7 handguard is missing on a native AR upper");
    Require(arSlots.Single(slot => slot.Name == "mod_barrel").Properties!.Filters!
        .Any(filter => filter.Filter!.Contains(barrel.Template)), "C7 barrel is missing on a native AR upper");
    foreach (var arBarrel in arSlots.Single(slot => slot.Name == "mod_barrel").Properties!.Filters!
        .SelectMany(filter => filter.Filter!).Where(templates.Items.ContainsKey))
    {
        var gasSlot = templates.Items[arBarrel].Properties!.Slots?.FirstOrDefault(slot => slot.Name == "mod_gas_block");
        Require(gasSlot?.Properties?.Filters?.All(filter => filter.Filter!.All(c7GasBlocks.Contains)) != false,
            "C7 barrel is missing a native AR-15 gas block");
    }
}
foreach (var part in barrelChildren.Where(i => frontParts.Contains(i.SlotId)))
{
    var conflicts = templates.Items[part.Template].Properties!.ConflictingItems!;
    Require(!conflicts.Contains(handguard.Template) && handguardCandidates.All(conflicts.Contains),
        "Alternative handguard pairing rule is incomplete");
}
var tube = preset.Items.Single(i => i.ParentId == root.Id.ToString() && i.SlotId == "mod_stock");
var tubeHosts = templates.Items.Values.Where(item => item.Properties?.Slots?.Any(slot =>
    slot.Name == "mod_stock" && slot.Properties?.Filters?.Any(filter =>
        filter.Filter?.Contains(tube.Template) == true) == true) == true).Select(item => item.Id);
Require(tubeHosts.SequenceEqual([root.Template]), "The C7 tube must be exclusive to the C7 lower");
Require(receiver.Slots!.Single(s => s.Name == "mod_stock").Properties!.Filters!
    .Any(f => f.Filter!.Contains(a2Tube)), "The C7 lower lost compatibility with the native A2 tube");
Require(receiver.Prefab!.Path == "hawks_c7_lsw_lower_buffer_seat.bundle",
    "Factory build uses the old buffer socket");
Require(templates.Items[tube.Template].Properties!.Prefab!.Path == "hawks_c7_lsw_tube_collar_inset.bundle",
    "Factory build uses the old buffer seating");
Require(templates.Items[tube.Template].Properties!.Recoil == -15 &&
    templates.Items[a2Tube].Properties!.Recoil == -1, "Incorrect hydraulic tube recoil modifier");
var stock = preset.Items.Single(i => i.ParentId == tube.Id.ToString() && i.SlotId == "mod_stock");
Require(stock.Template == (withBackport ? type7 : fallbackStock), "Incorrect default stock");
var externalParts = preset.Items.Where(item => !created.Contains(item.Template) &&
    (!originalItems.Contains(item.Template) || item.Template == type7)).Select(item => item.Template).ToArray();
Require(externalParts.SequenceEqual(withBackport ? [(MongoId)type7] : []), "Unexpected external items in factory build");
var retiredStock = (MongoId)modType.GetMethod("PartId", BindingFlags.NonPublic | BindingFlags.Static)!
    .Invoke(null, ["stock"])!;
Require(!templates.Items.ContainsKey(retiredStock) && !assort.Items.Any(item => item.Template == retiredStock),
    "Old C7 stock is still registered or sold");
var retiredUpper = (MongoId)modType.GetMethod("PartId", BindingFlags.NonPublic | BindingFlags.Static)!
    .Invoke(null, ["upper"])!;
Require(!templates.Items.ContainsKey(retiredUpper) && !assort.Items.Any(item => item.Template == retiredUpper),
    "Old C7 upper is still registered or sold");
var legacyProfile = new System.Text.Json.Nodes.JsonObject
{
    ["items"] = new System.Text.Json.Nodes.JsonArray(preset.Items.Select(i =>
        new System.Text.Json.Nodes.JsonObject
        {
            ["_id"] = i.Id.ToString(),
            ["_tpl"] = (i.Id == upper.Id ? retiredUpper : i.Template).ToString(),
            ["parentId"] = i.Id == clamp.Id ? barrel.Id.ToString() : i.ParentId,
            ["slotId"] = i.SlotId,
        }).ToArray()),
};
var legacyItems = legacyProfile["items"]!.AsArray();
legacyItems.Add(new System.Text.Json.Nodes.JsonObject { ["_id"] = new MongoId().ToString(),
    ["_tpl"] = retiredPost.ToString(), ["parentId"] = front.Id.ToString(), ["slotId"] = "mod_sight_front" });
var loosePost = new MongoId().ToString();
legacyItems.Add(new System.Text.Json.Nodes.JsonObject { ["_id"] = loosePost,
    ["_tpl"] = retiredPost.ToString(), ["slotId"] = "hideout" });
var migration = (SPTarkov.Server.Core.Migration.AbstractProfileMigration)Activator.CreateInstance(
    module.GetType("Hawks.C7Lsw.C7NativeAssemblyMigration", true)!)!;
Require(migration.CanMigrate(legacyProfile, []), "The one-time profile migration was not eligible");
migration.Migrate(legacyProfile);
migration.Migrate(legacyProfile);
var migrated = legacyProfile["items"]!.AsArray();
Require(migrated.Count == 17 &&
    migrated.Single(i => i!["_id"]!.GetValue<string>() == upper.Id.ToString())!["_tpl"]!.GetValue<string>() == upper.Template.ToString() &&
    migrated.Single(i => i!["_id"]!.GetValue<string>() == clamp.Id.ToString())!["parentId"]!.GetValue<string>() == front.Id.ToString() &&
    migrated.All(i => i!["_tpl"]!.GetValue<string>() != retiredPost.ToString()) &&
    migrated.Single(i => i!["_id"]!.GetValue<string>() == loosePost)!["_tpl"]!.GetValue<string>() == front.Template.ToString(),
    "The profile migration lost the upper, clamp, or sight post");
var legacyM4 = new System.Text.Json.Nodes.JsonObject { ["items"] = new System.Text.Json.Nodes.JsonArray(
    new System.Text.Json.Nodes.JsonObject { ["_id"] = "front", ["_tpl"] = "5ae30e795acfc408fb139a0b" },
    new System.Text.Json.Nodes.JsonObject { ["_id"] = "clamp", ["_tpl"] = clamp.Template.ToString(), ["parentId"] = "front", ["slotId"] = "mod_mount" }) };
migration.Migrate(legacyM4);
migration.Migrate(legacyM4);
Require((string?)legacyM4["items"]![1]!["slotId"] == "mod_align_front", "Existing M4 clamp lost its native anchor");
var upgrade = module.GetType("Hawks.C7Lsw.C7AssemblyUpgrade", true)!
    .GetMethod("Upgrade", BindingFlags.NonPublic | BindingFlags.Static)!;
var previous = preset.Items.Select(i => new Item
{
    Id = i.Id,
    Template = i.Id == tube.Id ? a2Tube : i.Id == stock.Id ? retiredStock : i.Template,
    ParentId = i.ParentId,
    SlotId = i.SlotId,
}).ToList();
var nativeM4 = new Item { Id = new MongoId(), Template = donor };
var nativeTube = new Item
{
    Id = new MongoId(), Template = a2Tube,
    ParentId = nativeM4.Id.ToString(), SlotId = "mod_stock"
};
var detachedStock = new Item { Id = new MongoId(), Template = retiredStock, SlotId = "hideout" };
previous.AddRange([nativeM4, nativeTube, detachedStock]);
upgrade.Invoke(null, [previous, stock.Template]);
upgrade.Invoke(null, [previous, stock.Template]);
Require(previous.Single(i => i.Id == tube.Id).Template == tube.Template &&
    previous.Single(i => i.Id == stock.Id).Template == stock.Template &&
    previous.Single(i => i.Id == stock.Id).ParentId == tube.Id.ToString() &&
    detachedStock.Template == stock.Template &&
    nativeTube.Template == a2Tube,
    "Legacy migration changed unrelated tubes or lost the C7 stock");
var factory = assort.Items.Single(entry => entry.Template == root.Template && entry.SlotId == "hideout");
var factoryAssembly = new List<Item> { factory };
foreach (var candidate in assort.Items)
    if (factoryAssembly.Any(item => item.Id.ToString() == candidate.ParentId))
        factoryAssembly.Add(candidate);
Require(factoryAssembly.Count == 16, "Incomplete factory offer");
ValidateAssembly(factoryAssembly, templates);
Require(assort.Items.Count(entry => entry.SlotId == "hideout" && created.Contains(entry.Template)) == 10,
    "Missing individual Peacekeeper offers");
foreach (var id in created)
    Require(File.Exists(Path.Combine(staging, "bundles", templates.Items[id].Properties!.Prefab!.Path!)), "Missing C7 bundle");
int poolCount = 0;
foreach (var bot in bots.Types.Values)
foreach (var pool in bot!.BotInventory!.Equipment!.Values)
{
    Require(pool.ContainsKey(root.Template) == pool.ContainsKey(donor), "C7 added outside M4 pools");
    if (!pool.ContainsKey(root.Template)) continue;
    poolCount++;
    Require(bot.BotInventory.Mods![root.Template]["mod_reciever"].Count == 1, "Missing C7 bot mod tree");
}
Require(poolCount > 0, "No bot received C7");
Console.WriteLine($"Validated {created.Count} templates, {factoryAssembly.Count - 1} mounted parts, 10 offers and {poolCount} M4 bot pools. Factory stock: {stock.Template}");
Console.WriteLine("SPT passport " + root.Template);

public class QuietLog : DispatchProxy
{
    protected override object? Invoke(MethodInfo? targetMethod, object?[]? args) =>
        targetMethod?.ReturnType == typeof(bool) ? false : null;
}
