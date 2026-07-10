using System;

namespace Fa.Communication.Abstractions
{
    /// <summary>
    /// タグ（論理値）と Modbus レジスタの対応付け定義。
    /// レジスタ⇔タグ変換（Phase 2）はこの定義を入力に行う。
    /// </summary>
    public sealed class TagDefinition
    {
        /// <summary>タグ識別子（一意）。</summary>
        public string TagId { get; set; }

        /// <summary>対象データ領域。</summary>
        public ModbusObjectType ObjectType { get; set; }

        /// <summary>開始アドレス（0基点）。</summary>
        public ushort Address { get; set; }

        /// <summary>論理データ型。</summary>
        public ModbusValueType ValueType { get; set; } = ModbusValueType.UInt16;

        /// <summary>複数レジスタにまたがる場合のワード順。</summary>
        public WordOrder WordOrder { get; set; } = WordOrder.BigEndian;

        /// <summary>スケーリング係数（生値 × Scale + Offset を論理値とする）。</summary>
        public double Scale { get; set; } = 1.0;

        /// <summary>スケーリングオフセット。</summary>
        public double Offset { get; set; } = 0.0;

        /// <summary>アクセス種別。</summary>
        public TagAccess Access { get; set; } = TagAccess.ReadOnly;

        /// <summary>
        /// 数値タグの不感帯。前回通知値との差の絶対値がこの値以下なら変化とみなさず通知しない。
        /// 0（既定）で任意の変化を通知する。
        /// </summary>
        public double Deadband { get; set; } = 0.0;

        /// <summary>このタグが占有するレジスタ数（ビット領域は 1）。</summary>
        public ushort RegisterCount
        {
            get
            {
                switch (ValueType)
                {
                    case ModbusValueType.Int32:
                    case ModbusValueType.UInt32:
                    case ModbusValueType.Float32:
                        return 2;
                    default:
                        return 1;
                }
            }
        }

        /// <summary>ビット領域（Coil/DiscreteInput）を対象とするタグか。</summary>
        public bool IsBitArea
            => ObjectType == ModbusObjectType.Coil || ObjectType == ModbusObjectType.DiscreteInput;
    }
}
