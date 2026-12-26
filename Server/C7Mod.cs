using System.Security.Cryptography;
using System.Text;
using SPTarkov.Common.Models.Logging;
using SPTarkov.DI.Annotations;
using SPTarkov.Server.Core.DI;
using SPTarkov.Server.Core.Models.Common;
using SPTarkov.Server.Core.Models.Eft.Common.Tables;
using SPTarkov.Server.Core.Models.Enums;
using SPTarkov.Server.Core.Models.Spt.Mod;
using SPTarkov.Server.Core.Models.Spt.Tables;
using SPTarkov.Server.Core.Services.Modding.Custom;

namespace Hawks.C7Lsw;

[Injectable(TypePriority = OnLoadOrder.TraderRegistration - 1)]
public sealed class C7Mod(CustomItemService customItems, TemplateTable templates, GlobalTable globals,
    TradersTable traders, BotTable bots, ISptLogger<C7Mod> logger) : IOnLoad
{
    private const string M4 = "5447a9cd4bdc2dbd208b4567";
    private const string Rpk16 = "5beed0f50db834001c062b12";
    internal const string M4Upper = "55d355e64bdc2d962f8b4569";
    private const string ArBarrel = "5d440b9fa4b93601354d480c";
    private const string M4GasBlock = "5ae30e795acfc408fb139a0b";
    private const string Mk10ShortRail = "5b30bc165acfc40016387293";
    internal const string A2Tube = "5a33ca0fc4a282000d72292f";
    internal const string Type7Stock = "68a63bc422b1e0bd360afe61";
    internal const string NativeFixedStock = "5d44069ca4b9361ebd26fc37";
    private const string Magazine = "6761765f1f08ed5e8800b7a6";
    private const string Muzzle = "544a38634bdc2d58388b4568";
    private const string Grip = "55d4b9964bdc2d1d4e8b456e";
    private const string Charge = "55d44fd14bdc2d962f8b456e";
    private const string Mount = "676175bb48fa5c377e06fc36";
    private const string Peacekeeper = "5935c25fb3acc3127c3d8cd9";
    private const string Dollars = "5696686a4bdc2da3298b456a";

    private sealed record Part(string Key, MongoId Donor, string Name, string ShortName, string Description,
        string ChineseName, string ChineseDescription, string JapaneseName, string JapaneseDescription)
    {
        public MongoId Id => IdFor("template/" + Key);
    }

    private static readonly Part[] Parts =
    [
        new("lower", M4, "Colt C7 LSW light machine gun", "C7 LSW",
            "The Colt C7 LSW is an AR-pattern light machine gun distinguished by its use of hydraulic recoil damping.",
            "Colt Canada C7 LSW 轻机枪", "柯尔特 C7 LSW 是一款由 AR 系列衍生而来的轻机枪，其独特之处在于采用液压缓冲来缓和后坐冲击。",
            "Colt C7 LSW 軽機関銃", "コルトC7 LSWはAR系の軽機関銃で、油圧で反動を和らげる点に特徴がある。"),
        new("barrel", ArBarrel, "C7 LSW 5.56x45 20-inch heavy barrel", "C7 20″", "The heavy 20-inch barrel assembly for the C7 LSW.",
            "C7 LSW 5.56×45 20 英寸重型枪管", "C7 LSW 的 20 英寸重型枪管总成。", "C7 LSW 5.56×45 20インチ ヘビーバレル", "C7 LSW用の20インチ・ヘビーバレルアセンブリ。"),
        new("handguard", "5b2cfa535acfc432ff4db7a0", "C7 LSW square handguard", "C7 guard",
            "The C7 LSW square handguard with attachment points for its carry handle and vertical foregrip.",
            "C7 LSW 方形护木", "C7 LSW 的方形护木，设有提把和垂直前握把安装点。",
            "C7 LSW 角形ハンドガード", "キャリングハンドルとバーティカルフォアグリップを装着できるC7 LSWの角形ハンドガード。"),
        new("tube", A2Tube, "C7 LSW hydraulic buffer tube", "C7 hydraulic",
            "The factory buffer tube assembly for the C7 LSW hydraulic buffer.",
            "C7 LSW 液压缓冲管", "C7 LSW 原厂液压缓冲管总成。",
            "C7 LSW 油圧バッファーチューブ", "C7 LSWの純正油圧バッファー用チューブアセンブリ。"),
        new("front", M4GasBlock, "C7 LSW front sight gas block", "C7 block",
            "The C7 LSW gas block, with an integral sight tower and a sling swivel.",
            "C7 LSW 导气座", "C7 LSW 导气座，带一体式准星护翼和可转动的背带环。",
            "C7 LSW ガスブロック", "一体式のフロントサイトガードとスリングスイベルを備えたC7 LSWのガスブロック。"),
        new("rear", "5dfa3d7ac41b2312ea33362a", "KAC 300 m folding rear sight", "KAC 300 m", "A Knight's Armament 300-metre folding rear sight.",
            "KAC 300 米折叠照门", "Knight's Armament 的 300 米折叠照门。",
            "KAC 300 m 折りたたみ式リアサイト", "Knight's Armament製の300 m折りたたみ式リアサイト。"),
        new("bipod", "66012d9a3dff5074ed002e33", "C7 LSW early bipod", "C7 bipod", "The early barrel-mounted folding bipod for the C7 LSW factory configuration.",
            "C7 LSW 早期型两脚架", "装在 C7 LSW 原厂枪管上的早期型折叠两脚架。",
            "C7 LSW 初期型バイポッド", "C7 LSWの純正バレルに取り付ける初期型折りたたみ式バイポッド。"),
        new("clamp", Mount, "C7 LSW barrel rail clamp", "C7 clamp", "A Colt Canada clamp-on Picatinny rail for the front of the C7 LSW.",
            "C7 LSW 枪管导轨箍", "加拿大柯尔特为 C7 LSW 前端设计的夹装式皮卡汀尼导轨。",
            "C7 LSW バレルレールクランプ", "C7 LSWの前部に取り付けるColt Canada製クランプ式ピカティニーレール。"),
        new("handle", Mount, "C7 LSW carrying handle", "C7 handle", "The side-mounted carrying handle for the C7 LSW square handguard.",
            "C7 LSW 提把", "安装在 C7 LSW 方形护木侧面的提把。",
            "C7 LSW キャリングハンドル", "C7 LSWの角形ハンドガード側面に装着するキャリングハンドル。"),
        new("foregrip", "5c1bc7432e221602b412949d", "C7 LSW vertical foregrip", "C7 foregrip", "The C7 LSW factory vertical foregrip.",
            "C7 LSW 垂直前握把", "C7 LSW 的原厂垂直前握把。",
            "C7 LSW バーティカルフォアグリップ", "C7 LSWの純正バーティカルフォアグリップ。"),
    ];

    internal static readonly (string Part, string BarrelSlot, string LegacyHandguardSlot)[] FactoryFrontParts =
    [
        ("front", "mod_gas_block", "mod_gas_block"),
        ("bipod", "mod_bipod", "mod_bipod"),
    ];

    internal static MongoId FactoryStock(TemplateTable templates) =>
        templates.Items.ContainsKey(Type7Stock) ? Type7Stock : NativeFixedStock;

    private (string Parent, string Slot, MongoId Template)[] Assembly =>
    [
        ("lower", "mod_reciever", M4Upper),
        ("lower", "mod_stock", PartId("tube")),
        ("lower", "mod_pistol_grip", Grip),
        ("lower", "mod_charge", Charge),
        ("lower", "mod_magazine", Magazine),
        ("upper", "mod_barrel", PartId("barrel")),
        ("upper", "mod_handguard", PartId("handguard")),
        ("upper", "mod_sight_rear", PartId("rear")),
        ("barrel", "mod_muzzle", Muzzle),
        .. FactoryFrontParts.Select(part => ("barrel", part.BarrelSlot, PartId(part.Part))),
        ("front", "mod_mount", PartId("clamp")),
        ("handguard", "mod_foregrip", PartId("foregrip")),
        ("handguard", "mod_mount", PartId("handle")),
        ("tube", "mod_stock", FactoryStock(templates)),
    ];

    public Task OnLoadAsync(CancellationToken cancellationToken)
    {
        foreach (var part in Parts)
            Register(part);
        ConfigureSlots();
        var weapon = templates.Items[PartId("lower")].Properties!;
        weapon.WeapClass = templates.Items[Rpk16].Properties!.WeapClass;
        var m4Mastery = globals.Configuration.Mastering.Single(group => group.Templates.Contains(M4));
        if (!m4Mastery.Templates.Contains(PartId("lower")))
            m4Mastery.Templates = [.. m4Mastery.Templates, PartId("lower")];

        weapon.BFirerate = 667;
        weapon.DefMagType = Magazine;
        weapon.CoolFactorGun *= 1.10;
        weapon.RecoilForceUp = Math.Round(weapon.RecoilForceUp!.Value * .95);
        weapon.RecoilForceBack = Math.Round(weapon.RecoilForceBack!.Value * .95);

        var tube = templates.Items[PartId("tube")].Properties!;
        tube.Recoil = -15;

        var barrel = templates.Items[PartId("barrel")].Properties!;
        barrel.CoolFactor = 1.40;
        barrel.HeatFactor = .81;

        var preset = IdFor("preset");
        var root = IdFor("preset/root");
        globals.ItemPresets[preset] = new Preset
        {
            Id = preset,
            Type = "Preset",
            Name = "C7 LSW",
            Encyclopedia = PartId("lower"),
            Parent = root,
            ChangeWeaponName = false,
            Items = [new() { Id = root, Template = PartId("lower") }, .. Assemble(root, "preset")],
        };

        AddTraderOffers();
        AddToM4BotPools();
        var stockName = FactoryStock(templates) == Type7Stock ? "M16A1 Type 7" : "Magpul PRS GEN3";
        logger.Success($"[Hawks C7 LSW] Registered C7 LSW and {Parts.Length - 1} detachable parts. Default stock: {stockName}.");
        return Task.CompletedTask;
    }

    private void Register(Part part)
    {
        var (category, price) = Handbook(part.Donor);
        var parent = templates.Items[part.Donor].Parent;
        if (part.Key == "lower")
        {
            parent = templates.Items[Rpk16].Parent;
            category = Handbook(Rpk16).Category;
        }
        var result = customItems.CreateItemFromClone(new NewItemFromCloneDetails
        {
            ItemTplToClone = part.Donor,
            NewId = part.Id,
            NewItemName = "hawks_c7_lsw_" + part.Key,
            ParentId = parent,
            HandbookParentId = category,
            HandbookPriceRoubles = price,
            FleaPriceRoubles = price,
            Locales = new()
            {
                ["en"] = new() { Name = part.Name, ShortName = part.ShortName, Description = part.Description },
                ["ch"] = new() { Name = part.ChineseName, ShortName = part.ShortName, Description = part.ChineseDescription },
                ["jp"] = new() { Name = part.JapaneseName, ShortName = part.ShortName, Description = part.JapaneseDescription },
            },
        });
        if (!result.Success)
            throw new InvalidOperationException(string.Join(", ", result.Errors));
        var props = templates.Items[part.Id].Properties!;
        var suffix = part.Key switch
        {
            "lower" => "_buffer_seat",
            "tube" => "_collar_inset",
            "front" => "_native_clamp_mount",
            "clamp" => "_native_anchor",
            "bipod" => "_table_contact",
            _ => "",
        };
        props.Prefab = props.Prefab! with { Path = $"hawks_c7_lsw_{part.Key}{suffix}.bundle" };
        props.ConflictingItems = [];
        props.Slots = [];
    }

    private void ConfigureSlots()
    {
        var lower = PartId("lower");
        var barrel = PartId("barrel");
        var fore = PartId("handguard");
        List<Slot> lowerSlots =
        [
            CopySlot(M4, lower, "mod_pistol_grip"),
            CopySlot(M4, lower, "mod_magazine", addition: Magazine),
            CopySlot(M4, lower, "mod_reciever"),
            CopySlot(M4, lower, "mod_stock", addition: PartId("tube")),
            CopySlot(M4, lower, "mod_charge"),
        ];
        if (templates.Items[M4].Properties!.Slots!.Any(slot => slot.Name == "mod_charge_001"))
            lowerSlots.Add(CopySlot(M4, lower, "mod_charge_001"));
        templates.Items[lower].Properties!.Slots = lowerSlots;
        templates.Items[barrel].Properties!.Slots =
        [
            CopySlot(ArBarrel, barrel, "mod_muzzle", addition: Muzzle),
            CopySlot(ArBarrel, barrel, "mod_gas_block", addition: PartId("front")) with { Required = true },
            NewSlot(barrel, "mod_bipod", PartId("bipod")),
        ];
        templates.Items[fore].Properties!.Slots =
        [
            NewSlot(fore, "mod_foregrip", PartId("foregrip")),
            NewSlot(fore, "mod_mount", PartId("handle")),
        ];
        var clamp = PartId("clamp");
        var front = PartId("front");
        templates.Items[front].Properties!.Slots =
        [
            NewSlot(front, "mod_mount", clamp),
        ];
        templates.Items[clamp].Properties!.Slots =
        [
            CopySlot(Mk10ShortRail, clamp, "mod_tactical"),
            CopySlot(Mk10ShortRail, clamp, "mod_tactical", nameOverride: "mod_tactical_001"),
        ];
        var m4GasBlock = templates.Items[M4GasBlock].Properties!;
        const string nativeAnchor = "mod_align_front";
        if (m4GasBlock.Slots?.Any(slot => slot.Name == nativeAnchor) == true)
            AddAllowed(templates.Items[M4GasBlock], nativeAnchor, clamp);
        else
            m4GasBlock.Slots = [.. m4GasBlock.Slots ?? [], NewSlot(M4GasBlock, nativeAnchor, clamp)];

        // Physical parentage is set above. Fit with the handguard is a native item conflict.
        var otherHandguards = templates.Items.Values
            .Where(item => item.Parent == BaseClasses.HANDGUARD && item.Id != fore)
            .Select(item => item.Id)
            .ToArray();
        foreach (var part in FactoryFrontParts)
            templates.Items[PartId(part.Part)].Properties!.ConflictingItems = [.. otherHandguards];

        var tube = PartId("tube");
        templates.Items[tube].Properties!.Slots = [CopySlot(A2Tube, tube, "mod_stock", addition: FactoryStock(templates))];
        AddArCompatibility(fore, barrel);
        AddAllowed(templates.Items[M4Upper], "mod_sight_rear", PartId("rear"));
    }

    private void AddArCompatibility(MongoId handguard, MongoId c7Barrel)
    {
        var m4Uppers = AllowedItems(templates.Items[M4], "mod_reciever").ToHashSet();
        var gasBlocks = SlotFor(c7Barrel, "mod_gas_block").Properties!.Filters!.First().Filter!;
        foreach (var upper in templates.Items.Values.Where(item => item.Parent == BaseClasses.RECEIVER))
        {
            var barrels = AllowedItems(upper, "mod_barrel").ToArray();
            if (!m4Uppers.Contains(upper.Id) && !barrels.Contains((MongoId)ArBarrel))
                continue;
            AddAllowed(upper, "mod_barrel", c7Barrel);
            AddAllowed(upper, "mod_handguard", handguard);
            foreach (var barrel in barrels)
                if (templates.Items.TryGetValue(barrel, out var template))
                    gasBlocks.UnionWith(AllowedItems(template, "mod_gas_block").Where(templates.Items.ContainsKey));
        }
    }

    private static void AddAllowed(TemplateItem item, string slotName, MongoId allowed)
    {
        var slot = item.Properties?.Slots?.FirstOrDefault(slot => slot.Name == slotName);
        foreach (var filter in slot?.Properties?.Filters ?? [])
            filter.Filter?.Add(allowed);
    }

    private static IEnumerable<MongoId> AllowedItems(TemplateItem item, string slotName) =>
        item.Properties?.Slots?.FirstOrDefault(slot => slot.Name == slotName)?.Properties?.Filters?
            .SelectMany(filter => filter.Filter ?? []) ?? [];

    private Slot SlotFor(MongoId tpl, string name) =>
        templates.Items[tpl].Properties!.Slots!.Single(slot => slot.Name == name);

    private Slot CopySlot(MongoId donor, MongoId owner, string name, MongoId? addition = null,
        string? nameOverride = null)
    {
        var old = SlotFor(donor, name);
        return old with
        {
            Id = IdFor(owner + "/slot/" + (nameOverride ?? name)),
            Parent = owner,
            Name = nameOverride ?? name,
            Properties = old.Properties! with
            {
                Filters = old.Properties.Filters!.Select(filter => filter with
                {
                    Filter = addition is { } extra && !filter.Filter!.Contains(extra)
                        ? [.. filter.Filter!, extra] : [.. filter.Filter!],
                }).ToList(),
            },
        };
    }

    private static Slot NewSlot(MongoId owner, string name, MongoId allowed) => new()
    {
        Id = IdFor(owner + "/slot/" + name),
        Parent = owner,
        Name = name,
        Required = false,
        Prototype = "55d30c4c4bdc2db4468b457e",
        MergeSlotWithChildren = false,
        Properties = new() { Filters = [new() { Shift = 0, Filter = [allowed] }] },
    };

    private void AddTraderOffers()
    {
        var assort = traders.GetTrader(Peacekeeper)!.Assort;
        var conversion = Handbook(Dollars).Price;
        foreach (var part in Parts)
        {
            var id = IdFor("offer/" + part.Key);
            var price = Handbook(part.Id).Price;
            assort.Items.Add(new Item
            {
                Id = id,
                Template = part.Id,
                ParentId = "hideout",
                SlotId = "hideout",
                Upd = new() { UnlimitedCount = true, StackObjectsCount = 999_999 },
            });
            if (part.Key == "lower")
            {
                assort.Items.AddRange(Assemble(id, "offer"));
                price += Assembly.Sum(piece => Handbook(piece.Template).Price);
            }
            assort.BarterScheme[id] = [[new() { Template = Dollars, Count = Math.Ceiling(price / conversion) }]];
            assort.LoyalLevelItems[id] = 3;
        }
    }

    private void AddToM4BotPools()
    {
        var weapon = PartId("lower");
        foreach (var bot in bots.Types.Values)
        {
            var inventory = bot?.BotInventory;
            if (inventory?.Equipment == null || inventory.Mods == null)
                continue;
            var added = false;
            foreach (var pool in inventory.Equipment.Values)
            {
                if (!pool.TryGetValue(M4, out var weight) || weight <= 0)
                    continue;
                pool[weapon] = Math.Max(1, weight / 5);
                added = true;
            }
            if (!added) continue;
            foreach (var (parent, slot, tpl) in Assembly)
            {
                MongoId container = parent == "upper" ? M4Upper : PartId(parent);
                if (!inventory.Mods.TryGetValue(container, out var slots))
                    inventory.Mods[container] = slots = new();
                if (!slots.TryGetValue(slot, out var choices))
                    slots[slot] = [tpl];
                else if (!choices.Contains(tpl))
                    choices.Add(tpl);
            }
        }
    }

    private List<Item> Assemble(MongoId root, string group)
    {
        var parentIds = new Dictionary<string, MongoId> { ["lower"] = root };
        var items = new List<Item>();
        foreach (var (parent, slot, template) in Assembly)
        {
            var id = IdFor(group + "/assembly/" + slot + "/" + template);
            var child = Parts.FirstOrDefault(part => part.Id == template);
            if (slot == "mod_reciever")
                parentIds["upper"] = id;
            if (child is not null)
                parentIds[child.Key] = id;
            items.Add(new Item { Id = id, Template = template, ParentId = parentIds[parent], SlotId = slot });
        }
        return items;
    }

    private (MongoId Category, double Price) Handbook(MongoId tpl)
    {
        var row = templates.Handbook.Items.FirstOrDefault(entry => entry.Id == tpl);
        return row is { ParentId: { } category, Price: > 0 } ? (category, row.Price.Value)
            : throw new InvalidOperationException($"Missing handbook entry for {tpl}");
    }

    internal static MongoId PartId(string key) => IdFor("template/" + key);
    internal static MongoId IdFor(string value) =>
        Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes("team.aminus.c7-lsw/" + value)).AsSpan(0, 12));
}
