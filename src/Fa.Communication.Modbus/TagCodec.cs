using System;
using Fa.Communication.Abstractions;

namespace Fa.Communication.Modbus
{
    /// <summary>
    /// レジスタ列 ⇔ タグ論理値 の変換（型解釈・ワード順・スケーリング）。
    /// NModbus に依存しない純粋ロジック。単体テスト対象。
    /// </summary>
    public static class TagCodec
    {
        // ==================== 読取: レジスタ → 値 ====================

        /// <summary>レジスタ配列を論理値へデコードする（HoldingRegister/InputRegister用）。</summary>
        public static object DecodeRegisters(TagDefinition tag, ushort[] registers)
        {
            if (tag == null) throw new ArgumentNullException(nameof(tag));
            if (registers == null) throw new ArgumentNullException(nameof(registers));
            if (registers.Length < tag.RegisterCount)
                throw new ArgumentException($"レジスタ数が不足しています（必要{tag.RegisterCount}, 実際{registers.Length}）。", nameof(registers));

            switch (tag.ValueType)
            {
                case ModbusValueType.Int16:
                {
                    short raw = unchecked((short)registers[0]);
                    return ApplyScale(tag, raw, raw);
                }
                case ModbusValueType.UInt16:
                {
                    ushort raw = registers[0];
                    return ApplyScale(tag, raw, raw);
                }
                case ModbusValueType.Int32:
                {
                    int raw = unchecked((int)Combine(tag, registers));
                    return ApplyScale(tag, raw, raw);
                }
                case ModbusValueType.UInt32:
                {
                    uint raw = Combine(tag, registers);
                    return ApplyScale(tag, raw, raw);
                }
                case ModbusValueType.Float32:
                {
                    float raw = ToSingle(Combine(tag, registers));
                    return ApplyScale(tag, raw, raw);
                }
                default:
                    throw new NotSupportedException($"レジスタ領域では未対応の型です: {tag.ValueType}");
            }
        }

        /// <summary>ビット値を論理値へデコードする（Coil/DiscreteInput用）。</summary>
        public static object DecodeBit(TagDefinition tag, bool bit) => bit;

        // ==================== 書込: 値 → レジスタ ====================

        /// <summary>論理値をレジスタ配列へエンコードする（HoldingRegister用）。</summary>
        public static ushort[] EncodeRegisters(TagDefinition tag, object value)
        {
            if (tag == null) throw new ArgumentNullException(nameof(tag));
            if (value == null) throw new ArgumentNullException(nameof(value));

            switch (tag.ValueType)
            {
                case ModbusValueType.Int16:
                    return new[] { unchecked((ushort)(short)RawInteger(tag, value)) };
                case ModbusValueType.UInt16:
                    return new[] { unchecked((ushort)RawInteger(tag, value)) };
                case ModbusValueType.Int32:
                    return Split(tag, unchecked((uint)RawInteger(tag, value)));
                case ModbusValueType.UInt32:
                    return Split(tag, unchecked((uint)RawInteger(tag, value)));
                case ModbusValueType.Float32:
                {
                    bool identity = IsIdentityScale(tag);
                    float f = identity ? Convert.ToSingle(value) : (float)Unscale(tag, value);
                    return Split(tag, ToUInt32Bits(f));
                }
                default:
                    throw new NotSupportedException($"レジスタ領域では未対応の型です: {tag.ValueType}");
            }
        }

        /// <summary>論理値をビットへエンコードする（Coil用）。</summary>
        public static bool EncodeBit(TagDefinition tag, object value) => Convert.ToBoolean(value);

        // ==================== 内部ヘルパ ====================

        private static bool IsIdentityScale(TagDefinition tag)
            => tag.Scale == 1.0 && tag.Offset == 0.0;

        /// <summary>スケーリング適用。恒等（×1+0）なら生の型を維持、そうでなければ double を返す。</summary>
        private static object ApplyScale(TagDefinition tag, double raw, object nativeValue)
            => IsIdentityScale(tag) ? nativeValue : (raw * tag.Scale + tag.Offset);

        /// <summary>書込値からスケール前の生の整数を得る。</summary>
        private static long RawInteger(TagDefinition tag, object value)
            => IsIdentityScale(tag)
                ? Convert.ToInt64(value)
                : (long)Math.Round(Unscale(tag, value));

        private static double Unscale(TagDefinition tag, object value)
            => (Convert.ToDouble(value) - tag.Offset) / tag.Scale;

        /// <summary>2レジスタをワード順に従い 32bit へ合成。</summary>
        private static uint Combine(TagDefinition tag, ushort[] regs)
        {
            ushort hi, lo;
            if (tag.WordOrder == WordOrder.BigEndian) { hi = regs[0]; lo = regs[1]; }
            else { hi = regs[1]; lo = regs[0]; }
            return ((uint)hi << 16) | lo;
        }

        /// <summary>32bit をワード順に従い 2レジスタへ分割。</summary>
        private static ushort[] Split(TagDefinition tag, uint u)
        {
            ushort hi = (ushort)(u >> 16);
            ushort lo = (ushort)(u & 0xFFFF);
            return tag.WordOrder == WordOrder.BigEndian
                ? new[] { hi, lo }
                : new[] { lo, hi };
        }

        // net48 には BitConverter.Int32BitsToSingle が無いためバイト経由で変換する。
        private static float ToSingle(uint bits) => BitConverter.ToSingle(BitConverter.GetBytes(bits), 0);

        private static uint ToUInt32Bits(float f) => BitConverter.ToUInt32(BitConverter.GetBytes(f), 0);
    }
}
