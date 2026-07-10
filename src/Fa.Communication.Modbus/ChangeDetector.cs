using System;
using Fa.Communication.Abstractions;

namespace Fa.Communication.Modbus
{
    /// <summary>タグ値の変化検出（不感帯対応）。純粋ロジック・単体テスト対象。</summary>
    public static class ChangeDetector
    {
        /// <summary>
        /// 前回通知値 <paramref name="previous"/> に対して <paramref name="current"/> が
        /// 通知に値する変化かを判定する。初回（previousResent が false）は常に通知。
        /// </summary>
        public static bool IsSignificant(TagDefinition tag, object previous, object current, bool hasPrevious)
        {
            if (!hasPrevious)
                return true;

            if (previous == null || current == null)
                return !Equals(previous, current);

            if (tag.Deadband > 0.0 && IsNumeric(previous) && IsNumeric(current))
            {
                double delta = Math.Abs(Convert.ToDouble(current) - Convert.ToDouble(previous));
                return delta > tag.Deadband;
            }

            return !Equals(previous, current);
        }

        private static bool IsNumeric(object o)
            => o is double || o is float || o is int || o is uint
               || o is short || o is ushort || o is long || o is ulong
               || o is byte || o is sbyte;
    }
}
