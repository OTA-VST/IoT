using System;
using Fa.Communication.Abstractions;

namespace Fa.Communication.Host.Sample
{
    /// <summary>
    /// 組込前の動作確認用ホスト。
    /// Phase 5 で <see cref="IFieldDeviceAdapter"/> の実装を配線して一連の動作を実演する。
    /// 現時点(Phase 1)は Abstractions の骨格確認のみ。
    /// </summary>
    internal static class Program
    {
        private static void Main()
        {
            Console.OutputEncoding = System.Text.Encoding.UTF8;

            // Phase 1: 設定モデルが組み立てられることの確認（配線は Phase 5）。
            var config = new DeviceConfig
            {
                Host = "127.0.0.1",
                Port = 5502,
                UnitId = 1,
            };
            config.Tags.Add(new TagDefinition
            {
                TagId = "Temperature",
                ObjectType = ModbusObjectType.HoldingRegister,
                Address = 0,
                ValueType = ModbusValueType.Int16,
                Scale = 0.1,
                Access = TagAccess.ReadOnly,
            });

            Console.WriteLine("Fa.Communication Host (skeleton / Phase 1)");
            Console.WriteLine($"  Target : {config.Host}:{config.Port} UnitId={config.UnitId}");
            Console.WriteLine($"  Tags   : {config.Tags.Count}");
            foreach (var tag in config.Tags)
            {
                Console.WriteLine($"    - {tag.TagId}: {tag.ObjectType}[{tag.Address}] {tag.ValueType} x{tag.Scale} ({tag.RegisterCount} reg)");
            }
        }
    }
}
