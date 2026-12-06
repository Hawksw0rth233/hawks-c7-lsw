using SPTarkov.DI.Annotations;
using SPTarkov.Server.Core.DI;
using SPTarkov.Server.Core.Models.Common;
using SPTarkov.Server.Core.Models.Eft.Common.Tables;
using SPTarkov.Server.Core.Models.Eft.Profile;
using SPTarkov.Server.Core.Models.Spt.Tables;

namespace Hawks.C7Lsw;

[Injectable(InjectionType.Transient, int.MaxValue, TypePriority = 400000)]
public sealed class C7AssemblyUpgrade(TemplateTable templates) : SaveLoadRouter
{
    private static readonly MongoId Receiver = C7Mod.PartId("lower");
    private static readonly MongoId Tube = C7Mod.PartId("tube");
    private static readonly MongoId RetiredStock = C7Mod.PartId("stock");
    private static readonly MongoId Barrel = C7Mod.PartId("barrel");
    private static readonly MongoId Handguard = C7Mod.PartId("handguard");
    private static readonly (MongoId Template, string BarrelSlot, string LegacyHandguardSlot)[] FrontParts =
        C7Mod.FactoryFrontParts.Select(part =>
            (C7Mod.PartId(part.Part), part.BarrelSlot, part.LegacyHandguardSlot)).ToArray();

    protected override List<HandledRoute> GetHandledRoutes() => [new("hawks-c7-factory-front-parts", false)];

    protected override SptProfile HandleLoadInternal(SptProfile profile)
    {
        var stock = C7Mod.FactoryStock(templates);
        Upgrade(profile.CharacterData?.PmcData?.Inventory?.Items, stock);
        Upgrade(profile.CharacterData?.ScavData?.Inventory?.Items, stock);
        foreach (var build in profile.UserBuildData?.WeaponBuilds ?? [])
            Upgrade(build.Items, stock);
        foreach (var build in profile.UserBuildData?.EquipmentBuilds ?? [])
            Upgrade(build.Items, stock);
        return profile;
    }

    private static void Upgrade(List<Item>? items, MongoId stock)
    {
        if (items is null)
            return;
        var receivers = items.Where(item => item.Template == Receiver)
            .Select(item => item.Id.ToString()).ToHashSet();
        var oldStocks = items.Where(item => item.Template == RetiredStock).ToArray();
        var factoryStocks = oldStocks.Where(item => item.SlotId == "mod_stock")
            .Select(item => item.ParentId).ToHashSet();
        foreach (var tube in items.Where(item => item.Template == C7Mod.A2Tube && item.SlotId == "mod_stock"))
        {
            if (tube.ParentId != null && receivers.Contains(tube.ParentId) && factoryStocks.Contains(tube.Id.ToString()))
                tube.Template = Tube;
        }
        foreach (var oldStock in oldStocks)
            oldStock.Template = stock;

        foreach (var barrel in items.Where(item => item.Template == Barrel && item.SlotId == "mod_barrel"))
        {
            var handguard = items.Find(item => item.Template == Handguard &&
                item.SlotId == "mod_handguard" && item.ParentId == barrel.ParentId);
            if (handguard is null)
                continue;
            string previousParent = handguard.Id.ToString();
            string newParent = barrel.Id.ToString();
            foreach (var part in FrontParts)
            {
                var item = items.Find(item => item.ParentId == previousParent &&
                    item.SlotId == part.LegacyHandguardSlot && item.Template == part.Template);
                if (item is null || items.Any(child => child.ParentId == newParent && child.SlotId == part.BarrelSlot))
                    continue;
                item.ParentId = newParent;
                item.SlotId = part.BarrelSlot;
            }
        }
    }
}
